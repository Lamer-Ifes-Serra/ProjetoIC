# Validacao operacional do health check — Bloco E.3

**Projeto:** ProjetoIC — IFES Campus Serra
**Data:** 17/12/2026
**Estado:** implementacao e testes automatizados concluidos; validacao operacional parcial, sem homologacao completa.

## 1. Objetivo e escopo

Este relatorio consolida a auditoria E.3.1, a implementacao E.3.2, os testes E.3.3 e a validacao operacional E.3.4 do health check da Fase 12.

O health check oferece diagnosticos pontuais de leitura. Esta entrega nao modifica aquisicao, alarmes, dashboard, tarefas agendadas ou banco operacional. A execucao natural da tarefa de alarmes permanece nao comprovada.

## 2. Arquitetura implementada

O modulo [`healthcheck.py`](../app/healthcheck.py) e executado por:

```text
python -m app.healthcheck
```

`--json` emite o relatorio estruturado. `--skip-quick-check` desativa a verificacao SQLite opcional. Os limites de frescor e espaco em disco podem ser configurados por argumentos da CLI.

| Componente | Diagnostico |
|---|---|
| SQLite e schema | Abertura do banco, versao do schema e consultas necessarias ao diagnostico |
| Integridade SQLite | `PRAGMA quick_check`, habilitado por padrao e desativavel |
| Frescor MAWS55 | Idade do timestamp mais recente |
| Diario de ingestao | Resultado e contagens da ingestao mais recente |
| Tarefas agendadas | Configuracao, ultima execucao e evidencias disponiveis no Agendador |
| Logs operacionais | Estado da aquisicao e da geracao de alarmes |
| Espaco em disco | Percentual de espaco livre no volume consultado |
| Dashboard | Endpoint local explicitamente configurado; sem endpoint, o estado e desconhecido |

Os estados sao `OK`, `AVISO`, `CRITICO` e `DESCONHECIDO`. A agregacao prioriza `CRITICO`, depois `AVISO`, depois `DESCONHECIDO`; sem esses estados, o resultado e `OK`. Os codigos de saida sao 0 para `OK`, 1 para `AVISO` ou `DESCONHECIDO`, e 2 para `CRITICO`.

### Limites confirmados no codigo

- Frescor MAWS55: idade menor ou igual a 30 minutos = `OK`; acima de 30 e menor ou igual a 60 = `AVISO`; acima de 60 = `CRITICO`. Timestamp no futuro produz `AVISO`.
- Disco: espaco livre menor ou igual a 10% = `CRITICO`; acima de 10% e menor ou igual a 20% = `AVISO`; acima de 20% = `OK`.

Os dois conjuntos de limites sao configuraveis. O health check recusa configuracoes que nao respeitem a ordem dos limites.

## 3. Seguranca operacional

- O SQLite e aberto com URI `mode=ro`; a conexao tambem habilita e confirma `PRAGMA query_only=ON`.
- O health check nao cria banco, executa migracoes nem grava leituras ou alarmes. A migracao 011 nao foi criada nem autorizada.
- A verificacao automatica e `PRAGMA quick_check`; `integrity_check` completo nao e executado pelo health check.
- A consulta de tarefas e diagnostica; nenhuma tarefa foi iniciada, alterada, registrada ou removida.
- O health check nao executa aquisicao, nao gera alarmes e nao inicia nem encerra o dashboard.
- Endpoints externos nao sao consultados. Sem URL local configurada, nenhum pedido HTTP e feito.
- Nao foram excluidos logs nem alterados backups.

## 4. Testes automatizados — E.3.3

Foram registrados **82 testes aprovados**:

| Suite | Testes |
|---|---:|
| Health check | 29 |
| Banco de dados | 42 |
| Alarmes | 5 |
| CLI de alarmes | 6 |
| **Total** | **82** |

Os cenarios do health check usaram SQLite temporario e dependencias externas simuladas. A cobertura incluiu abertura somente leitura, bloqueio de escrita, schema, `quick_check`, limites de frescor, tarefas e logs ausentes, dashboard indisponivel, espaco em disco, JSON e codigos de saida. Os testes nao usaram o banco operacional.

Nao foram simuladas queda real de energia nem falha fisica de armazenamento. Os 82 testes nao foram repetidos durante a consolidacao documental E.3.5.

## 5. Validacao operacional — E.3.4-A

Foram executados:

```text
python -m app.healthcheck --json --skip-quick-check
python -m app.healthcheck --json
```

Ambas as saidas foram aceitas pelo parser JSON e retornaram codigo 1, correspondente ao estado geral `AVISO`.

| Verificacao | Resultado observado |
|---|---|
| SQLite/schema | `OK`; versao 10 |
| `quick_check` | `DESCONHECIDO` quando desativado; `OK` quando habilitado |
| Frescor MAWS55 | `OK`; idade entre 14,92 e 15,56 minutos |
| Ingestao mais recente | `OK`; 1 linha lida e 1 gravada |
| Historico de alarmes | `OK`; 116 registros |
| Tarefa MAWS55 | `OK`; ultima execucao observada as 10:12, resultado 0 |
| Tarefa de alarmes | `DESCONHECIDO` quanto a origem natural |
| Log de alarmes | `AVISO`; sem marcador de codigo de saida |
| Disco | `OK`; 53,36% livre |
| Dashboard | `DESCONHECIDO`; endpoint local nao configurado |

O banco operacional tinha 125.235.200 bytes. Seu tamanho e horario de modificacao permaneceram iguais entre os snapshots feitos antes e depois das execucoes do health check. A tarefa MAWS55 agendada executou as 10:12, antes do snapshot inicial, e a ultima gravacao observada foi as 10:13:10. Essa atividade natural nao foi iniciada pelo health check. Os valores acima sao snapshots e nao garantias permanentes.

Como o dashboard nao tinha endpoint confirmado, nenhuma requisicao HTTP foi feita e o Streamlit nao foi iniciado.

## 6. Investigacao da tarefa de alarmes — E.3.4-B

A tarefa `GeracaoAlarmesProjetoIC` estava habilitada e pronta, com gatilho diario as 00:30 e acao `gerar_alarmes.bat`. A ultima execucao observada ocorreu em 17/12/2026 as 08:16:17, com resultado da tarefa 0.

O historico do Agendador correlacionou, para a execucao examinada, o evento 100 (inicio), 200 (inicio da acao), 201 (fim da acao, codigo 0) e 102 (fim da tarefa), usando a mesma instancia. Nao foi encontrado evento 107 de gatilho agendado nem evento 110 de gatilho manual correlacionado a essa execucao na janela de historico examinada.

Conclusao:

- **Execucao concluida:** sim; o evento 201 registrou codigo 0.
- **Execucao natural comprovada:** nao.
- **Falha comprovada:** nao.

Um `LastTaskResult` igual a zero e a configuracao diaria nao demonstram, por si so, que a execucao foi disparada naturalmente pelo agendamento. A origem permanece indeterminada.

O log tinha 10 marcadores de inicio e 10 de termino, sem marcador identificavel de codigo de saida. O health check emite `AVISO`, mas a mensagem atual sugere ausencia de marcador de conclusao mesmo quando ha um marcador `Fim`; a lacuna observada e especificamente o codigo de saida. O evento 201 do Agendador fornece evidencia separada de codigo 0. Essa imprecisao da mensagem foi registrada para correcao posterior; a logica nao foi alterada nesta etapa.

A consulta ao historico foi somente leitura. Nao foi executada a geracao de alarmes e nenhum registro foi inserido pelo health check.

## 7. Limitacoes e pendencias

1. A execucao natural da tarefa de alarmes ainda nao foi comprovada; a janela de eventos retida pode limitar a atribuicao da origem.
2. O log de alarmes nao contem codigo de saida identificavel pelo health check, e a mensagem de aviso nao distingue precisamente essa ausencia de um marcador `Fim`.
3. Nao ha endpoint local confirmado para homologar a disponibilidade do dashboard.
4. Existem backups, mas sua automacao nao foi comprovada; politica de retencao e teste de restauracao continuam pendentes.
5. O health check e pontual, nao substitui monitoramento continuo e pode observar dados ou tarefas que mudam naturalmente durante a verificacao.
6. A validacao operacional nao simula falha fisica de armazenamento ou queda real de energia.
7. A Fase 12 nao esta operacionalmente homologada.

## 8. Criterios para homologacao futura

- Obter evidencia correlacionada de uma execucao disparada naturalmente pelo Agendador, sem iniciar a tarefa manualmente para produzir a evidencia.
- Corrigir ou completar a instrumentacao do log para que o codigo de saida seja identificavel e a mensagem diagnostica corresponda ao marcador ausente.
- Confirmar um endpoint local do dashboard e valida-lo sem iniciar ou encerrar o servico durante o diagnostico.
- Aprovar politica de backup e retencao e executar teste controlado de restauracao.
- Definir monitoramento continuo, alertas, responsaveis e procedimento de resposta.
- Manter as verificacoes do banco em modo somente leitura e revisar os limites com base em operacao observada antes de qualquer alteracao.

## 9. Resultado do Bloco E.3

E.3.1 concluiu a auditoria; E.3.2 implementou o diagnostico; E.3.3 aprovou 82 testes automatizados; E.3.4-A validou a execucao operacional com ressalvas; E.3.4-B investigou a tarefa de alarmes, sem comprovar a origem natural; E.3.5 consolida esta documentacao.

**Resultado geral:** health check implementado e validado em testes e em execucao pontual, com validacao operacional parcial. A homologacao completa permanece pendente dos criterios acima.
