import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";

import { AdminPage, ErrorPanel } from "@/components/admin/AdminPage";
import { buttonStyles } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/select";
import { useToast } from "@/components/ui/toast";
import { useApi } from "@/hooks/useApi";
import { api } from "@/lib/api";
import type { Organization } from "@/types";

const limit = (o: Organization) =>
  o.max_admins === null || o.max_members === null ? "Sem limite" : `${o.max_admins} admin + ${o.max_members} usuários`;

export default function Organizations() {
  const toast = useToast();
  const list = useApi<Organization[]>("/organizations");
  const [name, setName] = useState("");

  async function create(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/organizations", { method: "POST", body: JSON.stringify({ name }) });
      toast(`Organização "${name.trim()}" criada.`);
      setName("");
      list.reload();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Não foi possível criar.", "error");
    }
  }

  return (
    <AdminPage title="Organizações" subtitle="Empresas clientes. Os dados de uma não aparecem para outra.">
      <Card className="p-4">
        <form onSubmit={create} className="flex flex-wrap items-end gap-3">
          <Field label="Nome da empresa" htmlFor="org-name" className="w-72">
            <Input id="org-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required />
          </Field>
          <button type="submit" id="create-org" className={buttonStyles({ variant: "primary" })}>
            <Plus className="size-4" /> Criar organização
          </button>
        </form>

        {list.error && !list.data ? (
          <div className="mt-4">
            <ErrorPanel title="Não foi possível carregar as organizações" message={list.error} />
          </div>
        ) : (
          <div className="scroll-thin mt-3 overflow-x-auto">
            <table id="orgs-table" className="w-full text-sm">
              <thead>
                <tr className="text-left text-[11px] font-semibold tracking-[0.08em] text-subtle uppercase">
                  <th className="py-2 pr-3 font-semibold">Nome</th>
                  <th className="px-3 py-2 font-semibold">Contas ativas</th>
                  <th className="px-3 py-2 font-semibold">Limite</th>
                </tr>
              </thead>
              <tbody>
                {list.data?.map((o) => (
                  <tr key={o.id} className="border-t border-border">
                    <td className="py-2.5 pr-3 font-medium">{o.name}</td>
                    <td className="px-3 py-2.5 tabular-nums">{o.active_users}</td>
                    <td className="px-3 py-2.5 text-muted">{limit(o)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </AdminPage>
  );
}
