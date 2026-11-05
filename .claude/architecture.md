# Arquitetura do Projeto: DataVision

Este documento define as diretrizes arquiteturais, restrições de infraestrutura, padrões de segurança e a estratégia de evolução do ecossistema DataVision. Todas as implementações devem aderir estritamente a este documento e às diretrizes das competências locais em `.claude/skills/`.

---

## 1. Visão do Produto e Estratégia de Evolução

O **DataVision** é um ecossistema SaaS de Business Intelligence (BI) focado em ingestão, perfilamento automático e customização no-code de dashboards determinísticos.

### Estratégia de Ciclo de Vida do Software:

1. **Fase 1 (Atual - Estabilização do MVP):** Conclusão de ponta a ponta de todas as funcionalidades de BI de forma 100% estável e segura na stack **FastAPI**. O escopo será totalmente congelado e testado localmente nesta fase.
2. **Fase 2 (Migração de Ecossistema):** Antes do deploy em produção na nova VM externa, todo o core administrativo, de autenticação e persistência validado no MVP será refatorado e portado para o ecossistema **Django**, aproveitando suas ferramentas nativas de Multi-Tenancy, ORM, Migrations e Painel Admin.
3. **Fase 3 (Expansão de Módulos):** Introdução do módulo de gestão de campanhas de tráfego pago (Meta Ads, Google Ads, etc.), consumindo dados agregados via APIs externas em background.

---

## 2. Pilares de Segurança e Infraestrutura Local (Etapa 12)

O sistema opera sob o modelo de **Privilégio Mínimo** e **Negação por Padrão (Deny by Default)**, conforme especificado em `.claude/skills/datavision-security/`.

- **Restrição de Rede:** O MVP local é estritamente restrito a LAN (Rede Local) autorizada. Interfaces expostas ao Docker devem escutar apenas IPs locais (`127.0.0.1` ou faixas de VPN/Intranet), nunca `0.0.0.0`.
- **Zero IA Generativa na Camada de Dados:** É expressamente proibido delegar processamento de dados, transformações ou geração de queries a LLMs ou IA generativa. Toda a lógica de análise é 100% determinística.
- **Isolamento de Armazenamento:** O MinIO deve operar com credenciais de escopo restrito (IAM) ao bucket de desenvolvimento, garantindo isolamento total.
- **Auditoria Rígida:** Todas as operações críticas (Upload, Query, Exclusão) devem registrar logs na tabela de auditoria contendo `user_id`, `action`, `target` e `timestamp`.

---

## 3. Arquitetura do Motor de Analytics (Camada Desacoplada)

Para viabilizar a migração futura e indolor para o Django, o código dentro de `src/` deve ser estritamente dividido e isolado de dependências do framework web.

```text
src/
├── schemas/
│   └── analytics.py          # Modelos Pydantic (QuerySpec, FilterSpec, QueryResult)
├── services/
│   ├── dashboards.py         # Persistência de layouts (CRUD)
│   └── analytics/            # MOTOR PURO PYTHON / PANDAS
│       ├── __init__.py
│       ├── validator.py      # Validação estrita contra metadata_columns
│       ├── engine.py         # Filtros, GroupBy e Agregações determinísticas
│       └── suggestions.py    # Regras estatísticas de dashboard inicial
├── routers/
│   ├── api/
│   │   ├── analytics.py      # Endpoints FastAPI de consulta e sugestão
│   │   └── dashboards.py     # Endpoints FastAPI de CRUD do painel
│   └── web/
│       └── web.py            # Roteador de páginas Jinja2
```

### Regras de Execução do Motor de Dados (`engine.py`):

1. **Segurança contra Injeção:** É expressamente proibido o uso de `df.query()`, `eval()` ou qualquer interpolação/concatenação de strings fornecidas pelo usuário. Filtros e seleções devem utilizar estritamente indexação booleana nativa do Pandas (ex: `df[df[col] >= val]`).
2. **Concorrência e Loop de Eventos:** Operações pesadas do Pandas que rodam no mesmo processo síncrono do FastAPI devem, obrigatoriamente, ser despachadas em threads separadas usando `run_in_threadpool` para evitar o travamento do Event Loop da aplicação.
3. **Conversão Limpa para ECharts:** O backend trafega apenas JSON estruturado de dados puros (Arrays paralelos de categorias e séries), delegando toda a montagem física da `option` visual para o cliente JavaScript.

---

## 4. Estrutura e Governança do Frontend (JS Puro + ECharts)

O frontend adota unificação total sob o **Apache ECharts**, eliminando por completo o Chart.js.

- **Vendorização Estrita:** Devido a restrições de funcionamento na LAN, o script do ECharts é armazenado localmente em `src/static/vendor/echarts/echarts.min.js`, blindado contra falhas de internet ou CDN.
- **Ciclo de Vida de Instâncias:** Cada componente visual deve inicializar sua própria instância via `echarts.init()`. Mudanças de estado acionam `setOption(option, {notMerge: true})` sob um controle de _debounce_ de 300ms a 500ms para poupar I/O. Ao remover ou destruir um elemento do painel, `.dispose()` deve ser invocado explicitamente para evitar vazamentos de memória.
- **Acoplamento de Layout:** Para mitigar bugs de redimensionamento do ECharts em contêineres dinâmicos, os invólucros HTML de gráficos devem possuir **altura fixa definida em CSS** e monitoramento via `ResizeObserver`.

---

## 5. Preparação Arquitetural para Módulos de Terceiros (Meta & Google Ads)

Para garantir que o motor de dashboards funcione de forma transparente no futuro para campanhas de redes sociais:

- O contrato de entrada da API (`QuerySpec`) aceita colunas gerais. Quando os dados vierem de uma API de Ads, o serviço de sincronização fará o _de-para_ mapeando as métricas das redes (ex: _Cost_ ou _Amount Spent_) para colunas normalizadas (ex: `valor_gasto`) no PostgreSQL/MinIO.
- O motor `engine.py` processará o resultado da mesma forma, garantindo que o módulo de redes sociais reutilize 100% da inteligência visual de gráficos e tabelas criada hoje.
