# Status (atualizado em 2026-12-05)

Mapa: [[INDEX_OBSIDIAN]] · Roteiro: [[ROTEIRO]] · Decisões: [[DECISIONS]]

## Onde estamos
- Base pronta: antigas etapas 0 a 11. A etapa 12 (deploy no servidor Ubuntu) foi encerrada **sem deploy**.
- MVP replanejado (caminho A, Google Drive): seções **M0**, **M1**, **M2**, **M3** e **M4** concluídas; próxima **M5, revisão de segurança**.
- Backend em Django, interface em React.

## Validado em 2026-11-29 (M1)
- 425 testes `pytest` e 107 Playwright (105 na suíte completa e 2 novos à parte).
- `pip-audit` e `npm audit`: nenhuma vulnerabilidade conhecida.
- Revisão de código parcial: 6 correções aplicadas ([[revisao_seguranca_2026-11-29]]).

## Validado em 2026-12-02 (M2)
- 429 testes `pytest` passando dentro do container após as mudanças da M2.
- Nenhuma alteração de comportamento externo: API, testes e fluxo de upload idênticos.

## Validado em 2026-12-05 (M3)
- 447 testes `pytest` passando (18 novos de Drive).
- Google Drive: autorização OAuth, callback, importação de CSV/xlsx/Sheets, desconexão.
- Tokens cifrados com Fernet no banco; nenhum valor em texto puro.

## Validado em 2026-12-05 (M4)
- 447 testes `pytest` passando.
- 13 testes Playwright (e2e) passando (eram 7 falhas antes das correções).
- Exportação PDF/PNG (html2canvas + jsPDF, fundo correto no dark mode) e CSV (endpoint existente).
- Drag e resize de widgets com react-grid-layout; layout salvo/restaurado no banco.
- Drawer lateral de configuração por widget (`WidgetSettingsDrawer`).
- Bugs corrigidos: clique no menu "..." não mais ativa drag; `LayoutItem` aceita campos extras do react-grid-layout; drawer não bloqueia interações fora dele; overflow horizontal no mobile corrigido.

## M5 — Revisão de segurança completa (2026-12-05)

Nenhum achado crítico ou alto. Cinco achados corrigidos:
- MEDIO-1: requests.utils.quote → urllib.parse.quote em datasets/drive.py
- MEDIO-2: save_uploaded_dataset valida comprimento do nome de arquivo
- MEDIO-3: DriveImportIn.file_id com max_length e pattern; DriveImportIn.name com max_length
- BAIXO-1: sort_by em get_rows com max_length=200
- BAIXO-2: CreateUserIn e ResetPasswordIn com extra="forbid"
- BAIXO-3: header Permissions-Policy adicionado ao middleware CSP

Riscos aceitos (documentados em DECISIONS.md):
- access_token em /drive/token-for-picker
- rate limit de analytics por usuário

Testes: 461 pytest (14 novos em test_m5_security.py)

## Próximo passo
MVP concluído.

## Pendências da M1
- Limite sob criações simultâneas: protegido por trava no banco, sem teste automatizado.
- O banco de desenvolvimento acumula contas e organizações criadas pelos testes de interface.

## Pendências da M3
- Google Picker: implementado no frontend (DriveImportButton.tsx). Aguarda teste manual com conta Google real.

**Nenhum plano de deploy está aprovado.** Nuvem fica para depois do MVP.
