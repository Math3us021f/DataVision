# Status (atualizado em 2026-11-29)

Mapa: [[INDEX_OBSIDIAN]] · Roteiro: [[ROTEIRO]] · Decisões: [[DECISIONS]]

## Onde estamos
- Base pronta: antigas etapas 0 a 11. A etapa 12 (deploy no servidor Ubuntu) foi encerrada **sem deploy**.
- MVP replanejado (caminho A, Google Drive): seções **M0** e **M1** (organizações) feitas; próxima **M2, peça de conector**.
- Backend em Django, interface em React.

## Validado em 2026-11-29
- Após a M1: 425 testes `pytest` e 107 Playwright (105 na suíte completa e 2 novos à parte).
- `pip-audit` e `npm audit`: nenhuma vulnerabilidade conhecida.
- Revisão de código parcial: 6 correções aplicadas ([[revisao_seguranca_2026-11-29]]).

## Próximo passo
1. Planejar a M2 ([[2026-11-29-conectores-de-dados-design]], seção 2).

## Pendências da M1
- Limite sob criações simultâneas: protegido por trava no banco, sem teste automatizado.
- O banco de desenvolvimento acumula contas e organizações criadas pelos testes de interface.

**Nenhum plano de deploy está aprovado.** Nuvem fica para depois do MVP.
