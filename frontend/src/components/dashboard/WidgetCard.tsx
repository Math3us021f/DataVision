import { ChartColumn, ChartLine, ChartPie, Hash, Loader2, MoreHorizontal, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { formatValue, QueryChart } from "@/components/charts/QueryChart";
import { Card } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import { autoTitle, specFromConfig, type Columns, type WidgetConfig } from "@/lib/dashboard";
import { cn, formatNumber } from "@/lib/utils";
import type { FilterSpec, QueryResult } from "@/types";

export const CHART_ICONS: Record<string, LucideIcon> = { bar: ChartColumn, line: ChartLine, pie: ChartPie, kpi: Hash };
const DEBOUNCE_MS = 350;

interface Props {
  datasetId: number;
  config: WidgetConfig;
  columns: Columns;
  filters: FilterSpec[];
  index: number;
  canEdit: boolean;
  onRemove: () => void;
  onOpenSettings: () => void;
}

export function WidgetCard({ datasetId, config, columns, filters, index, canEdit, onRemove, onOpenSettings }: Props) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [state, setState] = useState<{ loading: boolean; result: QueryResult | null; error: string | null }>({
    loading: true,
    result: null,
    error: null,
  });
  const menuRef = useRef<HTMLDivElement>(null);
  const first = useRef(true);

  const spec = specFromConfig(config, columns, filters);
  const key = JSON.stringify(spec);

  // Consulta com debounce; uma resposta antiga (de uma configuração anterior) é cancelada, nunca desenhada.
  useEffect(() => {
    const controller = new AbortController();
    const delay = first.current ? 0 : DEBOUNCE_MS;
    first.current = false;
    setState((s) => ({ ...s, loading: true }));

    const timer = window.setTimeout(() => {
      api<QueryResult>(`/datasets/${datasetId}/query`, { method: "POST", body: key }, controller.signal)
        .then((result) => setState({ loading: false, result, error: null }))
        .catch((err: unknown) => {
          if (controller.signal.aborted) return;
          setState({ loading: false, result: null, error: err instanceof ApiError ? err.message : "Não foi possível consultar os dados." });
        });
    }, delay);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [datasetId, key]);

  // Fecha o menu ao clicar fora.
  useEffect(() => {
    if (!menuOpen) return;
    function handleClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [menuOpen]);

  const { loading, result, error } = state;
  const isKpi = config.chart === "kpi";
  const title = autoTitle(config, columns);

  const id = `w${index}`;
  const meta = result ? [`${formatNumber(result.total_rows_matched)} linha(s) consideradas`, result.truncated ? `só as ${spec.limit} primeiras categorias` : null].filter(Boolean).join(" · ") : "";

  return (
    <Card className={cn("animate-fade-up flex h-full flex-col gap-3 p-4 transition-opacity", loading && "opacity-70")} data-widget>
      <header className="drag-handle flex cursor-grab items-start justify-between gap-2 active:cursor-grabbing">
        <h3 className="min-w-0 text-sm font-semibold [overflow-wrap:anywhere]" data-widget-title>
          {title}
        </h3>
        <div className="no-drag flex shrink-0 items-center gap-0.5">
          {loading && <Loader2 className="mr-1 size-4 animate-spin text-subtle" aria-label="Carregando" />}

          {canEdit && (
            <div className="relative" ref={menuRef}>
              <button
                type="button"
                id={`${id}-menu`}
                aria-haspopup="menu"
                aria-expanded={menuOpen}
                aria-label={`Opções: ${title}`}
                title="Opções"
                onClick={() => setMenuOpen((o) => !o)}
                className="grid size-8 place-items-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-foreground"
              >
                <MoreHorizontal className="size-4" />
              </button>

              {menuOpen && (
                <div
                  role="menu"
                  aria-labelledby={`${id}-menu`}
                  className="absolute right-0 top-full z-20 mt-1 w-44 rounded-lg border border-border bg-surface shadow-lg"
                >
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => { setMenuOpen(false); onOpenSettings(); }}
                    className="flex w-full items-center gap-2 rounded-t-lg px-3 py-2 text-sm hover:bg-surface-2"
                  >
                    Configurar gráfico
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => { setMenuOpen(false); onRemove(); }}
                    className="flex w-full items-center gap-2 rounded-b-lg px-3 py-2 text-sm text-danger hover:bg-danger/10"
                  >
                    Remover
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </header>

      <div className={cn("relative min-h-0 flex-1", isKpi ? "py-2" : "")}>
        {error && (
          <p role="alert" className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
            {error}
          </p>
        )}
        {!error && result && isKpi && (
          <div>
            <p data-kpi-value className="text-4xl leading-tight font-semibold tracking-tight tabular-nums [overflow-wrap:anywhere]">
              {formatValue(result.series[0]?.data[0])}
            </p>
            <p className="mt-1 text-sm text-muted">{result.series[0]?.name}</p>
          </div>
        )}
        {!error && result && !isKpi && result.categories.length === 0 && (
          <p className="grid h-full place-items-center text-sm text-muted">Sem dados para este recorte.</p>
        )}
        {!error && result && !isKpi && result.categories.length > 0 && (
          <QueryChart spec={spec} result={result} className="h-full w-full" />
        )}
        {!error && !result && <div className="h-full animate-pulse rounded-lg bg-surface-2" />}
      </div>

      {meta && <p className="text-xs text-subtle">{meta}</p>}
    </Card>
  );
}
