"""Testes dos endpoints e da lógica do Google Drive (M3).

Nenhum teste faz chamada real ao Google: requests.post/get são substituídos
por mocks (unittest.mock.patch) para que a suíte rode sem credenciais válidas
e sem acesso à internet.
"""

import hashlib
import io
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone

from datasets.drive import (
    DRIVE_SCOPE,
    build_auth_url,
    decrypt_token,
    encrypt_token,
)
from datasets.models import DriveToken
from tests.conftest import logged_client, make_user


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def drive_env(settings):
    """Garante que as variáveis de ambiente do Drive estão preenchidas nos testes."""
    from cryptography.fernet import Fernet
    settings.GOOGLE_CLIENT_ID = "test-client-id"
    settings.GOOGLE_CLIENT_SECRET = "test-client-secret"
    settings.DRIVE_TOKEN_ENCRYPTION_KEY = Fernet.generate_key().decode()
    settings.APP_BASE_URL = "http://testserver"
    return settings


@pytest.fixture
def usuario(db):
    return make_user("drive_user")


@pytest.fixture
def usuario_client(usuario):
    return logged_client(usuario)


@pytest.fixture
def usuario_conectado(usuario, drive_env):
    """Usuário com DriveToken válido no banco."""
    DriveToken.objects.create(
        user=usuario,
        access_token_enc=encrypt_token("valid-access-token"),
        refresh_token_enc=encrypt_token("valid-refresh-token"),
        expires_at=timezone.now() + timedelta(hours=1),
        scope=DRIVE_SCOPE,
    )
    return usuario


@pytest.fixture
def usuario_conectado_client(usuario_conectado):
    return logged_client(usuario_conectado)


# ---------------------------------------------------------------------------
# Cifragem de tokens
# ---------------------------------------------------------------------------

def test_encrypt_decrypt_roundtrip(drive_env):
    original = "meu-token-secreto"
    assert decrypt_token(encrypt_token(original)) == original


def test_decrypt_wrong_key_raises(drive_env, settings):
    from cryptography.fernet import Fernet
    encrypted = encrypt_token("token")
    # Troca a chave — deve falhar na decifração.
    settings.DRIVE_TOKEN_ENCRYPTION_KEY = Fernet.generate_key().decode()
    from ninja.errors import HttpError
    with pytest.raises(HttpError):
        decrypt_token(encrypted)


# ---------------------------------------------------------------------------
# URL de autorização
# ---------------------------------------------------------------------------

def test_build_auth_url_contains_client_id(drive_env):
    url = build_auth_url(state="abc123")
    assert "test-client-id" in url
    assert "abc123" in url
    assert "drive.readonly" in url
    assert "offline" in url


# ---------------------------------------------------------------------------
# GET /api/drive/auth-url
# ---------------------------------------------------------------------------

def test_get_auth_url_autenticado(usuario_client, drive_env):
    resp = usuario_client.get("/drive/auth-url")
    assert resp.status_code == 200
    data = resp.json()
    assert "url" in data
    assert data["url"].startswith("https://accounts.google.com")


def test_get_auth_url_anonimo(client, drive_env):
    resp = client.get("/drive/auth-url")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# GET /api/drive/connection
# ---------------------------------------------------------------------------

def test_connection_sem_token(usuario_client, drive_env):
    resp = usuario_client.get("/drive/connection")
    assert resp.status_code == 200
    assert resp.json()["connected"] is False


def test_connection_com_token(usuario_conectado_client, drive_env):
    resp = usuario_conectado_client.get("/drive/connection")
    assert resp.status_code == 200
    assert resp.json()["connected"] is True


# ---------------------------------------------------------------------------
# GET /api/drive/callback
# ---------------------------------------------------------------------------

def test_callback_sem_autenticacao_redireciona(client, drive_env):
    resp = client.get("/drive/callback?code=xyz&state=abc")
    assert resp.status_code == 302
    assert "login" in resp["Location"]


def test_callback_state_invalido(usuario_client, drive_env):
    resp = usuario_client.get("/drive/callback?code=xyz&state=estado-errado")
    assert resp.status_code == 302
    assert "invalid_state" in resp["Location"]


def test_callback_usuario_recusou(usuario_client, drive_env):
    resp = usuario_client.get("/drive/callback?error=access_denied&state=")
    assert resp.status_code == 302
    assert "denied" in resp["Location"]


def test_callback_salva_token(usuario, usuario_client, drive_env):
    session = usuario_client.session
    state = hashlib.sha256(session.session_key.encode()).hexdigest()
    session["drive_oauth_state"] = state
    session.save()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "access_token": "acc123",
        "refresh_token": "ref456",
        "expires_in": 3600,
        "scope": DRIVE_SCOPE,
    }

    with patch("datasets.drive.requests.post", return_value=mock_response):
        resp = usuario_client.get(f"/drive/callback?code=authcode&state={state}")

    assert resp.status_code == 302
    assert "drive_connected=1" in resp["Location"]
    assert DriveToken.objects.filter(user=usuario).exists()


# ---------------------------------------------------------------------------
# POST /api/drive/import
# ---------------------------------------------------------------------------

def test_import_sem_conexao(usuario_client, drive_env):
    resp = usuario_client.post(
        "/drive/import",
        data='{"file_id":"abc","name":"planilha.csv","mime_type":"text/csv"}',
        content_type="application/json",
    )
    assert resp.status_code == 403


def test_import_tipo_nao_suportado(usuario_conectado_client, drive_env):
    resp = usuario_conectado_client.post(
        "/drive/import",
        data='{"file_id":"abc","name":"doc.pdf","mime_type":"application/pdf"}',
        content_type="application/json",
    )
    assert resp.status_code == 415


def test_import_csv_com_sucesso(usuario_conectado_client, drive_env, fake_minio):
    csv_content = b"nome,idade\nAna,30\nBruno,25\n"
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = csv_content

    with patch("datasets.drive.requests.get", return_value=mock_response):
        resp = usuario_conectado_client.post(
            "/drive/import",
            data='{"file_id":"file123","name":"dados.csv","mime_type":"text/csv"}',
            content_type="application/json",
        )

    assert resp.status_code == 201
    data = resp.json()
    assert data["original_name"] == "dados.csv"
    assert data["format"] == ".csv"


def test_import_sheets_exporta_xlsx(usuario_conectado_client, drive_env, fake_minio):
    """Google Sheets deve ser exportado como .xlsx."""
    import io
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["col1", "col2"])
    ws.append([1, 2])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_content = buf.getvalue()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = xlsx_content

    with patch("datasets.drive.requests.get", return_value=mock_response):
        resp = usuario_conectado_client.post(
            "/drive/import",
            data='{"file_id":"sheet1","name":"Minha Planilha","mime_type":"application/vnd.google-apps.spreadsheet"}',
            content_type="application/json",
        )

    assert resp.status_code == 201
    data = resp.json()
    assert data["format"] == ".xlsx"
    assert data["original_name"].endswith(".xlsx")


def test_import_falha_no_drive(usuario_conectado_client, drive_env):
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.content = b""

    with patch("datasets.drive.requests.get", return_value=mock_response):
        resp = usuario_conectado_client.post(
            "/drive/import",
            data='{"file_id":"bad","name":"planilha.csv","mime_type":"text/csv"}',
            content_type="application/json",
        )

    assert resp.status_code == 502


# ---------------------------------------------------------------------------
# DELETE /api/drive/connection
# ---------------------------------------------------------------------------

def test_disconnect_sem_conexao(usuario_client, drive_env):
    resp = usuario_client.delete("/drive/connection")
    assert resp.status_code == 404


def test_disconnect_remove_token(usuario_conectado, usuario_conectado_client, drive_env):
    mock_response = MagicMock()
    mock_response.status_code = 200

    with patch("datasets.drive.requests.post", return_value=mock_response):
        resp = usuario_conectado_client.delete("/drive/connection")

    assert resp.status_code == 204
    assert not DriveToken.objects.filter(user=usuario_conectado).exists()
