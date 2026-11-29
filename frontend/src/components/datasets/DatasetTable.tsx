import { ChartColumn, ChevronLeft, ChevronRight, Download, Eye, FileSpreadsheet, FileText, LayoutDashboard, Pencil, Search, Star, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import { SmartLink } from "@/components/SmartLink";
import { Badge } from "@/components/ui/badge";
import { buttonStyles } from "@/components/ui/button";
import { Card, CardHeader, CardSubtitle, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { cn, formatBytes, fullDate, relativeTime } from "@/lib/utils";
import type { Dataset } from "@/types";

const PAGE_SIZE = 8;

type SortKey = "recent" | "name" | "size";
const SORTS: Record<SortKey, (a: Dataset, b: Dataset) => number> = {
  recent: (a, b) => b.id - a.id,
  name: (a, b) => a.original_name.localeCompare(b.original_name, "pt-BR", { sensitivity: "base" }),
  size: (a, b) => b.size_bytes - a.size_bytes,
};

export function DatasetTable({
  datasets,
  organizationId,
  username,
  loading,
  onProfile,
  onDelete,
  onEdit,
  onPreview,
  onToggleFavorite,
}: {
  datasets: Dataset[] | null;
  organizationId: string;
  username: string;
  loading: boolean;
  onProfile: (d: Dataset) => void;
  onDelete: (d: Dataset) => void;
  onEdit: (d: Dataset) => void;
  onPreview: (d: Dataset) => void;
  onToggleFavorite: (d: Dataset) => void;
}) {
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortKey>("recent");
  const [format, setFormat] = useState("");
  const [status, setStatus] = useState("");
  const [onlyFavorites, setOnlyFavorites] = useState(false);
  const [page, setPage] = useState(1);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return (datasets ?? [])
      .filter(
        (d) =>
          (d.original_name.toLowerCase().includes(term) || d.description.toLowerCase().includes(term)) &&
          (!format || d.format === format) &&
          (!status || d.profiled === (status === "profiled")) &&
          (!onlyFavorites || d.is_favorite),
      )
      .sort(SORTS[sort]);
  }, [datasets, search, sort, format, status, onlyFavorites]);

  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const visible = filtered.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);
  const total = datasets?.length ?? 0;

  return (
    <Card className="flex min-h-0 flex-col p-4">
      <CardHeader className="items-center">
        <div>
          <CardTitle>Datasets da empresa</CardTitle>
          <CardSubtitle>{loading && !datasets ? " " : `${total} ${total === 1 ? "arquivo" : "arquivos"}`}</CardSubtitle>
        </div>
        <label className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Buscar por nome ou descrição"
            aria-label="Buscar por nome"
            className="h-9 w-full rounded-lg border border-border bg-background pr-3 pl-9 text-sm placeholder:text-subtle focus-visible:outline-2 focus-visible:outline-accent"
          />
        </label>
      </CardHeader>

      <div className="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="Filtros e ordenação">
        <div className="w-40">
          <Select aria-label="Ordenar por" value={sort} onChange={(e) => setSort(e.target.value as SortKey)}>
            <option value="recent">Mais recentes</option>
            <option value="name">Nome (A–Z)</option>
            <option value="size">Maior tamanho</option>
          </Select>
        </div>
        <div className="w-32">
          <Select aria-label="Filtrar por formato" value={format} onChange={(e) => { setFormat(e.target.value); setPage(1); }}>
            <option value="">Todos os tipos</option>
            <option value=".csv">CSV</option>
            <option value=".xlsx">Excel</option>
          </Select>
        </div>
        <div className="w-36">
          <Select aria-label="Filtrar por perfil" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">Qualquer perfil</option>
            <option value="profiled">Perfilados</option>
            <option value="pending">Pendentes</option>
          </Select>
        </div>
        <button
          type="button"
          id="filter-favorites"
          aria-pressed={onlyFavorites}
          onClick={() => { setOnlyFavorites((v) => !v); setPage(1); }}
          className={cn(buttonStyles({ variant: "secondary", size: "sm" }), "h-9", onlyFavorites && "border-accent text-accent")}
        >
          <Star className={cn("size-3.5", onlyFavorites && "fill-current")} /> Favoritos
        </button>
      </div>

      <div className="scroll-thin -mx-1 mt-3 overflow-x-auto px-1">
        <table id="datasets-table" className="w-full min-w-[640px] text-sm">
          <thead>
            <tr className="text-left text-[11px] font-semibold tracking-[0.08em] text-subtle uppercase">
              <th className="py-2 pr-3 font-semibold">Nome</th>
              <th className="px-3 py-2 font-semibold">Tamanho</th>
              <th className="px-3 py-2 font-semibold">Enviado</th>
              <th className="px-3 py-2 font-semibold">Perfil</th>
              <th className="py-2 pl-3" />
            </tr>
          </thead>
          <tbody>
            {loading && !datasets &&
              Array.from({ length: 4 }, (_, i) => (
                <tr key={i} className="border-t border-border">
                  <td colSpan={5} className="py-3">
                    <Skeleton className="h-8 w-full" />
                  </td>
                </tr>
              ))}
            {visible.map((d) => {
              const Icon = d.format === ".xlsx" ? FileSpreadsheet : FileText;
              return (
                <tr key={d.id} data-dataset-id={d.id} className="group border-t border-border transition-colors hover:bg-surface-2/60">
                  <td className="max-w-[320px] py-2.5 pr-3">
                    <div className="flex items-center gap-3">
                      <button
                        type="button"
                        disabled={!d.can_edit}
                        aria-pressed={d.is_favorite}
                        aria-label={d.is_favorite ? `Remover ${d.original_name} dos favoritos` : `Favoritar ${d.original_name}`}
                        title={d.is_favorite ? "Remover dos favoritos" : "Favoritar"}
                        onClick={() => onToggleFavorite(d)}
                        className={cn("grid size-7 shrink-0 place-items-center rounded-md transition-colors hover:bg-surface-2", d.is_favorite ? "text-warning" : "text-subtle hover:text-foreground")}
                      >
                        <Star className={cn("size-4", d.is_favorite && "fill-current")} />
                      </button>
                      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-accent-soft text-accent">
                        <Icon className="size-4" />
                      </span>
                      <div className="min-w-0">
                        <p className="truncate font-medium" title={d.original_name}>
                          {d.original_name}
                        </p>
                        <p className="truncate text-xs text-subtle" title={d.description || undefined}>
                          {d.format.replace(".", "").toUpperCase()}
                          {d.owner !== username && ` · de ${d.owner}`}
                          {d.description && ` · ${d.description}`}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td className="px-3 py-2.5 whitespace-nowrap text-muted tabular-nums">{formatBytes(d.size_bytes)}</td>
                  <td className="px-3 py-2.5 whitespace-nowrap text-muted">
                    {d.created_at ? <time title={fullDate(d.created_at)}>{relativeTime(d.created_at)}</time> : "—"}
                  </td>
                  <td className="px-3 py-2.5">
                    {d.profiled ? <Badge tone="success">Perfilado</Badge> : <Badge>Pendente</Badge>}
                  </td>
                  <td className="py-2.5 pl-3">
                    <div className="flex items-center justify-end gap-1.5">
                      <button type="button" onClick={() => onProfile(d)} className={buttonStyles({ variant: "secondary", size: "sm" })}>
                        <ChartColumn className="size-3.5" /> Perfil
                      </button>
                      <SmartLink href={`/app/datasets/${d.id}/dashboard${organizationId && `?org=${organizationId}`}`} className={buttonStyles({ variant: "secondary", size: "sm" })}>
                        <LayoutDashboard className="size-3.5" /> Dashboard
                      </SmartLink>
                      <button
                        type="button"
                        onClick={() => onPreview(d)}
                        aria-label={`Visualizar ${d.original_name}`}
                        title="Visualizar linhas"
                        className="grid size-8 place-items-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-foreground"
                      >
                        <Eye className="size-4" />
                      </button>
                      <a
                        href={`/datasets/${d.id}/download`}
                        download
                        aria-label={`Baixar ${d.original_name}`}
                        title="Baixar o arquivo original"
                        className="grid size-8 place-items-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-foreground"
                      >
                        <Download className="size-4" />
                      </a>
                      {d.can_edit && <>
                      <button
                        type="button"
                        onClick={() => onEdit(d)}
                        aria-label={`Editar ${d.original_name}`}
                        title="Renomear ou descrever"
                        className="grid size-8 place-items-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-foreground"
                      >
                        <Pencil className="size-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDelete(d)}
                        aria-label={`Excluir ${d.original_name}`}
                        title="Excluir"
                        className="grid size-8 place-items-center rounded-lg text-muted transition-colors hover:bg-danger/10 hover:text-danger"
                      >
                        <Trash2 className="size-4" />
                      </button>
                      </>}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>

        {datasets && filtered.length === 0 && (
          <div className="py-10 text-center" role="status">
            <p className="text-sm font-semibold">{total === 0 ? "Nenhum dataset enviado" : "Nenhum resultado"}</p>
            <p className="mt-1 text-sm text-muted">
              {total === 0 ? "Envie um arquivo CSV ou Excel acima para começar." : "Tente outro termo de busca ou limpe os filtros."}
            </p>
          </div>
        )}
      </div>

      {filtered.length > PAGE_SIZE && (
        <div className="mt-3 flex items-center justify-between border-t border-border pt-3 text-xs text-muted">
          <span>
            Mostrando {(current - 1) * PAGE_SIZE + 1}–{Math.min(current * PAGE_SIZE, filtered.length)} de {filtered.length}
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label="Página anterior"
              disabled={current <= 1}
              onClick={() => setPage(current - 1)}
              className={cn(buttonStyles({ variant: "ghost", size: "icon" }), "size-8")}
            >
              <ChevronLeft className="size-4" />
            </button>
            <span className="px-1 tabular-nums">
              {current} / {pages}
            </span>
            <button
              type="button"
              aria-label="Próxima página"
              disabled={current >= pages}
              onClick={() => setPage(current + 1)}
              className={cn(buttonStyles({ variant: "ghost", size: "icon" }), "size-8")}
            >
              <ChevronRight className="size-4" />
            </button>
          </div>
        </div>
      )}
    </Card>
  );
}
