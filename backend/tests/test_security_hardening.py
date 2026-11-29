"""Correções da revisão de segurança de 2026-11-29 (ver docs/revisao_seguranca_2026-11-29.md)."""

import pytest

from accounts.models import User
from analytics import runtime
from core import rate_limit
from tests.conftest import PASSWORD, ApiClient, logged_client, make_user
from tests.test_datasets_api import cliente, dataset_id, dono, minio  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db


# 1. troca da própria senha limita tentativas da senha atual
def test_trocar_a_propria_senha_trava_depois_de_cinco_erros(common, common_client):
    errado = {"current_password": "errada-123", "new_password": "nova-senha-9"}
    assert [common_client.put("/me/password", json=errado).status_code for _ in range(5)] == [400] * 5
    certo = {"current_password": PASSWORD, "new_password": "nova-senha-9"}
    assert common_client.put("/me/password", json=certo).status_code == 429
    assert User.objects.get(pk=common.pk).check_password(PASSWORD)


# 2. leituras pesadas respeitam as vagas
@pytest.mark.parametrize("metodo, rota", [("get", "sample"), ("get", "rows"), ("post", "profile")])
def test_leituras_do_arquivo_dao_503_sem_vaga(monkeypatch, cliente, dataset_id, metodo, rota):  # noqa: F811
    monkeypatch.setattr(runtime, "QUEUE_WAIT_SECONDS", 0.01)
    for _ in range(runtime.MAX_CONCURRENT_QUERIES):
        runtime._slots.acquire()
    try:
        assert getattr(cliente, metodo)(f"/datasets/{dataset_id}/{rota}").status_code == 503
    finally:
        for _ in range(runtime.MAX_CONCURRENT_QUERIES):
            runtime._slots.release()
    assert getattr(cliente, metodo)(f"/datasets/{dataset_id}/{rota}").status_code == 200


# 3. desativar os dois passos avisa e encerra as outras sessões
def test_remover_email_avisa_e_encerra_as_outras_sessoes(outbox):
    pessoa = make_user("p", email="atual@exemplo.com")
    esta, outra = logged_client(pessoa), logged_client(pessoa)
    assert esta.post("/me/email/remove", json={"current_password": PASSWORD}).status_code == 204
    assert esta.get("/me").status_code == 200 and outra.get("/me").status_code == 401
    assert [m[0] for m in outbox] == ["atual@exemplo.com"]
    assert esta.get("/me/notifications").json()["items"][0]["kind"] == "two_factor_disabled"


def test_falha_no_aviso_por_email_nao_desfaz_a_remocao(monkeypatch):
    from accounts import account
    from core.mailer import MailSendError

    def falha(*_):
        raise MailSendError

    monkeypatch.setattr(account, "send_email", falha)
    pessoa = make_user("p", email="atual@exemplo.com")
    assert logged_client(pessoa).post("/me/email/remove", json={"current_password": PASSWORD}).status_code == 204
    assert User.objects.get(pk=pessoa.pk).email is None


# 4. a vaga da tentativa é reservada antes de conferir a senha
def test_reserva_de_tentativas_e_atomica():
    chave = ("1.1.1.1", "u")
    assert [rate_limit.reserve_attempt(chave, "1.1.1.1") for _ in range(7)] == [True] * 5 + [False] * 2


def test_senha_certa_nao_consome_o_limite_por_ip():
    make_user("p", email="p@exemplo.invalid")
    make_user("semmail")
    cliente = ApiClient()
    for _ in range(rate_limit.MAX_ATTEMPTS_PER_IP + 1):
        assert cliente.post("/login", json={"username": "semmail", "password": PASSWORD}).status_code == 200


# 5. senhas comuns são recusadas
@pytest.mark.parametrize("senha", ["12345678", "password", "qwertyuiop"])
def test_senha_comum_e_recusada(admin_client, senha):
    resposta = admin_client.post("/users", json={"username": "novo", "password": senha})
    assert resposta.status_code == 400 and "comum" in resposta.json()["detail"]


# 6. o arquivo original não fica em cache
def test_download_nao_pode_ficar_em_cache(cliente, dataset_id):  # noqa: F811
    assert cliente.get(f"/datasets/{dataset_id}/download")["Cache-Control"] == "no-store"
