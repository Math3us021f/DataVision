# Roteiro do primeiro MVP

Mapa: [[INDEX_OBSIDIAN]] · Estado: [[STATUS]] · Decisões: [[DECISIONS]] · Detalhe técnico: [[2026-11-29-conectores-de-dados-design]]

## Produto
Dashboards automáticos a partir das planilhas que a empresa já tem, sem o cliente montar nada. Primeiro público: pequenas e médias empresas que usam Google Drive.

## Já pronto (histórico em [[escopo_e_roteiro]])
Login com sessão e dois passos, usuários e auditoria, administração, upload de CSV/Excel, perfilamento, dashboards automáticos e personalizáveis.

## Seções do MVP
| Seção | Entrega | Pronto quando | Situação |
|---|---|---|---|
| M0 | Documentação nova e limpeza | links e testes conferidos | concluída (2026-11-29) |
| M1 | Organizações (isolamento entre empresas) | teste de isolamento em todas as rotas | concluída (2026-11-29) |
| M2 | Peça de conector, com o upload atual | comportamento igual, testes passando | concluída (2026-12-02) |
| M3 | Google Drive (`drive.file` + Picker, token cifrado) | planilha do Drive vira dashboard; falhas tratadas | concluída (2026-12-05) |
| M4 | Exportar PDF, PNG e CSV | exportação conferida; CSV sem fórmulas | concluída (2026-12-05) |
| M5 | Revisão de segurança completa | nenhum achado crítico, alto ou médio aberto | pendente |

**Depois do MVP** (cada um com plano próprio): nuvem; link, `iframe` e API de resultados; S3, BigQuery, Fabric e APIs.

## Estratégia
- Uma seção por vez; cada uma termina com testes, documentação e aprovação.
- Nada fora da tabela sem decisão registrada em [[DECISIONS]].
- A partir da M2, mostrar a 2 ou 3 empresas, **com dados fictícios**, antes de seguir polindo.
- Roda só na máquina local; publicar na internet exige autorização explícita ([[CLAUDE]]).

## Critério de MVP pronto
M1 a M5 concluídas, `pytest` e Playwright passando, nenhum achado crítico, alto ou médio aberto.

## Depende do usuário
Para a M3: criar o projeto e as credenciais OAuth no Google Cloud (valores só no `.env`).

## Riscos abertos
- Rotas de administração e auditoria, motor de consultas e frontend ainda não revisados ([[revisao_seguranca_2026-11-29]]).
- Limites de tentativas e de consultas vivem na memória: exigem um único processo.
