import threading
import time

MAX_ATTEMPTS = 5
MAX_ATTEMPTS_PER_IP = 30  # trocar o usuário a cada tentativa não escapa deste teto
LOCKOUT_SECONDS = 60.0
SWEEP_ABOVE_KEYS = 1000
SWEEP_EVERY_SECONDS = 10.0

# Chave = (ip, username) no login; cada uso escolhe a sua. Em memória: some num restart e não é compartilhado
# entre processos/réplicas — suficiente para o MVP com um único processo da app,
# mas é uma limitação conhecida se a aplicação escalar para múltiplas réplicas
# (nesse caso, precisaria de um armazenamento compartilhado, ex: Redis).
_failed_attempts: dict[tuple[str, str], list[float]] = {}
_lock = threading.RLock()  # o gunicorn atende com várias threads
_last_sweep = 0.0


def _ip_key(ip: str) -> tuple[str, str]:
    return ("por-ip", ip)


def _recent_count(key: tuple[str, str]) -> int:
    """Tentativas dentro da janela. Chamar com o _lock. Só lê: não cria entrada para quem nunca errou."""
    cutoff = time.monotonic() - LOCKOUT_SECONDS
    kept = [t for t in _failed_attempts.get(key, ()) if t > cutoff]
    if kept:
        _failed_attempts[key] = kept
    else:
        _failed_attempts.pop(key, None)
    return len(kept)


def is_locked_out(key: tuple[str, str], ip: str | None = None) -> bool:
    with _lock:
        return _recent_count(key) >= MAX_ATTEMPTS or (ip is not None and _recent_count(_ip_key(ip)) >= MAX_ATTEMPTS_PER_IP)


def register_failed_attempt(key: tuple[str, str], ip: str | None = None) -> None:
    global _last_sweep
    now = time.monotonic()
    with _lock:
        for k in (key,) if ip is None else (key, _ip_key(ip)):
            _failed_attempts.setdefault(k, []).append(now)
        # Chaves de quem nunca voltou (ex.: usuários inventados) só saem aqui; sem isso o dicionário só cresce.
        if len(_failed_attempts) > SWEEP_ABOVE_KEYS and now - _last_sweep > SWEEP_EVERY_SECONDS:
            _last_sweep = now
            for k in [k for k, times in _failed_attempts.items() if times[-1] <= now - LOCKOUT_SECONDS]:
                del _failed_attempts[k]


def reserve_attempt(key: tuple[str, str], ip: str | None = None) -> bool:
    """Confere o limite e já conta a tentativa, num passo só: requisições simultâneas não passam juntas enquanto a
    senha é verificada. False = bloqueado. Se a senha estiver certa, devolva a vaga com release_attempt."""
    with _lock:
        if is_locked_out(key, ip):
            return False
        register_failed_attempt(key, ip)
        return True


def release_attempt(key: tuple[str, str], ip: str | None = None) -> None:
    with _lock:
        for k in (key,) if ip is None else (key, _ip_key(ip)):
            if _failed_attempts.get(k):
                _failed_attempts[k].pop()
                if not _failed_attempts[k]:
                    del _failed_attempts[k]


def reset_attempts(key: tuple[str, str]) -> None:
    with _lock:
        _failed_attempts.pop(key, None)  # o contador por IP não zera: um login certo não apaga as tentativas erradas
