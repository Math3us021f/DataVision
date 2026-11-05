"""Limite de tentativas: por usuário e por IP, sem crescer para sempre."""

import time

import pytest

from core import rate_limit
from tests.conftest import ApiClient


def test_trocar_o_usuario_a_cada_tentativa_nao_escapa_do_limite_por_ip():
    for i in range(rate_limit.MAX_ATTEMPTS_PER_IP):
        rate_limit.register_failed_attempt(("1.1.1.1", f"u{i}"), "1.1.1.1")
    assert rate_limit.is_locked_out(("1.1.1.1", "usuario-novo"), "1.1.1.1")
    assert not rate_limit.is_locked_out(("2.2.2.2", "usuario-novo"), "2.2.2.2")  # outro IP não é afetado


@pytest.mark.django_db
def test_login_com_usuarios_inventados_acaba_em_429():
    cliente = ApiClient()
    codigos = [cliente.post("/login", json={"username": f"fantasma{i}", "password": "qualquer-senha-1"}).status_code for i in range(31)]
    assert codigos[:30] == [401] * 30 and codigos[30] == 429


def test_consultar_nao_cria_entrada():
    assert not rate_limit.is_locked_out(("9.9.9.9", "ninguem"), "9.9.9.9")
    assert rate_limit._failed_attempts == {}


def test_entradas_antigas_sao_varridas(monkeypatch):
    velho = time.monotonic() - rate_limit.LOCKOUT_SECONDS - 1
    for i in range(rate_limit.SWEEP_ABOVE_KEYS + 1):
        rate_limit._failed_attempts[("ip", f"u{i}")] = [velho]
    monkeypatch.setattr(rate_limit, "_last_sweep", 0.0)
    rate_limit.register_failed_attempt(("ip", "novo"))
    assert list(rate_limit._failed_attempts) == [("ip", "novo")]
