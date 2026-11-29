# Revisão de segurança de 2026-11-29

Mapa: [[INDEX_OBSIDIAN]] · Estado: [[STATUS]] · Decisões: [[DECISIONS]] · Exemplos: [[testes_manuais]] · Revisão anterior: [[etapa12_validacao_mvp]]

Revisão **parcial** (não é auditoria completa). Seis pontos encontrados e corrigidos.

## Correções
| # | Prioridade | Problema | Correção | Onde (em `backend/`) |
|---|---|---|---|---|
| 1 | Média | Troca da própria senha sem limite de tentativas | 5 erros travam por 60 s (`429`) | `accounts/account.py` |
| 2 | Média | Amostra, linhas e perfil sem limite de simultaneidade | Dividem as 3 vagas das consultas; sem vaga após 5 s: `503` | `datasets/services.py` |
| 3 | Baixa | Desativar os dois passos passava despercebido | Encerra as outras sessões, cria notificação e avisa o endereço removido | `accounts/account.py` |
| 4 | Baixa | Requisições simultâneas furavam o limite de tentativas | A tentativa é reservada antes de conferir a senha | `core/rate_limit.py` |
| 5 | Baixa | Senhas comuns aceitas | Recusadas com a lista do Django (`400`) | `accounts/passwords.py` |
| 6 | Baixa | Download podia ficar em cache | `Cache-Control: no-store` | `datasets/api.py` |

## Comportamento a conhecer
- A regra 5 vale para senhas **novas** (criar usuário, redefinir, trocar). Senhas já salvas continuam valendo.
- O administrador inicial criado por `ensure_admin` não passa por essa regra.
- Se o aviso por e-mail falhar, a desativação vale mesmo assim (fica registrado no log).
- O limite continua na memória do processo: zera ao reiniciar e exige um único processo.

## Verificação (2026-11-29)
- 384 testes `pytest` (novos em `tests/test_security_hardening.py`) e 105 Playwright passando.
- `curl` na aplicação real: itens 1, 5 e 6. Itens 2, 3 e 4: só por testes automatizados.
- `pip-audit` e `npm audit`: nenhuma vulnerabilidade conhecida.
- Testes que usavam uma senha comum passaram a usar outra.

## Não revisado
- Código das rotas de administração e auditoria, motor de consultas e frontend.
- Comportamento sob carga e upload muito grande antes da checagem de tamanho.
- O servidor (ver [[etapa12_validacao_mvp]]).
