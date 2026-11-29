"""Organizações: isolamento entre empresas, papéis, limite de contas e suporte somente leitura."""

import pytest

from accounts.models import Organization, User
from audit.models import AuditLog
from datasets.models import Dataset
from tests.conftest import PASSWORD, ApiClient, logged_client, make_user
from tests.test_datasets_api import enviar, minio  # noqa: F401 (fixture)

pytestmark = pytest.mark.django_db

SENHA = "senha-forte-123x"
BAR = {"chart": "bar", "dimension": {"column": "cidade"}, "metrics": [{"column": "valor", "agg": "sum"}]}
LEITURAS = [("get", "profile"), ("get", "sample"), ("get", "rows"), ("get", "download"), ("get", "dashboard"), ("get", "suggested-dashboard"), ("post", "query")]
ESCRITAS = [("patch", ""), ("post", "profile"), ("put", "dashboard"), ("delete", "dashboard"), ("delete", "")]


def chamar(cliente, metodo, ident, sufixo):
    url = f"/datasets/{ident}/{sufixo}".rstrip("/")
    corpo = {"patch": {"name": "novo"}, "put": {"widgets": [BAR]}, "post": BAR if sufixo == "query" else None}.get(metodo)
    return getattr(cliente, metodo)(url, json=corpo) if corpo is not None else getattr(cliente, metodo)(url)


@pytest.fixture
def acme(db):
    org = Organization.objects.create(name="Acme")
    chefe = make_user("acme_chefe", organization=org, is_org_admin=True)
    ana = make_user("acme_ana", organization=org)
    bia = make_user("acme_bia", organization=org)
    return {"org": org, "chefe": chefe, "ana": ana, "bia": bia}


@pytest.fixture
def de_ana(acme, minio):  # noqa: F811
    cliente = logged_client(acme["ana"])
    ident = enviar(cliente).json()["id"]
    assert cliente.post(f"/datasets/{ident}/profile").status_code == 200
    return ident


@pytest.fixture
def intruso(db):
    return logged_client(make_user("intruso", organization=Organization.objects.create(name="Outra"), is_org_admin=True))


@pytest.mark.parametrize("metodo, sufixo", LEITURAS + ESCRITAS)
def test_outra_empresa_recebe_404_em_tudo(de_ana, intruso, metodo, sufixo):
    assert chamar(intruso, metodo, de_ana, sufixo).status_code == 404
    assert Dataset.objects.filter(pk=de_ana).exists()


def test_listagem_e_da_empresa_com_autor_e_can_edit(acme, de_ana, intruso):
    [item] = logged_client(acme["bia"]).get("/datasets").json()
    assert (item["id"], item["owner"], item["can_edit"]) == (de_ana, "acme_ana", False)
    assert logged_client(acme["chefe"]).get("/datasets").json()[0]["can_edit"] is True
    assert intruso.get("/datasets").json() == []


@pytest.mark.parametrize("metodo, sufixo", ESCRITAS)
def test_colega_le_mas_nao_altera(acme, de_ana, metodo, sufixo):
    bia = logged_client(acme["bia"])
    assert chamar(bia, "get", de_ana, "sample").status_code == 200
    assert chamar(bia, metodo, de_ana, sufixo).status_code == 403


@pytest.mark.parametrize("metodo, sufixo", ESCRITAS)
def test_admin_da_empresa_altera_o_que_e_de_todos(acme, de_ana, metodo, sufixo):
    assert chamar(logged_client(acme["chefe"]), metodo, de_ana, sufixo).status_code in (200, 204)


@pytest.mark.parametrize("metodo, sufixo", [par for par in LEITURAS if par[1] != "dashboard"])
def test_suporte_le_dados_de_cliente_e_fica_auditado(acme, de_ana, admin_client, metodo, sufixo):
    assert chamar(admin_client, metodo, de_ana, sufixo).status_code == 200
    assert chamar(admin_client, metodo, de_ana, sufixo).status_code == 200
    [registro] = AuditLog.objects.filter(action="support_access")  # um por dataset por hora
    assert registro.target == acme["ana"] and registro.details == f"organização=Acme dataset={de_ana}"


@pytest.mark.parametrize("metodo, sufixo", ESCRITAS)
def test_suporte_nao_altera_nada(de_ana, admin_client, metodo, sufixo):
    assert chamar(admin_client, metodo, de_ana, sufixo).status_code == 403
    assert Dataset.objects.get(pk=de_ana).original_name == "vendas.csv"


def test_suporte_lista_por_empresa_e_so_ele_pode(acme, de_ana, admin_client, intruso):
    url = f"/datasets?organization_id={acme['org'].pk}"
    assert [(d["id"], d["can_edit"]) for d in admin_client.get(url).json()] == [(de_ana, False)]
    assert AuditLog.objects.filter(action="support_access").count() == 1
    assert intruso.get(url).status_code == 404


def novo(cliente, nome, **extra):
    return cliente.post("/users", json={"username": nome, "password": SENHA, **extra})


def test_limite_de_um_admin_e_dois_usuarios_ativos(admin_client):
    org = admin_client.post("/organizations", json={"name": "Nova"}).json()
    base = {"organization_id": org["id"]}
    assert novo(admin_client, "n1", is_org_admin=True, **base).status_code == 201
    assert novo(admin_client, "n2", is_org_admin=True, **base).status_code == 409
    assert [novo(admin_client, n, **base).status_code for n in ("n3", "n4", "n5")] == [201, 201, 409]

    n3 = User.objects.get(username="n3").pk
    assert admin_client.patch(f"/users/{n3}", json={"is_active": False}).status_code == 200  # libera a vaga
    assert novo(admin_client, "n5", **base).status_code == 201
    assert admin_client.patch(f"/users/{n3}", json={"is_active": True}).status_code == 409


def test_datavision_nao_tem_limite(admin_client):
    assert [novo(admin_client, f"d{i}").status_code for i in range(4)] == [201] * 4


def test_admin_da_empresa_gerencia_so_a_propria(acme, admin, intruso):
    org2 = Organization.objects.create(name="Vazia")
    chefe = logged_client(acme["chefe"])
    assert {u["username"] for u in chefe.get("/users").json()["items"]} == {"acme_chefe", "acme_ana", "acme_bia"}
    assert chefe.get("/users/summary").json()["total"] == 3
    assert novo(chefe, "x1").status_code == 409  # cheia
    assert chefe.patch(f"/users/{acme['bia'].pk}", json={"is_active": False}).status_code == 200
    assert novo(chefe, "x2", organization_id=org2.pk).status_code == 404
    assert novo(chefe, "x3", is_admin=True).status_code == 403
    criado = novo(chefe, "x4")
    assert criado.status_code == 201 and User.objects.get(username="x4").organization == acme["org"]
    assert chefe.put(f"/users/{acme['ana'].pk}/password", json={"new_password": SENHA}).status_code == 204

    for alvo in (admin, User.objects.get(username="intruso")):
        assert chefe.patch(f"/users/{alvo.pk}", json={"is_active": False}).status_code == 404
        assert chefe.put(f"/users/{alvo.pk}/password", json={"new_password": SENHA}).status_code == 404
    assert chefe.put(f"/users/{acme['chefe'].pk}/password", json={"new_password": SENHA}).status_code == 400
    assert chefe.delete(f"/users/{acme['ana'].pk}").status_code == 403
    assert chefe.patch(f"/users/{acme['ana'].pk}/email", json={"email": "a@exemplo.com"}).status_code == 403
    assert chefe.get("/organizations").status_code == 403
    assert chefe.get("/audit-logs").status_code == 403


def test_usuario_comum_nao_gerencia_contas(acme):
    ana = logged_client(acme["ana"])
    assert ana.get("/users").status_code == 403
    assert novo(ana, "y").status_code == 403


def test_organizacao_com_nome_repetido_ou_anonimo(admin_client):
    assert admin_client.post("/organizations", json={"name": "Z"}).status_code == 201
    assert admin_client.post("/organizations", json={"name": "z"}).status_code == 409
    assert admin_client.post("/organizations", json={"name": "  "}).status_code == 400
    assert ApiClient().get("/organizations").status_code == 401


def test_me_informa_empresa_e_papel(acme):
    corpo = logged_client(acme["chefe"]).get("/me").json()
    assert (corpo["organization"], corpo["is_org_admin"]) == ("Acme", True)
    assert ApiClient().post("/login", json={"username": "acme_ana", "password": PASSWORD}).status_code == 200


def mover(cliente, user, organization, is_org_admin=False):
    return cliente.patch(f"/users/{user.pk}/organization", json={"organization_id": organization.pk, "is_org_admin": is_org_admin})


def test_plataforma_move_usuario_e_define_o_papel(admin_client, acme):
    pessoa = make_user("solta")
    assert mover(admin_client, pessoa, acme["org"]).status_code == 409  # Acme já tem 2 usuários
    nova = Organization.objects.create(name="Nova")
    resposta = mover(admin_client, pessoa, nova, True)
    assert (resposta.json()["organization"], resposta.json()["is_org_admin"]) == ("Nova", True)
    assert AuditLog.objects.get(action="change_organization").details == "DataVision → Nova (admin da empresa)"
    assert mover(admin_client, acme["ana"], acme["org"], True).status_code == 409  # já há um admin


def test_quem_tem_datasets_nao_muda_de_empresa(admin_client, acme, de_ana):
    assert mover(admin_client, acme["ana"], Organization.objects.create(name="Nova")).status_code == 409
    assert User.objects.get(pk=acme["ana"].pk).organization == acme["org"]


def test_so_a_plataforma_move_e_admin_da_plataforma_nao_sai(admin_client, admin, acme):
    nova = Organization.objects.create(name="Nova")
    assert mover(logged_client(acme["chefe"]), acme["ana"], nova).status_code == 403
    assert mover(admin_client, admin, nova).status_code == 400
