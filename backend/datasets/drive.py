"""Lógica OAuth e download do Google Drive.

Responsabilidades:
- Gerar a URL de autorização do Google.
- Trocar o authorization code por access_token + refresh_token.
- Renovar o access_token quando expirar.
- Cifrar e decifrar tokens antes de ir para o banco (Fernet).
- Baixar o arquivo escolhido pelo usuário.
- Revogar os tokens quando o usuário desconectar.

Nada aqui conhece modelos do Django nem faz consultas ao banco:
quem chama (drive_api.py) faz a parte do banco.
"""

import logging
from datetime import timedelta
from urllib.parse import quote

import requests
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.utils import timezone
from ninja.errors import HttpError

logger = logging.getLogger("datavision")

# Escopo de leitura: permite baixar qualquer planilha que o usuário selecionar no Picker.
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_DRIVE_DOWNLOAD_URL = "https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"
GOOGLE_DRIVE_EXPORT_URL = "https://www.googleapis.com/drive/v3/files/{file_id}/export?mimeType={mime}"

# Google Sheets não tem extensão própria; exportamos como .xlsx.
SHEETS_MIME = "application/vnd.google-apps.spreadsheet"
SHEETS_EXPORT_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SHEETS_EXPORT_EXT = ".xlsx"

# Tipos de arquivo aceitos (além do Sheets que é convertido).
ALLOWED_MIME_TYPES = {
    "text/csv": ".csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel": ".xlsx",
    SHEETS_MIME: SHEETS_EXPORT_EXT,
}

# Margem de segurança: renova o token 5 minutos antes de expirar.
TOKEN_EXPIRY_MARGIN = timedelta(minutes=5)


# ---------------------------------------------------------------------------
# Cifragem de tokens
# ---------------------------------------------------------------------------

def _fernet() -> Fernet:
    key = settings.DRIVE_TOKEN_ENCRYPTION_KEY
    if not key:
        raise HttpError(503, "Integração com Google Drive não configurada no servidor.")
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_token(token: str) -> bytes:
    """Cifra um token em texto puro; devolve bytes prontos para o BinaryField."""
    return _fernet().encrypt(token.encode())


def decrypt_token(encrypted: bytes) -> str:
    """Decifra bytes do BinaryField; levanta HttpError se a chave mudou ou o dado corrompeu."""
    try:
        return _fernet().decrypt(bytes(encrypted)).decode()
    except InvalidToken:
        raise HttpError(503, "Não foi possível ler os tokens do Google Drive. Reconecte sua conta.")


# ---------------------------------------------------------------------------
# URL de autorização
# ---------------------------------------------------------------------------

def build_auth_url(state: str) -> str:
    """Monta a URL para redirecionar o usuário ao consentimento do Google."""
    redirect_uri = _redirect_uri()
    params = {
        "client_id": _client_id(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": DRIVE_SCOPE,
        "access_type": "offline",   # pede refresh_token
        "prompt": "consent",        # garante que o refresh_token seja devolvido sempre
        "state": state,
    }
    query = "&".join(f"{k}={requests.utils.quote(str(v))}" for k, v in params.items())
    return f"{GOOGLE_AUTH_URL}?{query}"


# ---------------------------------------------------------------------------
# Troca de código por tokens
# ---------------------------------------------------------------------------

def exchange_code(code: str) -> dict:
    """Troca o authorization code por access_token + refresh_token.

    Devolve um dict com: access_token, refresh_token, expires_in (segundos), scope.
    Levanta HttpError em caso de falha.
    """
    resp = requests.post(GOOGLE_TOKEN_URL, data={
        "code": code,
        "client_id": _client_id(),
        "client_secret": _client_secret(),
        "redirect_uri": _redirect_uri(),
        "grant_type": "authorization_code",
    }, timeout=15)
    data = resp.json()
    if resp.status_code != 200 or "access_token" not in data:
        logger.warning("Falha ao trocar code OAuth: status=%s erro=%s", resp.status_code, data.get("error"))
        raise HttpError(502, "Não foi possível concluir a autorização com o Google. Tente novamente.")
    return data


# ---------------------------------------------------------------------------
# Renovação de token
# ---------------------------------------------------------------------------

def refresh_access_token(refresh_token: str) -> dict:
    """Pede um novo access_token usando o refresh_token.

    Devolve dict com access_token e expires_in.
    """
    resp = requests.post(GOOGLE_TOKEN_URL, data={
        "refresh_token": refresh_token,
        "client_id": _client_id(),
        "client_secret": _client_secret(),
        "grant_type": "refresh_token",
    }, timeout=15)
    data = resp.json()
    if resp.status_code != 200 or "access_token" not in data:
        logger.warning("Falha ao renovar token OAuth: status=%s erro=%s", resp.status_code, data.get("error"))
        raise HttpError(502, "Sessão com o Google Drive expirou. Reconecte sua conta.")
    return data


def access_token_from_drive_token(drive_token) -> str:
    """Devolve um access_token válido, renovando-o se necessário.

    `drive_token` é uma instância de DriveToken (modelo Django).
    Salva o novo token no banco quando renova.
    """
    if timezone.now() < drive_token.expires_at - TOKEN_EXPIRY_MARGIN:
        return decrypt_token(drive_token.access_token_enc)

    # Token expirado: renova.
    refresh_token = decrypt_token(drive_token.refresh_token_enc)
    data = refresh_access_token(refresh_token)
    new_access = data["access_token"]
    drive_token.access_token_enc = encrypt_token(new_access)
    drive_token.expires_at = timezone.now() + timedelta(seconds=data.get("expires_in", 3600))
    drive_token.save(update_fields=["access_token_enc", "expires_at"])
    return new_access


# ---------------------------------------------------------------------------
# Download do arquivo
# ---------------------------------------------------------------------------

def download_file(file_id: str, mime_type: str, access_token: str) -> tuple[bytes, str]:
    """Baixa o arquivo do Drive e devolve (conteúdo, extensão).

    Google Sheets são exportados para .xlsx. Outros formatos são baixados direto.
    Levanta HttpError se o tipo não for permitido ou o download falhar.
    """
    if mime_type not in ALLOWED_MIME_TYPES:
        raise HttpError(415, "Tipo de arquivo não suportado. Envie uma planilha CSV ou Excel.")

    headers = {"Authorization": f"Bearer {access_token}"}

    if mime_type == SHEETS_MIME:
        url = GOOGLE_DRIVE_EXPORT_URL.format(file_id=file_id, mime=SHEETS_EXPORT_MIME)
        extension = SHEETS_EXPORT_EXT
    else:
        url = GOOGLE_DRIVE_DOWNLOAD_URL.format(file_id=file_id)
        extension = ALLOWED_MIME_TYPES[mime_type]

    resp = requests.get(url, headers=headers, timeout=30)
    if resp.status_code == 401:
        raise HttpError(502, "O token do Google Drive foi recusado. Reconecte sua conta.")
    if resp.status_code != 200:
        logger.warning("Falha ao baixar arquivo do Drive: file_id=%s status=%s", file_id, resp.status_code)
        raise HttpError(502, "Não foi possível baixar o arquivo do Google Drive.")

    return resp.content, extension


# ---------------------------------------------------------------------------
# Revogação
# ---------------------------------------------------------------------------

def revoke_token(access_token: str) -> None:
    """Revoga o token no Google (melhor esforço: não bloqueia se falhar)."""
    try:
        requests.post(GOOGLE_REVOKE_URL, params={"token": access_token}, timeout=10)
    except Exception as exc:
        logger.warning("Falha ao revogar token do Google: %s", type(exc).__name__)


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _client_id() -> str:
    v = settings.GOOGLE_CLIENT_ID
    if not v:
        raise HttpError(503, "Integração com Google Drive não configurada no servidor.")
    return v


def _client_secret() -> str:
    v = settings.GOOGLE_CLIENT_SECRET
    if not v:
        raise HttpError(503, "Integração com Google Drive não configurada no servidor.")
    return v


def _redirect_uri() -> str:
    return f"{settings.APP_BASE_URL}/drive/callback"
