"""Regras de negócio de datasets: upload, exclusão em cascata, perfilamento e amostra.

As rotas em datasets/api.py ficam só com a camada HTTP (validação da entrada e códigos de status) e chamam
estas funções para o resto.
"""

import io
import logging
import os
import uuid
import zipfile
from datetime import timedelta

import pandas as pd
from django.db import transaction
from django.db.models import Exists, OuterRef, Sum
from django.utils import timezone
from django.utils.http import content_disposition_header
from ninja.errors import HttpError

from accounts.models import Organization
from analytics import runtime
from analytics.runtime import dataframe_cache, load_dataframe_cached
from audit.models import AuditLog
from audit.services import log_action
from core import storage
from datasets.models import Dataset, DatasetColumn, DatasetColumnTopValue, DatasetProfile
from datasets.profiling import load_dataframe, profile_dataframe

logger = logging.getLogger("datavision")

MAX_UPLOAD_BYTES = 10_000_000  # 10 MB
MAX_DATASETS_PER_USER = 50
MAX_BYTES_PER_USER = 200_000_000  # 200 MB somados
SAMPLE_ROWS = 20
MAX_ROWS_PER_PAGE = 100
MAX_NAME_LENGTH = 255
MAX_DESCRIPTION_LENGTH = 500
CONTENT_TYPES = {".csv": "text/csv; charset=utf-8", ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


MAX_XLSX_UNCOMPRESSED_BYTES = 100_000_000  # 100 MB já descompactado


def _is_valid_xlsx(content: bytes) -> bool:
    # .xlsx é, por baixo dos panos, um arquivo ZIP — todo ZIP começa com essa assinatura de bytes.
    if content[:4] != b"PK\x03\x04":
        return False
    # "Bomba zip": um ZIP pequeno pode virar gigabytes ao ser aberto e esgotar a memória do servidor no perfilamento.
    # Soma o tamanho descompactado declarado de cada parte; o zipfile (usado pelo openpyxl) não lê além do declarado.
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            return sum(info.file_size for info in archive.infolist()) <= MAX_XLSX_UNCOMPRESSED_BYTES
    except zipfile.BadZipFile:
        return False


def _is_valid_csv(content: bytes) -> bool:
    # Não existe uma "assinatura mágica" para CSV (é texto puro). O melhor que dá para verificar sem interpretar o
    # conteúdo de verdade é: decodifica como texto e não tem bytes nulos (um arquivo binário disfarçado de .csv
    # normalmente falha aqui).
    if b"\x00" in content:
        return False
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


ALLOWED_FORMATS = {
    ".csv": _is_valid_csv,
    ".xlsx": _is_valid_xlsx,
}


def save_uploaded_dataset(user, filename: str, size: int, read_content) -> dict:
    """Valida, armazena no MinIO e registra um dataset novo. Levanta HttpError em caso de erro.

    `size` é o tamanho que o Django já conhece do arquivo recebido e `read_content()` devolve o conteúdo: assim um
    arquivo grande demais é recusado (413) sem nem ser lido para a memória."""
    extension = os.path.splitext(filename or "")[1].lower()
    if extension not in ALLOWED_FORMATS:
        raise HttpError(403, "Formato de arquivo não permitido")

    if size > MAX_UPLOAD_BYTES:
        raise HttpError(413, "Arquivo grande demais")

    # shortcut: dois envios simultâneos do mesmo usuário podem passar juntos e ultrapassar a cota por um arquivo; travar
    # a linha do usuário se isso virar problema.
    mine = Dataset.objects.filter(owner=user)
    if mine.count() >= MAX_DATASETS_PER_USER or (mine.aggregate(Sum("size_bytes"))["size_bytes__sum"] or 0) + size > MAX_BYTES_PER_USER:
        raise HttpError(409, "Limite de datasets atingido. Exclua algum para enviar outro.")

    content = read_content()
    if not ALLOWED_FORMATS[extension](content):
        raise HttpError(400, "O conteúdo do arquivo não corresponde ao formato declarado pela extensão")

    # Nome de armazenamento gerado pelo servidor — nunca usamos o nome original do arquivo como caminho no MinIO,
    # para não depender de entrada do usuário na hora de montar o object_key.
    object_key = f"{uuid.uuid4().hex}{extension}"
    storage.get_minio_client().put_object(os.environ["MINIO_BUCKET"], object_key, io.BytesIO(content), length=len(content))

    try:
        dataset = Dataset.objects.create(owner=user, original_name=filename, object_key=object_key, format=extension, size_bytes=len(content))
    except Exception:
        _remove_from_minio(object_key)  # sem a linha no banco o arquivo ficaria órfão para sempre
        raise
    logger.info("Dataset enviado: id=%s owner_id=%s original_name=%r size_bytes=%s", dataset.pk, user.pk, filename, len(content))
    return {"id": dataset.pk, "original_name": dataset.original_name, "format": dataset.format, "size_bytes": dataset.size_bytes, "owner": user.username, "can_edit": True}


def delete_dataset(dataset: Dataset) -> None:
    """Apaga o dataset por completo: as linhas no banco (o perfil, as colunas, os valores frequentes e o dashboard
    vão junto, em cascata) e o arquivo no MinIO. Usada pelo próprio dono e pela exclusão forçada de um usuário.

    Ordem: o banco primeiro, o MinIO só DEPOIS do commit. Apagar no MinIO não tem volta; se fosse antes e a transação
    de quem chama desse erro, o banco voltaria atrás e o dataset ficaria apontando para um arquivo que não existe."""
    object_key = dataset.object_key
    dataframe_cache.evict(object_key)  # libera a memória do arquivo apagado
    dataset.delete()
    transaction.on_commit(lambda: _remove_from_minio(object_key))  # fora de transação, roda na hora


def _remove_from_minio(object_key: str) -> None:
    try:
        storage.get_minio_client().remove_object(os.environ["MINIO_BUCKET"], object_key)
    except Exception as exc:
        # Não travamos a exclusão por causa do MinIO: preferimos um objeto órfão (que pode ser limpo depois) a deixar a
        # pessoa presa para sempre.
        logger.warning("Falha ao remover objeto do MinIO: object_key=%s erro=%s", object_key, type(exc).__name__)


def _can_manage(dataset: Dataset, user) -> bool:
    """Altera quem enviou, ou quem administra a empresa (o admin da plataforma, só na própria)."""
    if dataset.owner.organization_id != user.organization_id:
        return False
    return dataset.owner_id == user.pk or user.is_org_admin or user.is_admin


def _record_support_access(admin, details: str, target=None) -> None:
    """Um registro por alvo por hora: uma tela com vários gráficos não vira dezenas de linhas."""
    since = timezone.now() - timedelta(hours=1)
    if not AuditLog.objects.filter(actor=admin, action=AuditLog.Action.SUPPORT_ACCESS, details=details, created_at__gte=since).exists():
        log_action(admin, AuditLog.Action.SUPPORT_ACCESS, target=target, details=details)


def list_datasets_for_user(user, organization_id: int | None = None) -> list[dict]:
    organization_id = organization_id or user.organization_id
    if organization_id != user.organization_id:
        organization = Organization.objects.filter(pk=organization_id).first() if user.is_admin else None
        if organization is None:
            raise HttpError(404, "Organização não encontrada")
        _record_support_access(user, f"organização={organization.name} lista")
    has_profile = DatasetProfile.objects.filter(dataset=OuterRef("pk"))
    rows = Dataset.objects.filter(owner__organization_id=organization_id).select_related("owner").annotate(profiled=Exists(has_profile)).order_by("-id")
    return [
        {
            "id": d.pk, "original_name": d.original_name, "format": d.format, "size_bytes": d.size_bytes,
            "created_at": d.created_at, "profiled": d.profiled, "description": d.description, "is_favorite": d.is_favorite,
            "owner": d.owner.username, "can_edit": _can_manage(d, user),
        }
        for d in rows
    ]


def get_readable_dataset(dataset_id: int, user) -> Dataset:
    """Dataset da própria empresa; o admin da plataforma lê o de qualquer uma, com registro na auditoria.
    Para os demais, 404 (não 403), para não revelar se existe."""
    dataset = Dataset.objects.select_related("owner__organization").filter(pk=dataset_id).first()
    if dataset is not None and dataset.owner.organization_id == user.organization_id:
        return dataset
    if dataset is not None and user.is_admin:
        _record_support_access(user, f"organização={dataset.owner.organization.name} dataset={dataset.pk}", target=dataset.owner)
        return dataset
    raise HttpError(404, "Dataset não encontrado")


def get_editable_dataset(dataset_id: int, user) -> Dataset:
    dataset = get_readable_dataset(dataset_id, user)
    if not _can_manage(dataset, user):
        raise HttpError(403, "Você pode ver este dataset, mas não alterá-lo")
    return dataset


def _run_limited(task):
    """Toda leitura do arquivo com o Pandas divide as mesmas vagas das consultas, para não esgotar a memória."""
    try:
        return runtime.run_limited(task)
    except runtime.QueryBusyError as exc:
        raise HttpError(503, "O servidor está ocupado com outras consultas. Tente de novo em instantes.") from exc


def create_profile_for_dataset(dataset: Dataset, user) -> dict:
    result = _run_limited(lambda: profile_dataframe(load_dataframe(dataset.object_key, dataset.format)))

    with transaction.atomic():
        DatasetProfile.objects.filter(dataset=dataset).delete()
        dataset.columns.all().delete()  # os valores frequentes vão junto, em cascata
        DatasetProfile.objects.create(dataset=dataset, row_count=result["row_count"], duplicate_row_count=result["duplicate_row_count"])

        columns = DatasetColumn.objects.bulk_create(
            [
                DatasetColumn(
                    dataset=dataset,
                    column_name=col["column_name"],
                    inferred_type=col["inferred_type"],
                    null_count=col["null_count"],
                    distinct_count=col["distinct_count"],
                    min_value=col["min_value"],
                    max_value=col["max_value"],
                    mean_value=col["mean_value"],
                    median_value=col["median_value"],
                    histogram=col["histogram"] or None,
                )
                for col in result["columns"]
            ]
        )
        DatasetColumnTopValue.objects.bulk_create(
            [
                DatasetColumnTopValue(column=column, value=top["value"], occurrence_count=top["count"])
                for column, col in zip(columns, result["columns"])
                for top in col["top_values"] or []
            ]
        )

    logger.info("Dataset perfilado: id=%s owner_id=%s row_count=%s colunas=%s", dataset.pk, user.pk, result["row_count"], len(result["columns"]))
    return result


def get_stored_profile(dataset: Dataset) -> dict:
    profile = DatasetProfile.objects.filter(dataset=dataset).first()
    if profile is None:
        raise HttpError(404, "Este dataset ainda não foi perfilado")

    columns = list(dataset.columns.order_by("id").prefetch_related("top_values"))
    return {
        "row_count": profile.row_count,
        "duplicate_row_count": profile.duplicate_row_count,
        "columns": [
            {
                "column_name": c.column_name,
                "inferred_type": c.inferred_type,
                "null_count": c.null_count,
                "distinct_count": c.distinct_count,
                "min_value": c.min_value,
                "max_value": c.max_value,
                "mean_value": c.mean_value,
                "median_value": c.median_value,
                "histogram": c.histogram,
                # Os mais frequentes primeiro (a ordem da inserção desempata, como no FastAPI).
                "top_values": [
                    {"value": t.value, "count": t.occurrence_count}
                    for t in sorted(c.top_values.all(), key=lambda t: (-t.occurrence_count, t.id))
                ]
                or None,
            }
            for c in columns
        ],
    }


def get_column_types(dataset: Dataset) -> dict[str, str] | None:
    """nome da coluna -> inferred_type, do perfil salvo. None se o dataset ainda não foi perfilado."""
    if not DatasetProfile.objects.filter(dataset=dataset).exists():
        return None
    return dict(dataset.columns.values_list("column_name", "inferred_type"))


def _cell_to_str(value) -> str | None:
    """None para ausente (NaN/NaT); todo o resto vira texto — é uma amostra visual, não um valor que algum código vá
    reprocessar."""
    if pd.isna(value):
        return None
    return str(value)


def get_dataset_sample(dataset: Dataset) -> dict:
    return _run_limited(lambda: _read_sample(dataset))


def _read_sample(dataset: Dataset) -> dict:
    df = load_dataframe(dataset.object_key, dataset.format)
    sample = df.head(SAMPLE_ROWS)
    return {
        "columns": [str(c) for c in sample.columns],
        "rows": [[_cell_to_str(v) for v in row] for row in sample.itertuples(index=False, name=None)],
        "total_rows": len(df),
        "sample_size": len(sample),
    }


def update_dataset(dataset: Dataset, name: str | None, description: str | None, is_favorite: bool | None) -> dict:
    """Renomeia, descreve e/ou favorita. O nome só muda o que se vê (e o nome do download): o arquivo no MinIO tem
    sempre o object_key gerado pelo servidor."""
    fields = []
    if name is not None:
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            raise HttpError(400, f"O nome precisa ter de 1 a {MAX_NAME_LENGTH} caracteres.")
        dataset.original_name = name
        fields.append("original_name")
    if description is not None:
        description = description.strip()
        if len(description) > MAX_DESCRIPTION_LENGTH:
            raise HttpError(400, f"A descrição pode ter até {MAX_DESCRIPTION_LENGTH} caracteres.")
        dataset.description = description
        fields.append("description")
    if is_favorite is not None:
        dataset.is_favorite = is_favorite
        fields.append("is_favorite")
    if fields:
        dataset.save(update_fields=fields)
    return {
        "id": dataset.pk, "original_name": dataset.original_name, "format": dataset.format, "size_bytes": dataset.size_bytes,
        "created_at": dataset.created_at, "profiled": DatasetProfile.objects.filter(dataset=dataset).exists(),
        "description": dataset.description, "is_favorite": dataset.is_favorite,
        "owner": dataset.owner.username, "can_edit": True,
    }


def read_original(dataset: Dataset) -> tuple[bytes, str, str]:
    """(conteúdo, tipo, cabeçalho Content-Disposition) do arquivo original. Cabe na memória: o upload é limitado a 10 MB."""
    response = storage.get_minio_client().get_object(os.environ["MINIO_BUCKET"], dataset.object_key)
    try:
        content = response.read()
    finally:
        response.close()
        response.release_conn()
    name = dataset.original_name
    filename = name if name.lower().endswith(dataset.format) else name + dataset.format
    return content, CONTENT_TYPES[dataset.format], content_disposition_header(True, filename)


def get_dataset_rows(dataset: Dataset, offset: int, limit: int, sort_by: str | None, descending: bool) -> dict:
    """Uma página do arquivo inteiro, opcionalmente ordenada por uma coluna (a ordenação vale para todas as linhas)."""
    return _run_limited(lambda: _read_rows(dataset, offset, limit, sort_by, descending))


def _read_rows(dataset: Dataset, offset: int, limit: int, sort_by: str | None, descending: bool) -> dict:
    df = load_dataframe_cached(dataset.object_key, dataset.format)
    columns = [str(c) for c in df.columns]
    if sort_by is not None:
        if sort_by not in columns:
            raise HttpError(400, "Coluna inexistente.")
        series = df.iloc[:, columns.index(sort_by)]
        try:
            order = series.sort_values(ascending=not descending, kind="stable", na_position="last").index
        except TypeError:  # coluna com tipos misturados: compara como texto
            order = series.astype(str).sort_values(ascending=not descending, kind="stable").index
        df = df.loc[order]
    offset = max(0, offset)
    limit = max(1, min(limit, MAX_ROWS_PER_PAGE))
    page = df.iloc[offset : offset + limit]
    return {
        "columns": columns,
        "rows": [[_cell_to_str(v) for v in row] for row in page.itertuples(index=False, name=None)],
        "total_rows": len(df),
        "offset": offset,
        "limit": limit,
    }
