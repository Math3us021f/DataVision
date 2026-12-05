"""Endpoints do Google Drive: autorizar, callback, importar e desconectar."""

import hashlib
import logging
import os
from datetime import timedelta

from django.conf import settings as django_settings
from django.http import HttpResponseRedirect
from django.utils import timezone
from ninja import Router, Schema
from pydantic import Field
from ninja.errors import HttpError

from accounts.auth import SessionAuth
from datasets import drive, services
from datasets.api import DatasetOut
from datasets.models import DriveToken

logger = logging.getLogger("datavision")
router = Router(tags=["drive"])
session_auth = SessionAuth()

# Escopo mínimo exigido; se o usuário autorizou um subconjunto, pedimos de novo.
REQUIRED_SCOPE = drive.DRIVE_SCOPE


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class DriveAuthUrlOut(Schema):
    url: str


class DriveConnectionOut(Schema):
    connected: bool


class DriveTokenForPickerOut(Schema):
    access_token: str
    client_id: str


class DriveImportIn(Schema):
    file_id: str = Field(max_length=200, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(max_length=255)
    mime_type: str


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/drive/auth-url", auth=session_auth, response=DriveAuthUrlOut,
            summary="URL para o usuário autorizar o acesso ao Google Drive")
def get_auth_url(request):
    """Devolve a URL de consentimento OAuth do Google.

    O frontend redireciona o usuário para essa URL. Após autorizar, o Google
    redireciona de volta para /api/drive/callback.
    """
    # State: hash da sessão atual — protege contra CSRF no fluxo OAuth.
    state = hashlib.sha256(request.session.session_key.encode()).hexdigest()
    request.session["drive_oauth_state"] = state
    return {"url": drive.build_auth_url(state)}


@router.get("/drive/callback", summary="Callback OAuth do Google (uso interno)")
def oauth_callback(request, code: str = "", state: str = "", error: str = ""):
    """Recebe o redirecionamento do Google após o usuário autorizar (ou recusar).

    Troca o code por tokens, salva no banco e redireciona para o frontend.
    Esta rota não usa SessionAuth do Ninja porque o navegador chega aqui via
    redirecionamento do Google (sem o cabeçalho CSRF do React).
    """
    # Verifica autenticação manualmente.
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return HttpResponseRedirect("/login?drive_error=session")

    if error:
        logger.info("Usuário recusou autorização do Drive: user_id=%s erro=%s", user.pk, error)
        return HttpResponseRedirect("/app/datasets?drive_error=denied")

    # Valida o state para prevenir CSRF.
    expected = request.session.get("drive_oauth_state", "")
    if not state or state != expected:
        logger.warning("State OAuth inválido: user_id=%s", user.pk)
        return HttpResponseRedirect("/app/datasets?drive_error=invalid_state")

    if not code:
        return HttpResponseRedirect("/app/datasets?drive_error=no_code")

    try:
        data = drive.exchange_code(code)
    except HttpError:
        return HttpResponseRedirect("/app/datasets?drive_error=exchange_failed")

    access_token = data["access_token"]
    refresh_token = data.get("refresh_token", "")
    expires_in = data.get("expires_in", 3600)
    scope = data.get("scope", "")

    if not refresh_token:
        # Sem refresh_token não conseguimos renovar; pede nova autorização.
        logger.warning("Google não devolveu refresh_token: user_id=%s", user.pk)
        return HttpResponseRedirect("/app/datasets?drive_error=no_refresh_token")

    # Salva (ou atualiza) o token cifrado no banco.
    DriveToken.objects.update_or_create(
        user=user,
        defaults={
            "access_token_enc": drive.encrypt_token(access_token),
            "refresh_token_enc": drive.encrypt_token(refresh_token),
            "expires_at": timezone.now() + timedelta(seconds=expires_in),
            "scope": scope,
        },
    )
    logger.info("Drive conectado: user_id=%s", user.pk)
    # Limpa o state da sessão (uso único).
    request.session.pop("drive_oauth_state", None)
    return HttpResponseRedirect("/app/datasets?drive_connected=1")


@router.get("/drive/connection", auth=session_auth, response=DriveConnectionOut,
            summary="Verifica se o usuário já conectou o Google Drive")
def get_connection(request):
    connected = DriveToken.objects.filter(user=request.auth).exists()
    return {"connected": connected}


@router.get("/drive/token-for-picker", auth=session_auth, response=DriveTokenForPickerOut,
            summary="Devolve o access_token atual para o Google Picker (sessão autenticada)")
def get_token_for_picker(request):
    """Usado exclusivamente pelo Google Picker no frontend.

    Devolve o access_token (já renovado se necessário) e o client_id configurado
    no servidor. O frontend nunca armazena esses valores — usa-os só para abrir
    o Picker e os descarta.
    """
    try:
        token_obj = DriveToken.objects.get(user=request.auth)
    except DriveToken.DoesNotExist:
        raise HttpError(403, "Conecte o Google Drive antes de usar o Picker.")
    access_token = drive.access_token_from_drive_token(token_obj)
    return {"access_token": access_token, "client_id": django_settings.GOOGLE_CLIENT_ID}


@router.post("/drive/import", auth=session_auth, response={201: DatasetOut},
             summary="Importa uma planilha do Google Drive como dataset")
def import_from_drive(request, data: DriveImportIn):
    """Baixa o arquivo escolhido pelo Picker e cria um Dataset.

    O arquivo passa pelas mesmas validações do upload (tamanho, formato, conteúdo).
    """
    try:
        token_obj = DriveToken.objects.get(user=request.auth)
    except DriveToken.DoesNotExist:
        raise HttpError(403, "Conecte o Google Drive antes de importar.")

    access_token = drive.access_token_from_drive_token(token_obj)
    content, extension = drive.download_file(data.file_id, data.mime_type, access_token)

    # Garante que o nome termina com a extensão correta (ex: Sheets não tem extensão no nome).
    name = data.name.strip() or "planilha"
    if not name.lower().endswith(extension):
        name = name + extension

    # Reutiliza toda a validação e persistência do upload.
    result = services.save_uploaded_dataset(
        user=request.auth,
        filename=name,
        size=len(content),
        read_content=lambda: content,
    )
    logger.info("Dataset importado do Drive: file_id=%s user_id=%s", data.file_id, request.auth.pk)
    from ninja import Status
    return Status(201, result)


@router.delete("/drive/connection", auth=session_auth, response={204: None},
               summary="Desconecta o Google Drive e revoga os tokens")
def disconnect_drive(request):
    try:
        token_obj = DriveToken.objects.get(user=request.auth)
    except DriveToken.DoesNotExist:
        raise HttpError(404, "Google Drive não está conectado.")

    # Tenta revogar no Google (melhor esforço).
    try:
        access_token = drive.access_token_from_drive_token(token_obj)
        drive.revoke_token(access_token)
    except Exception:
        pass  # Se falhar na revogação, apaga do banco de qualquer forma.

    token_obj.delete()
    logger.info("Drive desconectado: user_id=%s", request.auth.pk)
    from ninja import Status
    return Status(204, None)
