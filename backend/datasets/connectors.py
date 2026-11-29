"""De onde vêm os bytes de um dataset. Hoje só o upload (MinIO)."""

import os

from core import storage


def fetch(object_key: str) -> tuple[bytes, str]:
    """(conteúdo, versão). No upload o arquivo nunca muda, então a versão é o próprio object_key."""
    response = storage.get_minio_client().get_object(os.environ["MINIO_BUCKET"], object_key)
    try:
        content = response.read()
    finally:
        response.close()
        response.release_conn()
    return content, object_key
