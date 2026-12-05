/**
 * Botão "Importar do Google Drive".
 *
 * Fluxo:
 * 1. Se o usuário ainda não conectou o Drive, abre a URL de autorização OAuth
 *    em uma nova aba. Quando o OAuth termina, o backend redireciona para
 *    /app/meus-datasets?drive_connected=1 e este componente detecta o parâmetro
 *    na URL e tenta abrir o Picker automaticamente.
 * 2. Se já conectou, busca o access_token via GET /drive/token-for-picker
 *    e abre o Google Picker para o usuário escolher uma planilha.
 * 3. Após a escolha, chama POST /drive/import e notifica o pai via onImported().
 */

import { CloudDownload, Loader2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import { useToast } from "@/components/ui/toast";
import type { DriveConnection } from "@/types";

// Tipos mínimos do SDK do Google Picker (não há pacote @types oficial).
declare global {
  interface Window {
    gapi: {
      load: (lib: string, cb: () => void) => void;
      client?: unknown;
    };
    google: {
      picker: {
        PickerBuilder: new () => PickerBuilder;
        ViewId: { SPREADSHEETS: string };
        Action: { PICKED: string; CANCEL: string };
        Feature: { NAV_HIDDEN: string; MULTISELECT_ENABLED: string };
      };
    };
  }
}

interface PickerBuilder {
  addView(view: unknown): PickerBuilder;
  setOAuthToken(token: string): PickerBuilder;
  setDeveloperKey(key: string): PickerBuilder;
  enableFeature(f: string): PickerBuilder;
  setCallback(cb: (data: PickerResult) => void): PickerBuilder;
  setTitle(t: string): PickerBuilder;
  build(): { setVisible: (v: boolean) => void };
}

interface PickerResult {
  action: string;
  docs?: { id: string; name: string; mimeType: string }[];
}

interface TokenForPickerResponse {
  access_token: string;
  client_id: string;
}

type Phase =
  | "idle"
  | "checking"    // GET /drive/connection
  | "redirecting" // indo para OAuth
  | "loading-picker"
  | "importing";

/** Carrega o script do Google API uma única vez por sessão de página. */
let gapiLoaded = false;
let pickerLoaded = false;

function loadGapi(): Promise<void> {
  return new Promise((resolve) => {
    if (gapiLoaded) { resolve(); return; }
    const s = document.createElement("script");
    s.src = "https://apis.google.com/js/api.js";
    s.onload = () => { gapiLoaded = true; resolve(); };
    document.head.appendChild(s);
  });
}

function loadPicker(): Promise<void> {
  return new Promise((resolve) => {
    if (pickerLoaded) { resolve(); return; }
    window.gapi.load("picker", () => { pickerLoaded = true; resolve(); });
  });
}

interface Props {
  onImported: () => void;
}

export function DriveImportButton({ onImported }: Props) {
  const toast = useToast();
  const [phase, setPhase] = useState<Phase>("idle");
  // Guarda o token enquanto o Picker está aberto.
  const tokenRef = useRef<string>("");

  /** Abre o Picker assumindo que o gapi já está carregado e o token está no ref. */
  const openPicker = useCallback((accessToken: string, _clientId: string) => {
    tokenRef.current = accessToken;
    const { PickerBuilder, ViewId, Feature } = window.google.picker;

    const picker = new PickerBuilder()
      .addView(ViewId.SPREADSHEETS)
      .setOAuthToken(accessToken)
      .enableFeature(Feature.NAV_HIDDEN)
      .setTitle("Escolha uma planilha")
      .setCallback(async (data: PickerResult) => {
        if (data.action === window.google.picker.Action.CANCEL) {
          setPhase("idle");
          return;
        }
        if (data.action === window.google.picker.Action.PICKED && data.docs?.length) {
          const doc = data.docs[0];
          setPhase("importing");
          try {
            await api("/drive/import", {
              method: "POST",
              body: JSON.stringify({
                file_id: doc.id,
                name: doc.name,
                mime_type: doc.mimeType,
              }),
            });
            toast(`"${doc.name}" importado com sucesso.`);
            onImported();
          } catch (e) {
            toast(e instanceof Error ? e.message : "Erro ao importar.", "error");
          } finally {
            setPhase("idle");
          }
        }
      })
      .build();

    picker.setVisible(true);
    setPhase("idle"); // O picker está aberto; o estado volta ao idle para o botão não ficar travado.
  }, [onImported, toast]);

  /** Ponto de entrada: verifica conexão e decide o próximo passo. */
  const handleClick = useCallback(async () => {
    if (phase !== "idle") return;
    setPhase("checking");
    try {
      const conn = await api<DriveConnection>("/drive/connection");
      if (!conn.connected) {
        // Usuário ainda não conectou: vai para o OAuth.
        setPhase("redirecting");
        const { url } = await api<{ url: string }>("/drive/auth-url");
        window.open(url, "_blank", "noopener,noreferrer");
        setPhase("idle");
        toast("Autorize o acesso na aba que acabou de abrir. Depois clique no botão novamente.");
        return;
      }
      // Já conectado: carrega o SDK e abre o Picker.
      setPhase("loading-picker");
      await loadGapi();
      await loadPicker();
      const { access_token, client_id } = await api<TokenForPickerResponse>("/drive/token-for-picker");
      openPicker(access_token, client_id);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Não foi possível abrir o Google Drive.", "error");
      setPhase("idle");
    }
  }, [phase, openPicker, toast]);

  // Detecta o retorno do OAuth (?drive_connected=1) e abre o Picker automaticamente.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const driveError = params.get("drive_error");
    const driveConnected = params.get("drive_connected");

    if (driveError) {
      const msgs: Record<string, string> = {
        denied: "Autorização recusada pelo Google.",
        invalid_state: "Link de autorização inválido. Tente novamente.",
        no_refresh_token: "O Google não emitiu um token de renovação. Tente reconectar.",
        exchange_failed: "Falha ao concluir a autorização. Tente novamente.",
      };
      toast(msgs[driveError] ?? "Erro ao conectar o Google Drive.", "error");
      // Remove o parâmetro da URL sem recarregar a página.
      const url = new URL(window.location.href);
      url.searchParams.delete("drive_error");
      window.history.replaceState({}, "", url.toString());
    }

    if (driveConnected === "1") {
      const url = new URL(window.location.href);
      url.searchParams.delete("drive_connected");
      window.history.replaceState({}, "", url.toString());
      // Abre o Picker automaticamente após o OAuth.
      handleClick();
    }
    // Roda só na montagem.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const busy = phase !== "idle";
  const label: Record<Phase, string> = {
    idle: "Importar do Google Drive",
    checking: "Verificando conexão…",
    redirecting: "Abrindo autorização…",
    "loading-picker": "Carregando Picker…",
    importing: "Importando…",
  };

  return (
    <button
      type="button"
      disabled={busy}
      onClick={handleClick}
      className="flex items-center gap-2 rounded-lg border border-border bg-surface px-4 py-2 text-sm font-medium transition-colors hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-60"
      aria-label={label[phase]}
    >
      {busy ? (
        <Loader2 className="size-4 shrink-0 animate-spin" />
      ) : (
        <CloudDownload className="size-4 shrink-0 text-accent" />
      )}
      {label[phase]}
    </button>
  );
}
