import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

import { buttonStyles } from "@/components/ui/button";
import { Drawer } from "@/components/ui/dialog";
import { api } from "@/lib/api";
import { cn, formatBytes, formatNumber } from "@/lib/utils";
import type { Dataset, DatasetRows } from "@/types";

const PAGE_SIZE = 50;

/** Pré-visualização do arquivo inteiro: paginada e ordenável (a ordenação vale para todas as linhas, no servidor). */
export function DataPreview({ dataset, onClose }: { dataset: Dataset | null; onClose: () => void }) {
  const [offset, setOffset] = useState(0);
  const [sortBy, setSortBy] = useState<string | null>(null);
  const [desc, setDesc] = useState(false);
  const [data, setData] = useState<DatasetRows | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const id = dataset?.id;

  useEffect(() => {
    setOffset(0);
    setSortBy(null);
    setDesc(false);
    setData(null);
  }, [id]);

  useEffect(() => {
    if (id === undefined) return;
    const controller = new AbortController();
    const query = new URLSearchParams({ offset: String(offset), limit: String(PAGE_SIZE), desc: String(desc) });
    if (sortBy) query.set("sort_by", sortBy);
    setLoading(true);
    setError(null);
    api<DatasetRows>(`/datasets/${id}/rows?${query}`, {}, controller.signal)
      .then(setData)
      .catch((e: unknown) => !controller.signal.aborted && setError(e instanceof Error ? e.message : "Não foi possível carregar as linhas."))
      .finally(() => !controller.signal.aborted && setLoading(false));
    return () => controller.abort();
  }, [id, offset, sortBy, desc]);

  function toggleSort(column: string) {
    setOffset(0);
    if (sortBy !== column) {
      setSortBy(column);
      setDesc(false);
    } else if (!desc) {
      setDesc(true);
    } else {
      setSortBy(null);
      setDesc(false);
    }
  }

  const total = data?.total_rows ?? 0;
  const last = Math.min(offset + PAGE_SIZE, total);

  return (
    <Drawer
      open={dataset !== null}
      onClose={onClose}
      title="Pré-visualização"
      subtitle={dataset ? `${dataset.original_name} · ${formatBytes(dataset.size_bytes)}` : undefined}
      className="w-[min(1100px,100vw)]"
      footer={
        <div className="flex w-full items-center justify-between gap-3 text-xs text-muted">
          <span id="preview-range">{data ? `${total === 0 ? 0 : offset + 1}–${last} de ${formatNumber(total)} linha(s)` : " "}</span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label="Página anterior"
              disabled={offset === 0 || loading}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              className={cn(buttonStyles({ variant: "ghost", size: "icon" }), "size-8")}
            >
              <ChevronLeft className="size-4" />
            </button>
            <button
              type="button"
              aria-label="Próxima página"
              disabled={offset + PAGE_SIZE >= total || loading}
              onClick={() => setOffset(offset + PAGE_SIZE)}
              className={cn(buttonStyles({ variant: "ghost", size: "icon" }), "size-8")}
            >
              <ChevronRight className="size-4" />
            </button>
          </div>
        </div>
      }
    >
      {error && (
        <p role="alert" className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm">
          {error}
        </p>
      )}
      {!data && !error && (
        <p className="flex items-center gap-2 text-sm text-muted">
          <Loader2 className="size-4 animate-spin" /> Carregando…
        </p>
      )}
      {data && (
        <div className={cn("scroll-thin overflow-x-auto rounded-lg border border-border transition-opacity", loading && "opacity-60")}>
          <table id="preview-table" className="w-full min-w-max text-sm">
            <thead className="bg-surface-2 text-left text-xs text-muted">
              <tr>
                <th className="px-3 py-2 font-medium text-subtle tabular-nums">#</th>
                {data.columns.map((name) => {
                  const active = sortBy === name;
                  return (
                    <th key={name} aria-sort={active ? (desc ? "descending" : "ascending") : "none"} className="px-3 py-2 font-medium whitespace-nowrap">
                      <button type="button" onClick={() => toggleSort(name)} title="Ordenar" className="inline-flex items-center gap-1 hover:text-foreground">
                        {name}
                        {active && (desc ? <ArrowDown className="size-3.5 text-accent" /> : <ArrowUp className="size-3.5 text-accent" />)}
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row, r) => (
                <tr key={r} className="border-t border-border">
                  <td className="px-3 py-1.5 text-xs text-subtle tabular-nums">{data.offset + r + 1}</td>
                  {row.map((cell, c) => (
                    <td key={c} className={cn("max-w-[260px] truncate px-3 py-1.5 whitespace-nowrap", cell === null && "text-subtle italic")}>
                      {cell ?? "vazio"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Drawer>
  );
}
