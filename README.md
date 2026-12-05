# DataVision

Plataforma de análise automática de planilhas. O usuário envia um arquivo CSV ou Excel (ou importa do Google Drive), o sistema gera um perfil completo dos dados e oferece um dashboard interativo com gráficos, filtros, exportação em PDF/PNG/CSV e layout personalizável por arrasto.

Desenvolvido como projeto de aprendizado e MVP local. Backend em Django 5.2 LTS + Django Ninja; interface em React + TypeScript + Tailwind + ECharts.

---

## Sumário

- [Arquitetura](#arquitetura)
- [Fluxos do sistema](#fluxos-do-sistema)
- [Stack de tecnologia](#stack-de-tecnologia)
- [Configurar o ambiente](#configurar-o-ambiente)
- [Iniciar a aplicação](#iniciar-a-aplicação)
- [Executar os testes](#executar-os-testes)
- [Desenvolvimento da interface](#desenvolvimento-da-interface)
- [Banco de dados e migrações](#banco-de-dados-e-migrações)
- [Encerrar os serviços](#encerrar-os-serviços)
- [Documentação interna](#documentação-interna)

---

## Arquitetura

O sistema roda em quatro containers Docker coordenados pelo Compose. O navegador se comunica apenas com o container `app`; os demais ficam na rede interna.

```mermaid
graph TD
    Browser["Navegador\n(React SPA)"]

    subgraph Docker["Docker Compose"]
        App["app\nDjango 5.2 + Ninja\nGunicorn · porta 8000"]
        DB["db\nPostgreSQL 18\nporta 15432 (dev)"]
        Minio["minio\nMinIO\nporta 19000 / 9001"]
        Mail["mailpit\nMailpit\nporta 8025"]
    end

    Google["Google Drive API\n(OAuth 2.0)"]

    Browser -->|"HTTP (JSON + sessão)"| App
    App -->|"ORM Django"| DB
    App -->|"SDK MinIO"| Minio
    App -->|"SMTP 1025"| Mail
    App -->|"REST (OAuth)"| Google
    Browser -.->|"Google Picker SDK\n(CDN — integração Drive)"| Google
```

**Responsabilidades de cada serviço:**

| Serviço | Responsabilidade |
|---------|-----------------|
| `app` | API JSON, autenticação, análise e dashboards; entrega a casca React |
| `db` | Usuários, organizações, metadados, permissões e auditoria |
| `minio` | Armazena os arquivos originais enviados pelos usuários |
| `mailpit` | Coleta e-mails de desenvolvimento; nada sai da máquina |

---

## Fluxos do sistema

### 1. Do arquivo ao dashboard

```mermaid
flowchart TD
    A([Usuário logado]) --> B{Origem do arquivo}

    B -->|Upload local| C["POST /datasets/upload\nCSV ou Excel · máx 10 MB"]
    B -->|Google Drive| D["OAuth → Picker\nGET /drive/token-for-picker\nPOST /drive/import"]

    C --> E["Validação\ntipo · tamanho · zip bomb"]
    D --> E

    E -->|Rejeitado| ERR([Erro 400 / 403 / 413])
    E -->|Aceito| F["Salva no MinIO\nobjeto com chave UUID"]

    F --> G["Cria Dataset no Postgres\nnome · formato · tamanho · dono"]

    G --> H["POST /datasets/id/profile\nAnálise automática"]

    H --> I["Profiling por coluna\ntipo · nulos · únicos\nestatísticas · top valores"]

    I --> J["Salva DatasetProfile\nno Postgres"]

    J --> K["Dashboard\nGET /analytics/query\nwidgets · filtros · layout"]

    K --> L([Exportar\nPDF · PNG · CSV])
```

### 2. Autenticação — login em dois fatores

```mermaid
sequenceDiagram
    actor U as Usuário
    participant F as Frontend (React)
    participant B as Backend (Django)
    participant M as Mailpit / SMTP

    U->>F: Preenche usuário e senha
    F->>B: POST /login (CSRF protegido)

    alt Conta sem e-mail cadastrado
        B-->>F: 200 · sessão criada
        F-->>U: Redireciona para /app
    else Conta com e-mail cadastrado
        B->>M: Envia código de 6 dígitos (HMAC · 10 min · uso único)
        B-->>F: 200 · status=2fa_required · e-mail mascarado
        F-->>U: Tela de código

        U->>F: Digita o código
        F->>B: POST /login/verify

        alt Código correto
            B-->>F: 200 · sessão criada
            F-->>U: Redireciona para /app
        else Código errado (até 5 tentativas)
            B-->>F: 401 · tentativas restantes
        else Código expirado ou esgotado
            B-->>F: 401 · reiniciar login
        end
    end

    Note over B: Sessão expira após 15 min sem atividade<br/>ou 8 h de uso contínuo
```

### 3. Motor de consultas analíticas

```mermaid
flowchart LR
    W["Widget do dashboard\ntipo · coluna · agregação · filtros"]

    W --> V["Validador\nwhitelist de funções\ne operadores"]

    V -->|Inválido| E([422 Unprocessable])
    V -->|Válido| S{"Semáforo\nmáx 3 simultâneas"}

    S -->|Sem vaga após 5 s| T([503 Busy])
    S -->|Vaga disponível| C["Cache de DataFrames\núltimos 3 arquivos em memória"]

    C -->|Cache hit| Q["Pandas\nfilter · groupby · agg"]
    C -->|Cache miss| M["Baixa do MinIO\ncacheia o DataFrame"]
    M --> Q

    Q -->|Timeout 15 s| TO([504 Timeout])
    Q -->|OK| R([JSON com resultado\npara o gráfico ECharts])
```

---

## Stack de tecnologia

| Camada | Tecnologia |
|--------|-----------|
| Backend | Python 3.13 · Django 5.2 LTS · Django Ninja |
| Banco de dados | PostgreSQL 18 |
| Armazenamento de arquivos | MinIO (S3-compatible) |
| Análise de dados | Pandas · openpyxl |
| Autenticação | Sessão Django · HMAC para 2FA · Fernet para tokens OAuth |
| Frontend | React 18 · TypeScript · Vite · Tailwind CSS · ECharts |
| Exportação | html2canvas · jsPDF (PDF/PNG) · CSV direto da API |
| Dashboard | react-grid-layout (drag & resize) |
| Testes backend | pytest-django — 461 testes |
| Testes e2e | Playwright |
| Container | Docker · Docker Compose |
| E-mail dev | Mailpit |

---

## Configurar o ambiente

### Pré-requisitos

- Docker Desktop (containers Linux habilitados)
- Git

Python e Node **não** precisam estar instalados no Windows — tudo roda dentro dos containers.

### Variáveis de ambiente

Copie o arquivo de exemplo e preencha com seus valores (nunca commite o `.env`):

```bash
cp .env.example .env
```

| Variável | Descrição |
|----------|-----------|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Superusuário do Postgres (só para DBeaver / acesso manual) |
| `APP_DB_USER` / `APP_DB_PASSWORD` | Usuário da aplicação (privilégio limitado) |
| `SECRET_KEY` | Chave para assinar cookies e códigos de verificação |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Admin inicial do DataVision (criado na primeira subida) |
| `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` / `MINIO_BUCKET` | MinIO local de desenvolvimento |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `DRIVE_TOKEN_ENCRYPTION_KEY` | Integração com Google Drive (opcional) |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | SMTP real (opcional; sem isso, e-mails vão para o Mailpit) |

---

## Iniciar a aplicação

```bash
# 1. Constrói as imagens
docker compose build

# 2. Gera a interface React (primeira vez e após mudanças em frontend/src/)
docker compose --profile frontend run --rm frontend

# 3. Sobe todos os serviços
docker compose up -d
```

Ao subir, o container `app` aplica as migrações do banco, cria o administrador inicial e o bucket no MinIO automaticamente.

| Endereço | O quê |
|----------|-------|
| `http://localhost:8000/app` | Interface (React) |
| `http://localhost:8000/docs` | Swagger da API (somente em desenvolvimento) |
| `http://localhost:8025` | Mailpit — caixa de e-mails de desenvolvimento |
| `http://localhost:9001` | Console web do MinIO |
| `localhost:15432` | PostgreSQL (para DBeaver ou psql) |

### Verificar se está funcionando

```bash
curl http://localhost:8000/health
# Resposta esperada: {"status": "ok", "application": "DataVision"}
```

Para testar os endpoints manualmente (login, upload, consultas), veja [docs/testes_manuais.md](docs/testes_manuais.md).

---

## Executar os testes

### Testes unitários e de integração (pytest)

```bash
docker compose exec -T app python -m pytest -q
```

Usam banco próprio (`datavision_dj_test`) e um MinIO em memória — não afetam dados de desenvolvimento.

### Testes de interface (Playwright / end-to-end)

Requerem a aplicação e a interface no ar:

```bash
docker compose up -d
docker compose --profile test run --rm e2e

# Remove os dados criados pelos testes no banco de desenvolvimento
docker compose exec -T app python manage.py limpar_testes --apagar
```

Sem `--apagar`, o comando apenas lista o que seria removido.

**E-mail nos testes:** sem `SMTP_*` no `.env`, todos os e-mails vão para o Mailpit em `http://localhost:8025`. Com SMTP real configurado, endereços fictícios (`.exemplo.com`, `.test`) ainda vão para o Mailpit — a suíte de testes pode rodar com envio real ativo sem problema.

---

## Desenvolvimento da interface

A interface vive em `frontend/` e é servida pelo Django em `/app`. O Node roda apenas em container.

```bash
# Recompilar após mudar frontend/src/
docker compose --profile frontend run --rm frontend

# Instalar ou atualizar uma dependência npm
docker compose --profile frontend run --rm frontend npm install <pacote>
# Commite o package-lock.json atualizado
```

Na imagem de produção (`docker build --target production .`) o build do frontend acontece em estágio separado e a imagem final não contém Node.

---

## Banco de dados e migrações

As tabelas são gerenciadas pelas migrações do Django (`backend/*/migrations/`) e aplicadas automaticamente ao subir o container.

```bash
# Gera um novo arquivo de migração após alterar um modelo
docker compose exec -T app python manage.py makemigrations

# Veja o SQL que será executado antes de aplicar
docker compose exec -T app python manage.py sqlmigrate <app> <número>
```

Commite o arquivo de migração gerado. Migrações já aplicadas não devem ser editadas.

---

## Encerrar os serviços

```bash
docker compose down
```

Os volumes (`db_data`, `minio_data`) são preservados entre reinicializações. Para remover tudo incluindo os dados:

```bash
docker compose down -v   # CUIDADO: apaga o banco e os arquivos do MinIO
```

---

## Documentação interna

| Arquivo | Conteúdo |
|---------|----------|
| [docs/ROTEIRO.md](docs/ROTEIRO.md) | MVP: seções M0 a M5 e status de cada uma |
| [docs/STATUS.md](docs/STATUS.md) | Estado atual do projeto |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Decisões de arquitetura e segurança |
| [docs/testes_manuais.md](docs/testes_manuais.md) | Exemplos de `curl` para todos os endpoints |
| [docs/RISCOS_E_BENEFICIOS.md](docs/RISCOS_E_BENEFICIOS.md) | Análise de riscos e benefícios do projeto |
| [CLAUDE.md](CLAUDE.md) | Regras de desenvolvimento (contexto para o Claude Code) |
