# Validação do backup operacional SQLite — E.5

**Projeto:** ProjetoIC — IFES Campus Serra
**Data da execução:** 18/12/2026
**Estado:** E.5.1 a E.5.4 aprovados para este backup local; recuperação de desastre não homologada.

## 1. Escopo

Esta validação registrou a auditoria de segurança, a criação de um único backup real, a integridade do arquivo e a restauração em diretório temporário. A execução foi manual e controlada. O backup não foi colocado no Git.

O procedimento não alterou o banco operacional, não substituiu arquivos existentes, não excluiu backups anteriores e não executou aquisição, alarmes, migrações ou mudanças de tarefas.

## 2. E.5.1 — Auditoria de segurança

A auditoria ocorreu no workspace oficial `C:\Users\katin\OneDrive\Desktop\ProjetoIC`, na `main`, commit `b8506fa`, sincronizada com `origin/main` e limpa. A branch documental do E.5.5 foi criada somente após a execução da auditoria.

- Origem canônica: `C:\Users\katin\OneDrive\Desktop\ProjetoIC\dados\leituras.db`.
- O arquivo existia e tinha 125.243.392 bytes.
- A conexão de inspeção foi aberta em `mode=ro`, com `PRAGMA query_only=ON`; `user_version=10`.
- O modo de journal observado foi `delete`; a base tinha 30.577 páginas de 4.096 bytes.
- As cinco tabelas prioritárias existiam: `meteorologia_15min`, `phb_leitura`, `kstar_leitura`, `historico_alarmes` e `ingestao_arquivos`.
- Destino: `C:\dev\backups`, fora de `dados/`; o caminho-base `leituras.db` não existia. Havia aproximadamente 269 GB livres na unidade C:.
- Não havia temporário de backup nem processo de backup/aquisição do ProjetoIC identificado no momento da liberação.
- A tarefa `AquisicaoMAWS55` estava `Ready`, com última execução às 08:57:01 e próxima prevista às 09:12. O backup terminou às 09:09:18, antes da execução seguinte. A tarefa não foi interrompida nem alterada.
- A ferramenta `app/backup_sqlite.py` foi inspecionada: usa `sqlite3.Connection.backup()`, abre a origem somente para leitura, ativa `query_only`, valida `quick_check` e `user_version`, calcula SHA-256, usa temporário no destino e publica sem sobrescrita.

**Risco OneDrive:** a origem está sob OneDrive Desktop, tem atributo de reparse point e havia um processo OneDrive ativo. O estado de sincronização não pôde ser confirmado. A validação não trata a sincronização como backup.

## 3. E.5.2 — Backup operacional real

Foi feita uma única chamada manual à CLI, com `--id e5-validacao` e saída JSON.

- **Resultado:** `OK`; código de saída 0.
- **Início:** 18/12/2026 09:09:17,301 -03 (`12:09:17,301Z`).
- **Término:** 18/12/2026 09:09:18,352 -03 (`12:09:18,352Z`).
- **Duração:** 1,051 s.
- **Arquivo:** `C:\dev\backups\leituras_backup_20261218T120917301566Z_e5-validacao_0c238b7834eb.db`.
- **Tamanho:** 125.243.392 bytes.
- **Schema:** 10.
- **`quick_check`:** `ok`.
- **SHA-256:** `df981f15da330c5858a276b5ca4cb0a913ba6a1b52af463cc25ec0136733b28d`.

O arquivo `.db` permanece fora do repositório e não deve ser versionado.

## 4. E.5.3 — Integridade do backup

O arquivo publicado foi reaberto somente para leitura, com `PRAGMA query_only=ON`. O SHA-256 foi recalculado independentemente e correspondeu ao valor da CLI.

- `PRAGMA quick_check`: `ok`.
- `PRAGMA integrity_check`: `ok`.
- `PRAGMA user_version`: `10`.
- As cinco tabelas prioritárias estavam presentes; o snapshot contém nove tabelas e sete índices explícitos.
- Nenhum erro SQLite foi reportado.

## 5. E.5.4 — Restauração isolada

O backup foi copiado sem sobrescrita para `C:\Users\katin\AppData\Local\Temp\e5-restore-v3cfxi7d\restored.db`, dentro de `tempfile.TemporaryDirectory()`. Nenhum arquivo foi copiado para `dados/`.

- Duração da cópia e verificações de restauração: 1,616 s.
- `PRAGMA integrity_check`: `ok`.
- `PRAGMA user_version`: `10`.
- SHA-256 da cópia restaurada igual ao backup: `df981f15da330c5858a276b5ca4cb0a913ba6a1b52af463cc25ec0136733b28d`.
- Manifesto, tabelas, índices, contagens e intervalos temporais coincidiram.
- O diretório temporário foi removido ao término.

### Contagens do snapshot

| Tabela | Registros |
|---|---:|
| `meteorologia_15min` | 124.041 |
| `phb_leitura` | 71.018 |
| `kstar_leitura` | 106.081 |
| `historico_alarmes` | 116 |
| `ingestao_arquivos` | 124.041 |

Essas contagens descrevem somente o snapshot de 18/12/2026, não valores atuais permanentes.

### Intervalos temporais representativos

| Tabela e campo | Mínimo | Máximo |
|---|---|---|
| `meteorologia_15min.timestamp_15min` | 2022-07-15 16:00:00 | 2026-12-18 08:45:00 |
| `phb_leitura.ts_utc` | 2022-01-01 08:00:00 | 2026-10-31 20:45:00 |
| `kstar_leitura.ts_utc` | 2022-06-30 19:45:00 | 2026-10-30 10:30:00 |
| `historico_alarmes.timestamp_evento` | 2023-01-04 13:00:00 | 2026-12-16 20:30:00 |
| `ingestao_arquivos.processado_em` | 2026-11-05 15:33:46 | 2026-12-18 08:58:02 |

Os extremos foram consultados também na cópia restaurada e coincidiram com os do backup.

## 6. Preservação da origem e controles

O procedimento abriu a origem com `mode=ro` e `PRAGMA query_only=ON`; as operações de escrita da ferramenta ficaram limitadas ao temporário e ao novo arquivo no destino. O tamanho da origem e seu horário de modificação permaneceram iguais antes e depois do backup. A comparação somente leitura da origem com o snapshot validado também encontrou as mesmas contagens e intervalos temporais.

Não houve escrita pelo procedimento no banco operacional, migração executada ou criada, alteração de tarefa agendada, aquisição manual, geração manual de alarmes, restauração sobre a origem ou exclusão de backup anterior. A pasta de destino passou de um para dois arquivos; o arquivo preexistente foi preservado e não restaram temporários.

## 7. Limitações e conclusão

- Origem e backup estão na mesma unidade física C:; não há segunda cópia externa confirmada.
- O estado de sincronização do OneDrive não foi verificado.
- Não há automação periódica, retenção implementada ou monitoramento contínuo de backups.
- RPO e RTO não foram aprovados.
- Esta execução comprova a criação e restauração isolada de um snapshot local específico. **Não homologa recuperação de desastre nem restauração/substituição do banco operacional.**

**Conclusão:** E.5.1 a E.5.4 aprovados para a validação deste backup local. E.5.5 consolida a documentação. A Fase 12 permanece parcial.
