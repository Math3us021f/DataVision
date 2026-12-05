from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Scalar = str | int | float | bool
AggName = Literal["sum", "mean", "count", "min", "max", "count_distinct"]
FilterOp = Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "contains"]
ChartType = Literal["bar", "line", "pie", "kpi"]
TimeGrain = Literal["day", "month", "year"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FilterSpec(_Strict):
    column: str = Field(max_length=200)
    op: FilterOp
    value: Scalar | Annotated[list[Scalar], Field(max_length=100)]


class MetricSpec(_Strict):
    column: str = Field(max_length=200)
    agg: AggName


class DimensionSpec(_Strict):
    column: str = Field(max_length=200)
    time_grain: TimeGrain | None = None


class QuerySpec(_Strict):
    chart: ChartType
    dimension: DimensionSpec | None = None
    metrics: list[MetricSpec] = Field(min_length=1, max_length=4)
    filters: list[FilterSpec] = Field(default_factory=list, max_length=10)
    limit: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def _check_shape(self) -> "QuerySpec":
        if self.chart == "kpi":
            if self.dimension is not None or len(self.metrics) != 1:
                raise ValueError("kpi: sem dimensão e com exatamente 1 métrica")
        elif self.dimension is None:
            raise ValueError("Informe a dimensão do gráfico")
        if self.chart == "pie" and len(self.metrics) != 1:
            raise ValueError("pie: exatamente 1 métrica")
        return self


MAX_DASHBOARD_WIDGETS = 12


class LayoutItem(BaseModel):
    """Posição e tamanho de um widget no grid (react-grid-layout)."""

    model_config = ConfigDict(extra="ignore")  # react-grid-layout inclui "moved", "static" etc.
    i: str = Field(max_length=20)  # índice do widget como string ("0", "1", ...)
    x: int = Field(ge=0, le=12)
    y: int = Field(ge=0)
    w: int = Field(ge=1, le=12)
    h: int = Field(ge=1, le=20)


class DashboardSpec(_Strict):
    """O que é salvo: os gráficos (cada um uma QuerySpec) e os filtros globais da tela."""

    widgets: list[QuerySpec] = Field(max_length=MAX_DASHBOARD_WIDGETS)
    filters: list[FilterSpec] = Field(default_factory=list, max_length=10)
    layout: list[LayoutItem] | None = Field(default=None, max_length=MAX_DASHBOARD_WIDGETS)


class DashboardOut(DashboardSpec):
    updated_at: datetime


class WidgetSuggestion(BaseModel):
    title: str
    spec: QuerySpec


class QueryResult(BaseModel):
    categories: list[str]
    series: list["SeriesOut"]
    total_rows_matched: int
    truncated: bool


class SeriesOut(BaseModel):
    name: str
    data: list[float | None]


QueryResult.model_rebuild()
