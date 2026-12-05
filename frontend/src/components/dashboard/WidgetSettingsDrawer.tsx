/**
 * Painel lateral de configuração de um widget.
 * Abre pela direita ao clicar em "Configurar gráfico" no menu "..." do WidgetCard.
 */
import { X } from "lucide-react";

import { CHART_ICONS } from "@/components/dashboard/WidgetCard";
import { Field, Select } from "@/components/ui/select";
import {
  AGG_LABELS,
  allowedAggs,
  CHART_LABELS,
  GRAIN_LABELS,
  typeOf,
  type Columns,
  type WidgetConfig,
} from "@/lib/dashboard";
import { cn } from "@/lib/utils";
import type { Agg, ChartType, TimeGrain } from "@/types";

interface Props {
  /** Índice do widget (usado para IDs de formulário). */
  index: number;
  config: WidgetConfig;
  columns: Columns;
  onChange: (config: WidgetConfig) => void;
  onRemove: () => void;
  onClose: () => void;
}

export function WidgetSettingsDrawer({ index, config, columns, onChange, onRemove, onClose }: Props) {
  const isKpi = config.chart === "kpi";
  const isDatetime = typeOf(columns, config.dimension) === "datetime";
  const aggs = allowedAggs(columns, config.metricColumn);
  const id = `drawer-w${index}`;

  const set = (patch: Partial<WidgetConfig>) => onChange({ ...config, ...patch });
  const setMetricColumn = (metricColumn: string) => {
    const allowed = allowedAggs(columns, metricColumn);
    set({ metricColumn, agg: allowed.includes(config.agg) ? config.agg : allowed[0] });
  };

  return (
    <>
      {/* Backdrop semitransparente — visual; fechar com o X ou Escape */}
      <div
        aria-hidden="true"
        className="fixed inset-0 z-30 bg-black/30 pointer-events-none"
      />

      {/* Drawer */}
      <aside
        role="dialog"
        aria-label="Configurar gráfico"
        className="fixed right-0 top-0 z-40 flex h-full w-80 flex-col bg-surface shadow-2xl"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold">Configurar gráfico</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar painel"
            className="grid size-8 place-items-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-foreground"
          >
            <X className="size-4" />
          </button>
        </div>

        {/* Corpo com scroll */}
        <div className="flex-1 overflow-y-auto space-y-5 px-4 py-4">

          {/* Tipo de gráfico */}
          <div>
            <p className="mb-2 text-xs font-medium text-muted">Tipo de gráfico</p>
            <div role="radiogroup" aria-label="Tipo de gráfico" className="grid grid-cols-2 gap-2">
              {(Object.keys(CHART_LABELS) as ChartType[]).map((chart) => {
                const Icon = CHART_ICONS[chart];
                const selected = config.chart === chart;
                return (
                  <button
                    key={chart}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    onClick={() => set({ chart })}
                    className={cn(
                      "flex items-center gap-2 rounded-lg border px-3 py-2.5 text-sm font-medium transition-colors",
                      selected
                        ? "border-accent bg-accent-soft text-foreground"
                        : "border-border text-muted hover:bg-surface-2 hover:text-foreground",
                    )}
                  >
                    <Icon className={cn("size-4", selected && "text-accent")} />
                    {CHART_LABELS[chart]}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Dimensão e granularidade (não para KPI) */}
          {!isKpi && (
            <Field label="Eixo X (agrupar por)" htmlFor={`${id}-dim`}>
              <Select id={`${id}-dim`} value={config.dimension} onChange={(e) => set({ dimension: e.target.value })}>
                {columns.map((c) => (
                  <option key={c.column_name} value={c.column_name}>
                    {c.column_name}
                  </option>
                ))}
              </Select>
            </Field>
          )}

          {!isKpi && isDatetime && (
            <Field label="Agrupar datas por" htmlFor={`${id}-grain`}>
              <Select id={`${id}-grain`} value={config.grain} onChange={(e) => set({ grain: e.target.value as TimeGrain })}>
                {(Object.keys(GRAIN_LABELS) as TimeGrain[]).map((g) => (
                  <option key={g} value={g}>
                    {GRAIN_LABELS[g]}
                  </option>
                ))}
              </Select>
            </Field>
          )}

          {/* Métrica */}
          <Field label="Métrica (coluna)" htmlFor={`${id}-metric`}>
            <Select id={`${id}-metric`} value={config.metricColumn} onChange={(e) => setMetricColumn(e.target.value)}>
              {columns.map((c) => (
                <option key={c.column_name} value={c.column_name}>
                  {c.column_name}
                </option>
              ))}
            </Select>
          </Field>

          {/* Agregação */}
          <Field label="Agregação" htmlFor={`${id}-agg`}>
            <Select id={`${id}-agg`} value={config.agg} onChange={(e) => set({ agg: e.target.value as Agg })}>
              {aggs.map((a) => (
                <option key={a} value={a}>
                  {AGG_LABELS[a]}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        {/* Rodapé com ação destrutiva */}
        <div className="border-t border-border px-4 py-3">
          <button
            type="button"
            onClick={() => { onClose(); onRemove(); }}
            className="w-full rounded-lg border border-danger/40 px-3 py-2 text-sm text-danger transition-colors hover:bg-danger/10"
          >
            Remover gráfico
          </button>
        </div>
      </aside>
    </>
  );
}
