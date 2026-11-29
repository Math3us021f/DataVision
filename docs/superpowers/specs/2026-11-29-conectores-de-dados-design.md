# Projeto: conectores de dados (caminho A)

Mapa: [[INDEX_OBSIDIAN]] · Estado: [[STATUS]] · Decisões: [[DECISIONS]]
**Situação: aprovado em 2026-11-29** ([[ROTEIRO]]). Nenhum código foi escrito.

## Intenção
SaaS que lê dados onde o cliente já os guarda, gera dashboards automaticamente e os entrega de forma prática. Primeiro público: pequenas e médias empresas com planilhas no Google Drive. Depois: S3, BigQuery, Fabric e APIs.

## Objetivos
- Organizações separadas entre si.
- Uma "peça de conector": o upload atual é o primeiro, o Google Drive o segundo.
- MVP confiável: testes passando, revisão de segurança completa e nenhum achado crítico, alto ou médio aberto.

## Fora deste projeto
S3, BigQuery, Fabric, APIs, atualização agendada, cobrança, cadastro público, IA generativa e deploy em nuvem (plano à parte).

## Caminhos considerados
| Caminho | Ganha | Perde | Escolha |
|---|---|---|---|
| A: Drive primeiro, com conector | menor entrega, reaproveita o motor | bancos e APIs depois | **escolhido** |
| B: Drive e BigQuery | prova os dois tipos de fonte | quase um segundo motor | não |
| C: plataforma genérica | cobertura ampla | demora; abstrai sem cliente | não |

## Desenho

### 1. Organizações
- Modelos `Organization` e `Membership` (papel: `admin` ou `membro`). No MVP, cada usuário pertence a **uma** organização.
- Datasets, dashboards e conexões pertencem à organização. Toda consulta filtra por ela no servidor; de outra organização responde `404`.
- Membros veem os datasets da organização; excluir ou desconectar cabe ao autor ou ao admin da organização.
- O `is_admin` atual vira "administrador da plataforma" e **não** lê dados de clientes pela interface.
- Migração: criar uma organização padrão e mover os dados existentes (são só de teste).

### 2. Conector
Contrato mínimo: dado um dataset, devolver **os bytes do arquivo e um identificador de versão**. Perfil, consultas e gráficos continuam iguais.
- `upload`: MinIO, como hoje; a versão é o `object_key`.
- `google_drive`: lê pela API do Drive; a versão é a revisão informada pelo Drive.
- O cache de arquivos hoje supõe que o conteúdo nunca muda. A chave passa a ser `(dataset, versão)`.
- Não criar abstração para banco de dados agora: BigQuery terá desenho próprio.

### 3. Google Drive
- OAuth do Google com a permissão `drive.file` e o Google Picker: o app só enxerga o que a pessoa escolher. É não sensível; `drive.readonly` e `drive` são restritas ([documentação](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)).
- Token de renovação **cifrado** no banco, com chave fora do banco; nunca em log, resposta ou Git.
- `state` verificado no retorno do OAuth; "Desconectar" revoga no Google e apaga o token.
- Arquivos: `.csv`, `.xlsx` e Planilhas Google (exportadas como `.xlsx`). Valem os limites de hoje (10 MB, proteção contra bomba zip).
- O arquivo **não é copiado** para o MinIO; fica só em memória durante a análise. O perfil salvo guarda estatísticas e valores frequentes, que **são dados do cliente**.
- Atualização sob demanda: ao abrir o dashboard, comparar a versão; se mudou, refazer o perfil. Gráfico que usa coluna removida mostra aviso.
- Acesso revogado ou arquivo apagado: mensagem clara, sem apagar o dashboard.
- O CSP precisará liberar os domínios do Picker, só na tela que o usa.

### 4. Entrega dos dashboards (fases seguintes)
| Fase | Entrega | Cuidado |
|---|---|---|
| E1 | Exportar PDF, PNG e CSV do que está na tela | CSV: neutralizar fórmulas |
| E2 | Link de leitura com validade e revogação | quem tem o link vê os dados |
| E3 | Incorporar no sistema do cliente (`iframe`) com token curto assinado pelo servidor dele e lista de domínios permitidos | hoje o app proíbe `iframe`; liberar só nessa rota |
| E4 | API de leitura dos resultados, com chave por organização | limite de uso e auditoria |

E1 entra no MVP. E2 a E4 só depois de um cliente pedir, e exigem a aplicação publicada com HTTPS.

## Ordem de construção
1. Organizações.
2. Conector, movendo o upload atual para ele (sem mudar o comportamento).
3. Google Drive.
4. Exportação (E1).
5. Revisão de segurança completa.
6. Plano de nuvem.

Cada passo termina com testes passando e sua aprovação antes do próximo.

## Testes
- Isolamento: usuário de uma organização não acessa nada de outra, em todas as rotas.
- Drive: Google substituído por um falso nos testes; casos de token revogado, arquivo apagado, grande demais ou alterado.
- Token não aparece em respostas nem em logs.

## Depende de você
- Criar o projeto no Google Cloud e as credenciais OAuth (guardadas no `.env`, nunca no chat).
- Autorizar, no passo 6, a publicação na internet, hoje fora do MVP ([[CLAUDE]]).

## A confirmar antes do passo 3
- Limite de tamanho da exportação de Planilhas Google.
- Requisitos do Google para publicar o app de OAuth (domínio, política de privacidade).
- Biblioteca de cifragem dos tokens (dependência nova).

## Decisões que tomei por você (revise)
Uma organização por usuário; dois papéis; membros compartilham datasets; administrador da plataforma sem acesso aos dados; sem cópia do arquivo do Drive; só E1 no MVP.
