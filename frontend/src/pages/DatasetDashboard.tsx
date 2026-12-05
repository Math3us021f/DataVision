import { ArrowLeft, ChartColumn, Download, FileImage, FileText, Loader2, Plus, RotateCcw, Save, Sheet } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import ReactGridLayout, { type Layout } from "react-grid-layout";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";
import { useParams, useSearchParams } from "react-router-dom";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { FiltersBar } from "@/components/dashboard/FiltersBar";
import { WidgetCard } from "@/components/dashboard/WidgetCard";
import { WidgetSettingsDrawer } from "@/components/dashboard/WidgetSettingsDrawer";
import { SmartLink } from "@/components/SmartLink";
import { buttonStyles } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import {
  configFromSpec,
  filterToSpec,
  MAX_WIDGETS,
  newWidgetConfig,
  rawFromValue,
  specFromConfig,
  type Columns,
  type FilterDraft,
  type WidgetConfig,
} from "@/lib/dashboard";
import { exportToCsv, exportToPdf, exportToPng } from "@/lib/export";
import { cn, fullDate } from "@/lib/utils";
import type { Dataset, DatasetProfile, FilterSpec, LayoutItem, QuerySpec, SavedDashboard, WidgetSuggestion } from "@/types";

/** Gera layout padrão: KPIs com 3×2, demais gráficos com 6×4. */
function buildDefaultLayout(configs: WidgetConfig[]): Layout[] {
  let x = 0, y = 0, rowH = 0;
  return configs.map((c, i) => {
    const kpi = c.chart === "kpi";
    const w = kpi ? 3 : 6;
    const h = kpi ? 2 : 4;
    if (x + w > 12) { x = 0; y += rowH; rowH = 0; }
    const item: Layout = { i: String(i), x, y, w, h };
    rowH = Math.max(rowH, h);
    x += w;
    if (x >= 12) { x = 0; y += rowH; rowH = 0; }
    return item;
  });
}

/** Converte LayoutItem[] (do backend) para Layout[] (react-grid-layout). */
function fromSavedLayout(items: LayoutItem[]): Layout[] {
  return items.map(({ i, x, y, w, h }) => ({ i, x, y, w, h }));
}

type Phase = "loading" | "ready" | "unprofiled" | "missing" | "error";
interface WidgetState {
  id: number;
  config: WidgetConfig;
}

export default function DatasetDashboard() {
  const datasetId = Number(useParams().id);
  const organizationId = Number(useSearchParams()[0].get("org")) || null; // suporte a outra empresa
  const toast = useToast();
  const nextId = useRef(1);

  const [phase, setPhase] = useState<Phase>("loading");
  const [errorMessage, setErrorMessage] = useState("");
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [columns, setColumns] = useState<Columns>([]);
  const [widgets, setWidgets] = useState<WidgetState[]>([]);
  const [filters, setFilters] = useState<FilterDraft[]>([]);
  const [savedAt, setSavedAt] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [computing, setComputing] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportMenu, setExportMenu] = useState(false);
  const [settingsWidgetIdx, setSettingsWidgetIdx] = useState<number | null>(null);
  const [layout, setLayout] = useState<Layout[]>([]);
  const gridRef = useRef<HTMLDivElement>(null);
  const [gridWidth, setGridWidth] = useState(() => typeof window !== "undefined" ? window.innerWidth : 1200);

  const toWidgets = useCallback(
    (specs: QuerySpec[], cols: Columns): WidgetState[] =>
      specs.map((spec) => ({ id: nextId.current++, config: configFromSpec(spec, cols) })),
    [],
  );

  const loadSuggestions = useCallback(
    async (cols: Columns) => {
      const suggestions = await api<WidgetSuggestion[]>(`/datasets/${datasetId}/suggested-dashboard`);
      const ws = toWidgets(suggestions.map((s) => s.spec), cols);
      setWidgets(ws);
      setLayout(buildDefaultLayout(ws.map((w) => w.config)));
      setSavedAt(null);
      setDirty(false);
    },
    [datasetId, toWidgets],
  );

  const init = useCallback(async () => {
    setPhase("loading");
    try {
      const list = await api<Dataset[]>(organizationId ? `/datasets?organization_id=${organizationId}` : "/datasets");
      const current = list.find((d) => d.id === datasetId) ?? null;
      setDataset(current);
      if (!current) return setPhase("missing");

      let profile: DatasetProfile;
      try {
        profile = await api<DatasetProfile>(`/datasets/${datasetId}/profile`);
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return setPhase("unprofiled");
        throw e;
      }
      const cols = profile.columns;
      setColumns(cols);

      const saved = await api<SavedDashboard | null>(`/datasets/${datasetId}/dashboard`);
      if (saved) {
        const ws = toWidgets(saved.widgets, cols);
        setFilters(
          saved.filters
            .filter((f) => cols.some((c) => c.column_name === f.column))
            .map((f) => ({ id: nextId.current++, column: f.column, op: f.op, raw: rawFromValue(f.value) })),
        );
        setWidgets(ws);
        setLayout(saved.layout ? fromSavedLayout(saved.layout) : buildDefaultLayout(ws.map((w) => w.config)));
        setSavedAt(saved.updated_at);
        setDirty(false);
      } else {
        setFilters([]);
        await loadSuggestions(cols);
      }
      setPhase("ready");
    } catch (e) {
      setErrorMessage(e instanceof Error ? e.message : "Erro inesperado.");
      setPhase("error");
    }
  }, [datasetId, organizationId, loadSuggestions, toWidgets]);

  useEffect(() => {
    void init();
  }, [init]);

  // Mede a largura real do container para o ReactGridLayout (que precisa de px).
  useEffect(() => {
    if (!gridRef.current) return;
    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width;
      if (w) setGridWidth(w);
    });
    ro.observe(gridRef.current);
    return () => ro.disconnect();
  }, [phase]);

  const activeFilters = filters.map((f) => filterToSpec(f, columns)).filter((f): f is FilterSpec => f !== null);

  function updateWidget(id: number, config: WidgetConfig) {
    setWidgets((prev) => prev.map((w) => (w.id === id ? { ...w, config } : w)));
    setDirty(true);
  }
  function removeWidget(id: number) {
    setWidgets((prev) => {
      const next = prev.filter((w) => w.id !== id);
      // Renumera o layout: remove o item do índice removido e reajusta os seguintes.
      const removedIdx = prev.findIndex((w) => w.id === id);
      setLayout((prevL) => {
        const filtered = prevL.filter((l) => l.i !== String(removedIdx));
        return filtered.map((l) => {
          const idx = Number(l.i);
          return idx > removedIdx ? { ...l, i: String(idx - 1) } : l;
        });
      });
      return next;
    });
    setDirty(true);
  }
  function addWidget() {
    if (widgets.length >= MAX_WIDGETS) return toast(`Limite de ${MAX_WIDGETS} gráficos por dashboard.`, "error");
    const newConfig = newWidgetConfig(columns);
    const newIndex = widgets.length;
    setLayout((prev) => {
      // Coloca o novo widget no início da próxima linha disponível.
      const maxY = prev.reduce((m, l) => Math.max(m, l.y + l.h), 0);
      return [...prev, { i: String(newIndex), x: 0, y: maxY, w: 6, h: 4 }];
    });
    setWidgets((prev) => [...prev, { id: nextId.current++, config: newConfig }]);
    setDirty(true);
  }
  function addFilter() {
    if (columns.length === 0) return;
    setFilters((prev) => [...prev, { id: nextId.current++, column: columns[0].column_name, op: "eq", raw: "" }]);
  }
  function changeFilter(id: number, patch: Partial<FilterDraft>) {
    setFilters((prev) => prev.map((f) => (f.id === id ? { ...f, ...patch } : f)));
    setDirty(true);
  }
  function removeFilter(id: number) {
    setFilters((prev) => prev.filter((f) => f.id !== id));
    setDirty(true);
  }

  async function save() {
    setSaving(true);
    try {
      const saved = await api<SavedDashboard>(`/datasets/${datasetId}/dashboard`, {
        method: "PUT",
        body: JSON.stringify({
          widgets: widgets.map((w) => specFromConfig(w.config, columns, [])),
          filters: activeFilters,
          layout,
        }),
      });
      setSavedAt(saved.updated_at);
      setDirty(false);
      toast("Dashboard salvo.");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Não foi possível salvar.", "error");
    } finally {
      setSaving(false);
    }
  }

  async function reset() {
    setConfirmReset(false);
    try {
      await api(`/datasets/${datasetId}/dashboard`, { method: "DELETE" });
      setFilters([]);
      await loadSuggestions(columns);
      toast("Painel padrão restaurado.");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Não foi possível restaurar.", "error");
    }
  }

  async function computeProfile() {
    setComputing(true);
    try {
      await api(`/datasets/${datasetId}/profile`, { method: "POST" });
      await init();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Não foi possível calcular o perfil.", "error");
    } finally {
      setComputing(false);
    }
  }

  async function handleExport(format: "pdf" | "png" | "csv") {
    setExportMenu(false);
    if (format === "csv") { exportToCsv(datasetId); return; }
    setExporting(true);
    try {
      const name = dataset?.original_name ?? "dashboard";
      if (format === "pdf") await exportToPdf(name);
      else await exportToPng(name);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Não foi possível exportar.", "error");
    } finally {
      setExporting(false);
    }
  }

  const status = dirty ? "Alterações não salvas" : savedAt ? `Salvo em ${fullDate(savedAt)}` : "Painel padrão — ainda não salvo";

  return (
    <main className="flex flex-col gap-4 p-4 md:p-6 lg:px-7">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <SmartLink href="/app/datasets" className="inline-flex items-center gap-1 text-xs font-medium text-muted hover:text-accent">
            <ArrowLeft className="size-3.5" /> Datasets
          </SmartLink>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p id="dataset-name" className="truncate text-sm text-muted">
            {dataset?.original_name ?? " "}
          </p>
        </div>

        {phase === "ready" && dataset && !dataset.can_edit && (
          <span id="read-only" role="status" className="text-xs text-muted">Somente leitura: dataset de {dataset.owner}</span>
        )}
        {phase === "ready" && dataset?.can_edit && (
          <div className="flex flex-wrap items-center gap-2">
            <span id="save-status" role="status" className={cn("text-xs", dirty ? "font-medium text-warning" : "text-muted")}>
              {status}
            </span>
            <button type="button" id="reset-dashboard" onClick={() => setConfirmReset(true)} className={buttonStyles({ variant: "secondary" })}>
              <RotateCcw className="size-4" /> Restaurar padrão
            </button>
            <button type="button" id="add-widget" onClick={addWidget} className={buttonStyles({ variant: "secondary" })}>
              <Plus className="size-4" /> Adicionar gráfico
            </button>
            {/* Botão de exportação com menu dropdown */}
            <div className="relative">
              <button
                type="button"
                id="export-button"
                disabled={exporting || widgets.length === 0}
                onClick={() => setExportMenu((v) => !v)}
                className={buttonStyles({ variant: "secondary" })}
              >
                {exporting ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />}
                Exportar
              </button>
              {exportMenu && (
                <div
                  role="menu"
                  className="absolute right-0 top-full z-10 mt-1 w-44 rounded-lg border border-border bg-surface shadow-lg"
                  onBlur={() => setExportMenu(false)}
                >
                  <button type="button" role="menuitem" onClick={() => handleExport("pdf")}
                    className="flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-surface-2 rounded-t-lg">
                    <FileText className="size-4 text-muted" /> Exportar PDF
                  </button>
                  <button type="button" role="menuitem" onClick={() => handleExport("png")}
                    className="flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-surface-2">
                    <FileImage className="size-4 text-muted" /> Exportar PNG
                  </button>
                  <button type="button" role="menuitem" onClick={() => handleExport("csv")}
                    className="flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-surface-2 rounded-b-lg">
                    <Sheet className="size-4 text-muted" /> Baixar arquivo original
                  </button>
                </div>
              )}
            </div>
            <button type="button" id="save-dashboard" onClick={save} disabled={saving} className={buttonStyles({ variant: "primary" })}>
              {saving ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />} Salvar dashboard
            </button>
          </div>
        )}
      </header>

      {phase === "loading" && (
        <div className="space-y-4" aria-busy="true">
          <Skeleton className="h-20 w-full" />
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-72 w-full" />
            ))}
          </div>
        </div>
      )}

      {phase === "unprofiled" && (
        <Card className="mx-auto mt-10 max-w-md p-8 text-center" role="status">
          <span className="mx-auto grid size-12 place-items-center rounded-xl bg-accent-soft text-accent">
            <ChartColumn className="size-6" />
          </span>
          <p className="mt-4 font-semibold">Este dataset ainda não foi perfilado</p>
          <p className="mt-1 text-sm text-muted">O perfil descobre as colunas e os tipos, e é com ele que o painel é montado.</p>
          {dataset?.can_edit && <button type="button" onClick={computeProfile} disabled={computing} className={cn(buttonStyles({ variant: "primary" }), "mt-5")}>
            {computing && <Loader2 className="size-4 animate-spin" />} Calcular perfil e continuar
          </button>}
        </Card>
      )}

      {phase === "missing" && (
        <Card className="mx-auto mt-10 max-w-md p-8 text-center" role="alert">
          <p className="font-semibold">Dataset não encontrado</p>
          <p className="mt-1 text-sm text-muted">Ele pode ter sido excluído, ou pertencer a outro usuário.</p>
          <SmartLink href="/app/datasets" className={cn(buttonStyles({ variant: "primary" }), "mt-5")}>
            Voltar aos datasets
          </SmartLink>
        </Card>
      )}

      {phase === "error" && (
        <Card className="mx-auto mt-10 max-w-md p-8 text-center" role="alert">
          <p className="font-semibold">Não foi possível montar o dashboard</p>
          <p className="mt-1 text-sm text-muted">{errorMessage}</p>
          <button type="button" onClick={() => void init()} className={cn(buttonStyles({ variant: "primary" }), "mt-5")}>
            Tentar de novo
          </button>
        </Card>
      )}

      {phase === "ready" && (
        <>
          <FiltersBar columns={columns} filters={filters} onAdd={addFilter} onChange={changeFilter} onRemove={removeFilter} />

          {widgets.length === 0 ? (
            <Card className="p-10 text-center" role="status">
              <p className="font-semibold">Nenhum gráfico</p>
              <p className="mt-1 text-sm text-muted">As regras automáticas não acharam colunas adequadas, ou você removeu todos. Use “Adicionar gráfico”.</p>
            </Card>
          ) : (
            <div id="widgets" ref={gridRef}>
              <ReactGridLayout
                className="layout"
                layout={layout}
                cols={12}
                rowHeight={80}
                width={gridWidth}
                compactType={null}
                preventCollision={true}
                isDraggable={!!dataset?.can_edit}
                isResizable={!!dataset?.can_edit}
                draggableHandle=".drag-handle"
                draggableCancel=".no-drag"
                onLayoutChange={(newLayout: Layout[]) => { setLayout(newLayout); }}
                onDragStop={() => setDirty(true)}
                onResizeStop={() => setDirty(true)}
                margin={[16, 16]}
              >
                {widgets.map((w, index) => (
                  <div key={String(index)}>
                    <WidgetCard
                      datasetId={datasetId}
                      index={index}
                      config={w.config}
                      columns={columns}
                      filters={activeFilters}
                      canEdit={!!dataset?.can_edit}
                      onRemove={() => removeWidget(w.id)}
                      onOpenSettings={() => setSettingsWidgetIdx(index)}
                    />
                  </div>
                ))}
              </ReactGridLayout>
            </div>
          )}
        </>
      )}

      {settingsWidgetIdx !== null && widgets[settingsWidgetIdx] && (
        <WidgetSettingsDrawer
          index={settingsWidgetIdx}
          config={widgets[settingsWidgetIdx].config}
          columns={columns}
          onChange={(config) => updateWidget(widgets[settingsWidgetIdx].id, config)}
          onRemove={() => removeWidget(widgets[settingsWidgetIdx].id)}
          onClose={() => setSettingsWidgetIdx(null)}
        />
      )}

      <ConfirmDialog
        open={confirmReset}
        title="Restaurar painel padrão?"
        confirmLabel="Restaurar"
        onConfirm={reset}
        onCancel={() => setConfirmReset(false)}
      >
        Seus gráficos e filtros atuais, e a versão salva (se houver), serão descartados e o painel volta ao que foi gerado automaticamente.
      </ConfirmDialog>
    </main>
  );
}
