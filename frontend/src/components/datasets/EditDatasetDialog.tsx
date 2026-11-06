import { useEffect, useState, type FormEvent } from "react";

import { buttonStyles } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/select";
import { api } from "@/lib/api";
import type { Dataset } from "@/types";

const MAX_NAME = 255;
const MAX_DESCRIPTION = 500;

/** Renomear e descrever um dataset. O nome muda só o que se vê (e o nome do arquivo baixado). */
export function EditDatasetDialog({ dataset, onClose, onSaved }: { dataset: Dataset | null; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!dataset) return;
    setName(dataset.original_name);
    setDescription(dataset.description);
    setError(null);
  }, [dataset]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!dataset) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/datasets/${dataset.id}`, { method: "PATCH", body: JSON.stringify({ name, description }) });
      onSaved();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={dataset !== null}
      onClose={onClose}
      title="Editar dataset"
      footer={
        <>
          <button type="button" onClick={onClose} className={buttonStyles({ variant: "secondary" })}>
            Cancelar
          </button>
          <button type="submit" form="edit-dataset-form" id="edit-dataset-save" disabled={busy || !name.trim()} className={buttonStyles({ variant: "primary" })}>
            Salvar
          </button>
        </>
      }
    >
      <form id="edit-dataset-form" onSubmit={submit} className="flex flex-col gap-3">
        <Field label="Nome" htmlFor="edit-dataset-name">
          <Input id="edit-dataset-name" value={name} maxLength={MAX_NAME} onChange={(e) => setName(e.target.value)} required autoFocus />
        </Field>
        <Field label="Descrição (opcional)" htmlFor="edit-dataset-description">
          <textarea
            id="edit-dataset-description"
            value={description}
            maxLength={MAX_DESCRIPTION}
            onChange={(e) => setDescription(e.target.value)}
            rows={3}
            placeholder="Ex.: vendas do 3º trimestre, versão corrigida"
            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm placeholder:text-subtle focus-visible:outline-2 focus-visible:outline-accent"
          />
          <p className="mt-1 text-right text-xs text-subtle tabular-nums">
            {description.length}/{MAX_DESCRIPTION}
          </p>
        </Field>
        {error && (
          <p id="edit-dataset-error" role="alert" className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-foreground">
            {error}
          </p>
        )}
      </form>
    </Modal>
  );
}
