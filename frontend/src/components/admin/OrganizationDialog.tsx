import { useEffect, useState, type FormEvent } from "react";

import { buttonStyles } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Field, Select } from "@/components/ui/select";
import { useApi } from "@/hooks/useApi";
import { api } from "@/lib/api";
import type { Organization, UserRow } from "@/types";

export function OrganizationDialog({ user, onClose, onDone }: { user: UserRow | null; onClose: () => void; onDone: (user: UserRow) => void }) {
  const organizations = useApi<Organization[]>(user ? "/organizations" : null);
  const [organizationId, setOrganizationId] = useState("");
  const [isOrgAdmin, setIsOrgAdmin] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setOrganizationId("");
    setIsOrgAdmin(user?.is_org_admin ?? false);
    setError(null);
  }, [user]);

  // Começa na organização atual da pessoa.
  const current = organizations.data?.find((o) => o.name === user?.organization)?.id;
  const selected = organizationId || String(current ?? "");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!user) return;
    setError(null);
    try {
      const updated = await api<UserRow>(`/users/${user.id}/organization`, {
        method: "PATCH",
        body: JSON.stringify({ organization_id: Number(selected), is_org_admin: isOrgAdmin }),
      });
      onDone(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível mudar a organização.");
    }
  }

  return (
    <Modal open={user !== null} onClose={onClose} title="Organização">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <p>
          Organização e papel de <strong className="text-foreground">{user?.username}</strong>. Quem tem datasets não pode mudar de empresa.
        </p>
        <Field label="Organização" htmlFor="move-organization">
          <Select id="move-organization" value={selected} onChange={(e) => setOrganizationId(e.target.value)} required>
            {organizations.data?.map((o) => (
              <option key={o.id} value={o.id}>{o.name}</option>
            ))}
          </Select>
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <input id="move-is-org-admin" type="checkbox" checked={isOrgAdmin} onChange={(e) => setIsOrgAdmin(e.target.checked)} className="size-4 accent-accent" />
          Admin da empresa
        </label>
        {error && (
          <div id="move-error" role="alert" className="rounded-lg border border-danger/40 bg-danger/10 p-3 text-foreground">
            {error}
          </div>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={buttonStyles({ variant: "secondary" })}>
            Cancelar
          </button>
          <button type="submit" id="move-submit" disabled={!selected} className={buttonStyles({ variant: "primary" })}>
            Salvar
          </button>
        </div>
      </form>
    </Modal>
  );
}
