# Decisões

Mapa: [[INDEX_OBSIDIAN]] · Estado: [[STATUS]]

## Segurança — M5 (2026-12-05)
- Risco aceito: `/drive/token-for-picker` expõe access_token ao frontend. Exigido pela Google Picker API. Mitigado pela CSP (drive.readonly). Documentado como aceito para o MVP.
- Risco aceito: rate limit das rotas de analytics é semáforo global. Sem limite por usuário. Suficiente para MVP single-process com usuários internos.

## Arquitetura
- 2026-10-24: PostgreSQL no lugar de SQLite; usuários individuais, sem multi-tenant. [[escopo_e_roteiro]]
- 2026-10-24: MinIO para arquivos originais; imagem Chainguard; dev separado da produção. [[escopo_e_roteiro]]
- 2026-11-02: Django 5.2 LTS + Django Ninja substituem FastAPI (mais controle; ORM e migrações). [[migracao_django]]
- 2026-11-02: Interface em React + TypeScript (Vite, Tailwind, ECharts). [[CLAUDE]]
- 2026-11-02: gunicorn com 1 processo e 8 threads (limites de taxa vivem na memória). [[migracao_django]]
- 2026-11-02: WhiteNoise serve os estáticos; sem proxy por enquanto. [[migracao_django]]
- Docker Compose em dev; arquivo de produção separado. [[etapa12_validacao_mvp]]

## Dados e análise
- 2026-10-24: cada usuário é dono dos próprios datasets (CSV/Excel, até 10 MB). [[escopo_e_roteiro]]
- 2026-11-02: análise e dashboards só por regras determinísticas; sem IA generativa. [[escopo_e_roteiro]]

## Produto e MVP (2026-11-29)
- Deploy no servidor Ubuntu adiado; o MVP roda só local. [[ROTEIRO]]
- MVP pelo caminho A: organizações, conector, Google Drive, exportação e revisão de segurança. [[2026-11-29-conectores-de-dados-design]]
- Nuvem só depois do MVP; avaliação preliminar: container Django com Supabase (Vercel limita o corpo da requisição a 4,5 MB). [[ROTEIRO]]
- Documentos antigos movidos para `docs/arquivo/`. [[INDEX_OBSIDIAN]]

## Organizações (M1, 2026-11-29)
- Uma organização por usuário (`User.organization`), sem tabela de vínculo; o dataset segue a organização do autor. [[2026-11-29-conectores-de-dados-design]]
- Cliente: 1 admin e 2 usuários ativos; DataVision sem limite e dona dos dados antigos. Limites são campos da organização. [[ROTEIRO]]
- Colegas veem os dados da empresa; alteram o autor e o admin da empresa. [[ROTEIRO]]
- Admin da empresa cria, desativa e redefine senha das contas dela; excluir conta e alterar e-mail são da plataforma. [[ROTEIRO]]
- Só o admin da plataforma muda a organização/papel de uma conta; quem tem datasets não muda de empresa. [[ROTEIRO]]
- Admin da plataforma lê dados de qualquer empresa, sem alterar, com auditoria por dataset e hora. [[ROTEIRO]]

## Conectores (M2, 2026-12-02)
- `datasets/connectors.py` é o único ponto de acesso ao MinIO: `store()` grava, `fetch()` lê. Nenhum outro módulo importa `storage.get_minio_client()` diretamente. [[ROTEIRO]]

## Segurança
- Autorização no backend; sem cadastro público. [[CLAUDE]]
- 2026-10-24: aplicação usa usuário de banco com privilégios limitados. [[escopo_e_roteiro]]
- 2026-10-24: logs só da própria aplicação; sem socket do Docker. [[escopo_e_roteiro]]
- 2026-10-24: explorador somente leitura, restrito a uma pasta e a extensões permitidas. [[escopo_e_roteiro]]
- 2026-11-02: sessão no banco, 8 h no máximo e 15 min de inatividade; CSRF ligado. [[migracao_django]]
- 2026-11-02: login em dois passos por e-mail; falha no envio bloqueia o login. [[escopo_e_roteiro]] (desativação pela conta adicionada depois: ver `git log`)
- MVP restrito à rede local; sem exposição pública. [[CLAUDE]]
- 2026-11-29: toda conferência de senha reserva a tentativa antes (limite não furável em paralelo). [[revisao_seguranca_2026-11-29]]
- 2026-11-29: toda leitura de arquivo com Pandas divide as mesmas vagas. [[revisao_seguranca_2026-11-29]]
- 2026-11-29: senhas comuns recusadas; desativar os dois passos encerra as outras sessões e avisa. [[revisao_seguranca_2026-11-29]]
- 2026-11-29: MinIO de desenvolvimento na porta 19000 do host (a 9000 é usada por outro projeto). [[README]]
