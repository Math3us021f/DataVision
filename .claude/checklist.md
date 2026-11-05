# Checklist de Inspeção de Ambiente: DataVision (Etapa 12)

Este guia define os comandos e critérios de aceitação para a inspeção obrigatória em modo **SOMENTE LEITURA** do ambiente de staging/produção no Ubuntu Server 24.04 e MinIO. Nenhuma alteração de escrita, deploy (`docker compose up`) ou instalação de pacotes é permitida nesta fase.

---

## 1. Inspeção de Recursos do Host (Ubuntu Server 24.04)

Execute os comandos abaixo para mapear a capacidade do servidor e definir os limites máximos de processamento em memória para os DataFrames do Pandas:

- [ ] **Capacidade de Memória:** `free -h`
      _Objetivo:_ Garantir que há RAM livre suficiente para carregar planilhas de até 10 MB sem ativar o OOM (Out-Of-Memory) Killer do Linux.
- [ ] **Núcleos de Processamento:** `nproc`
      _Objetivo:_ Validar a quantidade de threads disponíveis para o dimensionamento do `run_in_threadpool` do FastAPI.
- [ ] **Espaço em Disco:** `df -h`
      _Objetivo:_ Verificar o armazenamento disponível nas partições onde os volumes do Docker e logs estão alocados.
- [ ] **Portas em Uso:** `ss -tlnp`
      _Objetivo:_ Confirmar que as portas lógicas da rede interna do DataVision não estão sofrendo conflito com outros serviços do Host.

---

## 2. Inspeção do Ecossistema Docker e Redes

Verifique o isolamento e o estado dos containers ativos sem reiniciar ou alterar nenhuma flag:

- [ ] **Containers Ativos:** `docker ps`
      _Objetivo:_ Mapear a integridade dos serviços atuais e as portas expostas.
- [ ] **Uso de Recursos:** `docker stats --no-stream`
      _Objetivo:_ Tirar um snapshot do consumo atual de CPU e memória dos containers de desenvolvimento.

---

## 3. Inspeção de Armazenamento (MinIO)

Valide a persistência de objetos garantindo o princípio de privilégio mínimo:

- [ ] **Isolamento de Buckets:** Verificar via console ou CLI (sem expor chaves no log) se o bucket de desenvolvimento está totalmente separado do ambiente de produção.
- [ ] **Consistência de Dados:** Confirmar se os datasets carregados em fases de teste estão persistidos corretamente no volume correspondente.

---

## 4. Inspeção de Banco de Dados (PostgreSQL)

- [ ] **Verificação de Volumes:** Validar a montagem física do volume do Postgres mapeado no Docker Compose.
- [ ] **Existência de Backup:** Confirmar a presença de um snapshot ou backup válido da base de dados atual antes da execução de qualquer script de alteração do schema (`init_db()`).

---

## 5. Critérios de Aprovação para a Próxima Fase

A Etapa 12 só será considerada concluída quando:

1. Todos os logs de comandos acima forem coletados textualmente.
2. O plano de contingência e reversão (_Rollback Plan_) para o deploy final estiver documentado.
3. Nenhuma falha de segurança de rede (interfaces escutando em `0.0.0.0`) for detectada.
