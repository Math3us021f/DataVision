# Riscos, benefícios e eficiência

Mapa: [[INDEX_OBSIDIAN]] · Estado: [[STATUS]] · Decisões: [[DECISIONS]] · Roteiro: [[ROTEIRO]]

Uma linha por ponto, para apoiar as decisões. **Evidência:** `medido` (há teste ou número), `lido` (visto no código) ou `hipótese`.

| Data | Área | Tipo | Ponto | Evidência | O que fazer |
|---|---|---|---|---|---|
| 2026-11-29 | Processo | risco | Duas frentes em paralelo tocam o mesmo carregamento de arquivo | lido | emenda `connectors`/`reading` feita antes; revisar antes de juntar |
| 2026-11-29 | Datasets | benefício | Separar "buscar bytes" de "interpretar" permite o Drive sem mexer na análise | hipótese | confirmar na M3 |
| 2026-11-29 | Segurança | risco | Revisão completa só na M5; testes não cobrem tudo | lido | [[revisao_seguranca_2026-11-29]] |
| 2026-11-29 | IA | risco | Modelo local disputaria os 4 GB do servidor-alvo | hipótese | medir fora do MVP antes de decidir |
| 2026-11-29 | Eficiência | benefício | Para arquivos de até 10 MB, manter Pandas evita DuckDB e Parquet | hipótese | só reavaliar com medição |
