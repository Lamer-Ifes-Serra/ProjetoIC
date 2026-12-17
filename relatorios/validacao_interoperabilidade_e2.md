# Validação de interoperabilidade — Bloco E.2

**Projeto:** ProjetoIC — IFES Campus Serra
**Data:** 17/12/2026
**Estado:** validação técnica documental concluída em ambiente isolado; interoperabilidade operacional não homologada.

## Objetivo e escopo

Consolidar a auditoria da arquitetura de ingestão e os resultados de validação controlada realizados no Bloco E.2:

- E.2.1 — auditoria de contratos, adaptadores, persistência e testes;
- E.2.2 — fluxo CSV PHB/KSTAR até persistência SQLite temporária;
- E.2.3-A — reexecução, rollback, reabertura e interrupção de processo;
- E.2.3-B — política futura de proveniência e limitações de auditoria;
- E.2.4 — registro documental dos resultados e atualização do Plano Mestre.

Nenhuma etapa do E.2 alterou código de produção, o banco operacional, o schema operacional ou migrações. Os schemas de teste existiram apenas em bancos temporários. Não houve comunicação física com inversores. A migração 011 não foi criada nem autorizada.

## Ambiente e evidências

Os cenários ponta a ponta e de recuperação utilizaram CSVs sintéticos em diretórios temporários, SQLite em memória ou arquivo temporário e subprocesso isolado. O banco operacional `dados/leituras.db`, `conectar_ou_criar`, scripts de aquisição e migrações não foram usados nesses testes.

Os resultados abaixo consolidam a inspeção e as saídas registradas nas etapas E.2.1–E.2.3. Não foram executados novos testes para produzir este relatório.

## Arquitetura existente — E.2.1

| Componente | Implementação observada | Classificação |
|---|---|---|
| Cadastro lógico de ativos | Documentado em [`cadastro_logico_ativos.md`](./cadastro_logico_ativos.md); não há validação do ID contra cadastro em runtime | Documentado |
| Contrato comum | [`contrato_comum_ingestao.txt`](./contrato_comum_ingestao.txt) e modelos em [`modelos.py`](../app/fontes/modelos.py) | Parcialmente implementado |
| Adaptadores PHB/KSTAR | [`arquivos.py`](../app/fontes/arquivos.py) lê CSVs normalizados e produz `RegistroNormalizado` | Implementado e testado com fixtures |
| Fontes físicas PHB/KSTAR | [`phb.py`](../app/fontes/phb.py) e [`kstar.py`](../app/fontes/kstar.py) mantêm aquisição por protocolo indisponível | Bloqueado |
| Fonte simulada | [`simulada.py`](../app/fontes/simulada.py) marca explicitamente dados sintéticos | Simulado e testado |
| Persistência normalizada | [`persistencia.py`](../app/fontes/persistencia.py), com conexão recebida explicitamente e schema próprio | Protótipo testado em SQLite temporário |
| MAWS55 | Pipeline independente em `pipeline/aquisicao`; ainda não produz registros para o contrato comum | Operacional no pipeline legado; integração comum pendente |
| Migrações | Migrações versionadas de 001 a 010 | Migração 011 não criada |

O fluxo normalizado PHB/KSTAR existe entre arquivos CSV, adaptadores e repositório, e foi exercitado em testes isolados. Isso não constitui uma integração operacional unificada: MAWS55 permanece no pipeline legado, os protocolos físicos PHB/KSTAR não estão implementados e a persistência genérica não está ativada no banco operacional.

## Resultados E.2.2 — ponta a ponta

Foram executados os seguintes comandos:

```text
python -m unittest discover -s testes -p 'test_fontes_*.py'
Ran 65 tests — OK

python -m unittest discover -s testes -p 'test_persistencia_fontes.py'
Ran 28 tests — OK
```

Total: **93 testes aprovados**. A primeira execução durou 0,479 s e a segunda, 0,301 s, conforme a saída dos respectivos runners.

Na validação com fixtures sintéticas e SQLite em memória:

| Fonte | Identificador | Normalizados | Primeira persistência | Reexecução |
|---|---|---:|---|---|
| PHB | `usina-phb` | 1 | 1 inserido | 1 duplicata; sem nova inserção |
| KSTAR | `kstar-inv01` | 2 | 2 inseridos | 2 duplicatas; sem nova inserção |

Também foram confirmados consulta posterior dos registros, detecção de conflito sob a mesma chave natural sem sobrescrever o valor existente e rollback estrito do lote conflitante. A conexão usada foi exclusivamente `sqlite3.connect(":memory:")`.

## Resultados E.2.3-A — recuperação e reexecução

Os **28 testes de persistência** foram executados novamente; todos passaram (0,219 s). Cenários adicionais foram executados em conexões temporárias:

- **Reexecução integral:** 2 registros iniciais; a repetição contou 2 duplicatas.
- **Lote ampliado:** inseriu apenas o registro novo e reconheceu os 2 anteriores como duplicatas.
- **Conflito:** detectado e auditado sem substituir o valor previamente persistido.
- **Falha SQLite controlada:** o lote foi revertido integralmente; não restou inserção parcial e a execução foi auditada como `falhou`.
- **Reabertura de arquivo temporário:** os 2 registros e as execuções concluídas foram preservados; a repetição não duplicou os dados; `PRAGMA integrity_check` retornou `ok`.
- **Encerramento abrupto:** um subprocesso isolado encerrou durante uma inserção não confirmada. Após reabrir o arquivo temporário, a integridade retornou `ok`, sem registros nem auditoria parciais. A reexecução posterior inseriu o registro e a integridade permaneceu `ok`.

O cenário abrupto comprova recuperação de transação SQLite não confirmada após encerramento do processo. **Não** comprova resistência a defeito físico de armazenamento ou queda real de energia. Como o processo terminou antes de concluir a transação, não houve registro de auditoria para aquela execução interrompida.

## Política de proveniência — E.2.3-B

### Estado observado

- Registros normalizados já persistem fonte, equipamento, timestamp, variável, canal, qualidade, `arquivo_origem`, `linha_origem`, `origem_transacao`, `ingerido_em_utc` e metadados JSON.
- O adaptador calcula SHA-256 e o expõe nos metadados do resultado da leitura, mas não o propaga aos registros persistidos.
- `execucao_id` é armazenado em `execucoes_ingestao`, sem associação direta a cada registro.
- Não há campo dedicado para caminho absoluto. A origem textual do CSV pode vir da coluna `arquivo`; portanto, a implementação futura deverá normalizar o nome lógico e não persistir caminho absoluto como identidade.
- A idempotência não considera diferenças de proveniência como conflito. Reimportações idênticas não substituem a proveniência do registro canônico nem conservam todas as origens.

### Política aprovada para implementação futura — alternativa A

1. Preservar SHA-256 do CSV nos metadados de cada registro.
2. Validar o digest como 64 caracteres hexadecimais minúsculos.
3. Preservar nome lógico do arquivo e número da linha, sem caminho absoluto como identidade científica.
4. Associar o identificador da execução futuramente.
5. Manter a origem, o equipamento, timestamp, variável, canal, qualidade e metadados científicos.
6. Adiar a retenção de todas as origens de leituras repetidas.

Esta política foi aprovada como orientação, **mas ainda não foi implementada**. O uso de `metadados_json` existente é compatível com a abordagem e não exige, por si só, uma migração. A alternativa B — associação persistente entre execuções, arquivos e registros para manter histórico completo de origens — fica reservada para uma necessidade confirmada. A migração 011 continua bloqueada.

### Auditoria após interrupção

Falhas controladas permitem rollback e uma tentativa de auditoria em transação separada (`falhou` ou `revertida`). Em encerramento abrupto, a linha `iniciada` e os dados ainda não confirmados podem desaparecer juntos. O comportamento atual depende de rollback transacional e reexecução idempotente; não foi aprovado implementar um estado novo, como `interrompida`.

## Limitações e riscos conhecidos

- O contrato e a persistência comum são apenas parcialmente integrados; não há fluxo operacional completo de todas as fontes.
- A integração da MAWS55 ao contrato comum permanece pendente e não é requisito desta validação.
- PHB e KSTAR não têm aquisição física implementada; comunicação continua bloqueada por requisitos técnicos, confirmação física e autorização.
- Os identificadores de equipamento ainda não são validados em runtime contra o cadastro documental.
- Unidades, semântica temporal, granularidade e proveniência dependem de confirmação por fonte.
- SHA-256 não acompanha atualmente cada leitura no SQLite; ID de execução e registro não estão ligados.
- Reimportações idempotentes mantêm uma origem canônica; não preservam o histórico de todas as fontes da mesma leitura.
- Interrupção abrupta pode não deixar registro de execução; falhas físicas de armazenamento não foram testadas.
- O protótipo SQLite não possui proteção automática contra receber uma conexão do banco operacional. Seu uso em produção exige decisão, controles, plano operacional e autorização próprios.

## Critérios para futuras integrações

Antes de qualquer integração operacional, exigir:

- identificação física e `equipamento_id` validado contra inventário aprovado;
- documentação oficial de protocolo, unidades, canais, granularidade e semântica temporal;
- autorização explícita e adaptador somente leitura;
- proveniência implementada e testes de idempotência, conflito e reabertura;
- conexão e destino de persistência aprovados separadamente, sem apontar o protótipo ao banco operacional por conveniência;
- decisão de schema e migração aprovada antes de qualquer alteração estrutural.

## Estado e próximos passos

**Bloco E.2:** validação documental e técnica controlada concluída.

**Fase 11:** interoperabilidade parcial validada em ambiente isolado; **não homologada operacionalmente**.

Permanecem pendentes: integração futura da MAWS55 ao contrato comum, aquisição física PHB/KSTAR, validação em runtime dos IDs, implementação da política de proveniência e integração de produção. Nenhuma dessas pendências autoriza comunicação física ou uso da persistência normalizada no banco operacional.

Este relatório registra resultados de teste e decisões de política; não altera código, banco, schema ou migrações. Para o estado geral do projeto, consultar o [Plano Mestre](./plano_mestre_pos_carga.md).
