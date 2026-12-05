"""De onde vêm os bytes de um dataset. Hoje só o upload (MinIO).

Regra: nenhum outro módulo importa storage.get_minio_client() diretamente.
Todo acesso ao arquivo (guardar ou buscar) passa por aqui.
"""

import io
import os
import uuid

from core import storage


def store(content: bytes, extension: str) -> str:
    """Salva `content` no MinIO e devolve o object_key gerado pelo servidor.

    O nome é sempre gerado aqui (uuid4 + extensão) — nunca vem do usuário,
    para não depender de entrada externa na hora de montar o caminho no bucket.
    """
    object_key = f"{uuid.uuid4().hex}{extension}"
    storage.get_minio_client().put_object(
        os.environ["MINIO_BUCKET"], object_key, io.BytesIO(content), length=len(content)
    )
    return object_key


def fetch(object_key: str) -> tuple[bytes, str]:
    """(conteúdo, versão). No upload o arquivo nunca muda, então a versão é o próprio object_key."""
    response = storage.get_minio_client().get_object(os.environ["MINIO_BUCKET"], object_key)
    try:
        content = response.read()
    finally:
        response.close()
        response.release_conn()
    return content, object_key
