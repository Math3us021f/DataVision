# Status (atualizado em 2026-11-29)

Mapa: [[INDEX_OBSIDIAN]] · Decisões: [[DECISIONS]]

## Onde estamos
- Etapas 0 a 11 concluídas: DataVision Admin, datasets, perfilamento e dashboards.
- Etapa 12 (validação do MVP e plano de deploy): **em andamento**.
- Backend em Django, interface em React ([[migracao_django]]).

## Validado em 2026-11-29
- 384 testes `pytest` e 105 Playwright passando.
- `pip-audit` e `npm audit`: nenhuma vulnerabilidade conhecida.
- Revisão de código parcial: 6 correções aplicadas ([[revisao_seguranca_2026-11-29]]).

## Validado antes (registrado nos documentos)
- Testes após a migração.
- Ensaio de produção em pilha isolada.
- Backup e restauração do PostgreSQL ensaiados em dev (antes da migração).
- Inventário somente leitura do servidor ([[etapa12_validacao_mvp]]).

## Depois desses registros (ver `git log`)
- Datasets: favoritar, renomear/descrever, baixar original, ordenar/filtrar, pré-visualização paginada.
- Conta: desativar verificação em duas etapas, aba Segurança reorganizada, tema violeta.
- Ajustes de rate limit, analytics e Dockerfile.

## Próximo passo
1. Decidir os pontos abertos da seção 6 de [[etapa12_validacao_mvp]].
2. Confirmar a configuração efetiva de acesso remoto do servidor.
3. Refinar o plano de deploy e submetê-lo à aprovação.

**O plano de deploy não está aprovado:** nada muda no servidor sem autorização.

## Pendências
- Backup do armazenamento de arquivos não ensaiado.
- Integração com o armazenamento do servidor não testada.
