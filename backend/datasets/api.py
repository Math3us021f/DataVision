"""Datasets do próprio usuário: enviar, listar, excluir, perfilar e ver uma amostra."""

import logging
from datetime import datetime
from typing import Annotated

from django.http import HttpResponse
from ninja import File, Router, Schema, Status, UploadedFile
from pydantic import ConfigDict, Field

from accounts.auth import SessionAuth
from datasets import services

logger = logging.getLogger("datavision")
router = Router(tags=["datasets"])
session_auth = SessionAuth()


class DatasetOut(Schema):
    id: int
    original_name: str
    format: str
    size_bytes: int
    # Só a listagem preenche estes dois; a resposta do upload não os traz.
    created_at: datetime | None = None
    profiled: bool = False
    description: str = ""
    is_favorite: bool = False
    owner: str = ""
    can_edit: bool = False


class DatasetUpdateIn(Schema):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    is_favorite: bool | None = None


class TopValueOut(Schema):
    value: str
    count: int


class HistogramOut(Schema):
    bin_edges: list[float]
    counts: list[int]


class ColumnProfileOut(Schema):
    column_name: str
    inferred_type: str
    null_count: int
    distinct_count: int
    min_value: float | None = None
    max_value: float | None = None
    mean_value: float | None = None
    median_value: float | None = None
    top_values: list[TopValueOut] | None = None
    histogram: HistogramOut | None = None


class DatasetProfileOut(Schema):
    row_count: int
    duplicate_row_count: int
    columns: list[ColumnProfileOut]


class DatasetSampleOut(Schema):
    columns: list[str]
    rows: list[list[str | None]]
    total_rows: int
    sample_size: int


class DatasetRowsOut(Schema):
    columns: list[str]
    rows: list[list[str | None]]
    total_rows: int
    offset: int
    limit: int


# "upload" vem antes das rotas com {dataset_id} (e estas só aceitam números), para nunca serem confundidos.
@router.post("/datasets/upload", auth=session_auth, response={201: DatasetOut}, summary="Envia um arquivo CSV ou Excel")
def upload_dataset(request, file: File[UploadedFile]):
    return Status(201, services.save_uploaded_dataset(request.auth, file.name, file.size, file.read))


@router.get("/datasets", auth=session_auth, response=list[DatasetOut], summary="Datasets da empresa (mais novos primeiro)")
def list_my_datasets(request, organization_id: int | None = None):
    """Os da própria empresa. `organization_id` de outra: só o admin da plataforma (suporte, somente leitura)."""
    return services.list_datasets_for_user(request.auth, organization_id)


@router.delete("/datasets/{int:dataset_id}", auth=session_auth, response={204: None}, summary="Exclui um dataset")
def delete_dataset(request, dataset_id: int):
    dataset = services.get_editable_dataset(dataset_id, request.auth)
    services.delete_dataset(dataset)
    logger.info("Dataset excluído: id=%s owner_id=%s", dataset_id, request.auth.pk)
    return Status(204, None)


@router.post("/datasets/{int:dataset_id}/profile", auth=session_auth, response=DatasetProfileOut, summary="Calcula (ou recalcula) o perfil")
def create_profile(request, dataset_id: int):
    dataset = services.get_editable_dataset(dataset_id, request.auth)
    return services.create_profile_for_dataset(dataset, request.auth)


@router.get("/datasets/{int:dataset_id}/profile", auth=session_auth, response=DatasetProfileOut, summary="Perfil salvo")
def get_profile(request, dataset_id: int):
    return services.get_stored_profile(services.get_readable_dataset(dataset_id, request.auth))


@router.get("/datasets/{int:dataset_id}/sample", auth=session_auth, response=DatasetSampleOut, summary="Primeiras linhas do arquivo")
def get_sample(request, dataset_id: int):
    return services.get_dataset_sample(services.get_readable_dataset(dataset_id, request.auth))


@router.patch("/datasets/{int:dataset_id}", auth=session_auth, response=DatasetOut, summary="Renomeia, descreve ou favorita um dataset")
def update_dataset(request, dataset_id: int, data: DatasetUpdateIn):
    dataset = services.get_editable_dataset(dataset_id, request.auth)
    return services.update_dataset(dataset, data.name, data.description, data.is_favorite)


@router.get("/datasets/{int:dataset_id}/download", auth=session_auth, summary="Baixa o arquivo original")
def download_dataset(request, dataset_id: int):
    content, content_type, disposition = services.read_original(services.get_readable_dataset(dataset_id, request.auth))
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = disposition
    response["Cache-Control"] = "no-store"  # dado do usuário: sem cópia no cache do navegador
    return response


@router.get("/datasets/{int:dataset_id}/rows", auth=session_auth, response=DatasetRowsOut, summary="Linhas do arquivo, paginadas e ordenáveis")
def get_rows(request, dataset_id: int, offset: int = 0, limit: int = 50, sort_by: Annotated[str, Field(max_length=200)] | None = None, desc: bool = False):
    dataset = services.get_readable_dataset(dataset_id, request.auth)
    return services.get_dataset_rows(dataset, offset, limit, sort_by, desc)
