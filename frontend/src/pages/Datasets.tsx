import { ChartColumn, Database, Files } from "lucide-react";
import { useCallback, useState } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataPreview } from "@/components/datasets/DataPreview";
import { DriveImportButton } from "@/components/datasets/DriveImportButton";
import { EditDatasetDialog } from "@/components/datasets/EditDatasetDialog";
import { DatasetTable } from "@/components/datasets/DatasetTable";
import { ProfileDrawer } from "@/components/datasets/ProfileDrawer";
import { UploadZone } from "@/components/datasets/UploadZone";
import { Stat } from "@/components/Stat";
import { RadialProgress } from "@/components/ui/radial-progress";
import { Field, Select } from "@/components/ui/select";
import { useToast } from "@/components/ui/toast";
import { useApi } from "@/hooks/useApi";
import { api } from "@/lib/api";
import { formatBytes, formatNumber } from "@/lib/utils";
import type { Dataset, Me, Organization, Summary } from "@/types";

export default function Datasets({ me }: { me: Me }) {
  const toast = useToast();
  // Suporte: o admin da plataforma escolhe a empresa e vê em somente leitura.
  const [organizationId, setOrganizationId] = useState("");
  const organizations = useApi<Organization[]>(me.is_admin ? "/organizations" : null);
  const list = useApi<Dataset[]>(organizationId ? `/datasets?organization_id=${organizationId}` : "/datasets");
  const summary = useApi<Summary>("/dashboard/summary");

  const [profiling, setProfiling] = useState<Dataset | null>(null);
  const [deleting, setDeleting] = useState<Dataset | null>(null);
  const [editing, setEditing] = useState<Dataset | null>(null);
  const [previewing, setPreviewing] = useState<Dataset | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(() => {
    list.reload();
    summary.reload();
  }, [list, summary]);

  async function toggleFavorite(dataset: Dataset) {
    try {
      await api(`/datasets/${dataset.id}`, { method: "PATCH", body: JSON.stringify({ is_favorite: !dataset.is_favorite }) });
      list.reload();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Não foi possível favoritar.", "error");
    }
  }

  async function confirmDelete() {
    if (!deleting) return;
    setBusy(true);
    try {
      await api(`/datasets/${deleting.id}`, { method: "DELETE" });
      toast(`"${deleting.original_name}" excluído.`);
      setDeleting(null);
      refresh();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Erro ao excluir", "error");
    } finally {
      setBusy(false);
    }
  }

  const mine = summary.data?.mine;
  const loading = summary.loading && !summary.data;
  const profiledPct = mine && mine.datasets > 0 ? (mine.profiled / mine.datasets) * 100 : 0;

  return (
    <main className="flex flex-col gap-4 p-4 md:p-6 lg:px-7">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Datasets</h1>
          <p className="mt-0.5 text-sm text-muted">Envie arquivos CSV ou Excel (até 10 MB) para perfilar e montar dashboards.</p>
        </div>
        {!organizationId && <DriveImportButton onImported={refresh} />}
      </header>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Stat id="summary-total" label="Total enviados" icon={Files} loading={loading} value={mine?.datasets ?? null} format={(n) => formatNumber(Math.round(n))} />
        <Stat
          id="summary-profiled"
          label="Perfilados"
          icon={ChartColumn}
          loading={loading}
          value={mine?.profiled ?? null}
          format={(n) => formatNumber(Math.round(n))}
          detail={mine ? `de ${formatNumber(mine.datasets)}` : ""}
          accessory={<RadialProgress value={profiledPct} />}
        />
        <Stat id="summary-storage" label="Espaço usado" icon={Database} loading={loading} value={mine?.storage_bytes ?? null} format={(n) => formatBytes(n)} />
      </div>

      {!organizationId && <UploadZone onUploaded={refresh} />}

      {me.is_admin && (
        <Field label="Empresa (suporte, somente leitura)" htmlFor="org-filter" className="w-72">
          <Select id="org-filter" value={organizationId} onChange={(e) => setOrganizationId(e.target.value)}>
            <option value="">{me.organization} (a sua)</option>
            {organizations.data?.filter((o) => o.name !== me.organization).map((o) => (
              <option key={o.id} value={o.id}>{o.name}</option>
            ))}
          </Select>
        </Field>
      )}

      {list.error && !list.data ? (
        <div role="alert" className="rounded-card border border-danger/40 bg-danger/10 p-6 text-center text-sm">
          <p className="font-semibold">Não foi possível carregar os datasets</p>
          <p className="mt-1 text-muted">{list.error}</p>
        </div>
      ) : (
        <DatasetTable
          organizationId={organizationId}
          username={me.username}
          datasets={list.data}
          loading={list.loading}
          onProfile={setProfiling}
          onDelete={setDeleting}
          onEdit={setEditing}
          onPreview={setPreviewing}
          onToggleFavorite={toggleFavorite}
        />
      )}

      <EditDatasetDialog dataset={editing} onClose={() => setEditing(null)} onSaved={list.reload} />
      <DataPreview dataset={previewing} onClose={() => setPreviewing(null)} />
      <ProfileDrawer dataset={profiling} onClose={() => setProfiling(null)} onProfiled={refresh} />

      <ConfirmDialog
        open={deleting !== null}
        title="Excluir dataset?"
        confirmLabel="Excluir"
        danger
        busy={busy}
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      >
        “{deleting?.original_name}” e seu perfilamento serão apagados, junto com o arquivo armazenado. Não dá para desfazer.
      </ConfirmDialog>
    </main>
  );
}
