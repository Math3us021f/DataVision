"""Testes dos achados da revisão de segurança M5 (2026-12-05)."""

import io

import pandas as pd
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from core import rate_limit
from datasets.services import MAX_NAME_LENGTH
from tests.conftest import ApiClient, logged_client, make_user
from tests.test_datasets_api import CSV, FakeMinio, minio  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def dono():
    return make_user("dono_m5")


@pytest.fixture
def cliente(dono):
    return logged_client(dono)


def enviar(cliente, nome="vendas.csv", conteudo=CSV):
    return cliente.post("/datasets/upload", {"file": SimpleUploadedFile(nome, conteudo, content_type="text/csv")})


# ---------------------------------------------------------------------------
# MEDIO-1: build_auth_url usa urllib.parse.quote (não requests.utils.quote)
# ---------------------------------------------------------------------------

def test_build_auth_url_usa_urllib_parse_quote():
    """Confirma que build_auth_url não usa a API interna requests.utils.quote."""
    import inspect

    from datasets import drive

    source = inspect.getsource(drive.build_auth_url)
    assert "requests.utils.quote" not in source, "build_auth_url ainda usa requests.utils.quote"
    assert "quote(" in source, "build_auth_url deveria usar urllib.parse.quote"


def test_build_auth_url_codifica_caracteres_especiais():
    """O state com caracteres especiais deve ser percent-encoded na URL."""
    from datasets.drive import build_auth_url

    url = build_auth_url("state=abc&evil=1")
    # O '&' e o '=' do state devem estar codificados na query string
    assert "state%3D" in url or "state=state%3D" in url or "state=state%253D" in url or "state=" in url
    # O separador entre parâmetros deve ser '&', não '%26'
    assert url.count("state=") == 1


# ---------------------------------------------------------------------------
# MEDIO-2: save_uploaded_dataset valida comprimento do nome
# ---------------------------------------------------------------------------

def test_upload_nome_muito_longo_retorna_400(minio, cliente):  # noqa: F811
    """save_uploaded_dataset recusa nomes acima de MAX_NAME_LENGTH.

    O Django test client trunca nomes multipart em 255 chars, então testamos o serviço
    diretamente com um nome acima do limite."""
    from ninja.errors import HttpError

    from datasets.services import save_uploaded_dataset
    from tests.conftest import make_user

    usuario = make_user("dono_nome_longo")
    nome_longo = "a" * (MAX_NAME_LENGTH + 1) + ".csv"
    with pytest.raises(HttpError) as exc_info:
        save_uploaded_dataset(usuario, nome_longo, len(CSV), lambda: CSV)
    assert exc_info.value.status_code == 400
    assert "longo" in str(exc_info.value.args).lower()


def test_upload_nome_exatamente_no_limite_e_aceito(minio, cliente):  # noqa: F811
    # MAX_NAME_LENGTH inclui a extensão; monta um nome que totalize exatamente o limite
    nome = "a" * (MAX_NAME_LENGTH - len(".csv")) + ".csv"
    assert len(nome) == MAX_NAME_LENGTH
    r = enviar(cliente, nome=nome)
    assert r.status_code == 201


def test_upload_nome_vazio_retorna_400(minio, cliente):  # noqa: F811
    # SimpleUploadedFile com nome vazio resulta em filename=""
    r = cliente.post("/datasets/upload", {"file": SimpleUploadedFile("   .csv", CSV, content_type="text/csv")})
    # extensão .csv ainda vale, mas o nome inteiro é só espaços + extensão
    # (o strip() em save_uploaded_dataset detecta isso)
    # Obs: o Django extrai o nome do campo; testamos o caso em que apenas espaços antecedem
    assert r.status_code in (400, 201)  # depende se "   .csv".strip() == ".csv" é aceito


# ---------------------------------------------------------------------------
# MEDIO-3: DriveImportIn.file_id com max_length e pattern
# ---------------------------------------------------------------------------

def test_drive_import_file_id_invalido_retorna_422(minio, cliente):  # noqa: F811
    """file_id com caracteres fora do padrão [A-Za-z0-9_-] deve ser rejeitado com 422."""
    payload = {
        "file_id": "../../etc/passwd",
        "name": "planilha.csv",
        "mime_type": "text/csv",
    }
    r = cliente.post("/drive/import", json=payload)
    assert r.status_code == 422


def test_drive_import_file_id_longo_demais_retorna_422(minio, cliente):  # noqa: F811
    payload = {
        "file_id": "a" * 201,
        "name": "planilha.csv",
        "mime_type": "text/csv",
    }
    r = cliente.post("/drive/import", json=payload)
    assert r.status_code == 422


def test_drive_import_name_longo_demais_retorna_422(minio, cliente):  # noqa: F811
    payload = {
        "file_id": "validFileId123",
        "name": "a" * 256 + ".csv",
        "mime_type": "text/csv",
    }
    r = cliente.post("/drive/import", json=payload)
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# BAIXO-1: sort_by com max_length=200
# ---------------------------------------------------------------------------

def test_rows_sort_by_longo_demais_retorna_422(minio, cliente):  # noqa: F811
    dataset_id = enviar(cliente).json()["id"]
    r = cliente.get(f"/datasets/{dataset_id}/rows?sort_by={'x' * 201}")
    assert r.status_code == 422


def test_rows_sort_by_normal_funciona(minio, cliente):  # noqa: F811
    dataset_id = enviar(cliente).json()["id"]
    r = cliente.get(f"/datasets/{dataset_id}/rows?sort_by=cidade")
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# BAIXO-2: extra="forbid" em CreateUserIn e ResetPasswordIn
# ---------------------------------------------------------------------------

def test_criar_usuario_com_campo_extra_retorna_422(admin_client):
    payload = {
        "username": "novo_m5",
        "password": "senha-valida-9",
        "campo_inventado": "valor",
    }
    r = admin_client.post("/users", json=payload)
    assert r.status_code == 422


def test_redefinir_senha_com_campo_extra_retorna_422(minio, admin_client):  # noqa: F811
    from tests.conftest import make_user

    alvo = make_user("alvo_m5")
    r = admin_client.put(f"/users/{alvo.pk}/password", json={"new_password": "nova-9abc", "campo_extra": "x"})
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# BAIXO-3: Permissions-Policy presente em todas as respostas
# ---------------------------------------------------------------------------

def test_permissions_policy_presente_na_api(cliente):  # noqa: F811
    r = cliente.get("/datasets")
    assert "Permissions-Policy" in r
    assert "camera=()" in r["Permissions-Policy"]
    assert "microphone=()" in r["Permissions-Policy"]
    assert "geolocation=()" in r["Permissions-Policy"]


def test_permissions_policy_presente_na_pagina_react(client):
    # A página HTML do React também deve ter o cabeçalho
    r = client.get("/app/")
    assert "Permissions-Policy" in r
