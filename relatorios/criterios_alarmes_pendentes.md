# Critérios pendentes de alarmes e qualidade

**Análise:** snapshot operacional validado em modo somente leitura; análise PHB atualizada em 03/12/2026.
**Banco:** versão 10; `PRAGMA integrity_check=ok`.

## Objetivo

Este documento define o tratamento provisório dos eventos que ainda não possuem evidência suficiente para geração automática de alarmes.

Ausência de relatório, valor `NULL`, valor zero e falha do equipamento não são equivalentes. Esta análise não inseriu alarmes nem alterou o banco operacional. Os geradores existentes não foram modificados.

## 1. `modo_inferido`

- **Fonte:** `kstar_leitura`.
- **Cobertura observada:** 34.816 de 106.081 registros, ou **32,82%**.
- **Composição:** 29.845 registros com `modo_original=1` normalizados como `NORMAL`; 4.971 com `modo_original=0` normalizados como `STANDBY`.
- **Coerência observada:** no grupo inferido como `NORMAL`, potência média de 919 W e soma média dos três MPPTs de 935 W. No grupo `STANDBY`, potência média de 39 W e soma média dos MPPTs de 43 W. Há máximos de potência de 2.504 W e 1.411 W, respectivamente, que merecem interpretação no contexto da semântica do portal.
- **Significado:** o modo foi deduzido pelo normalizador, em vez de lido diretamente de um campo confiável.
- **Classificação atual:** indicador de qualidade.
- **Severidade automática:** nenhuma.
- **Decisão provisória:** não gerar alarme. Os valores inferidos não demonstram, por si só, falha operacional; as potências e entradas PV são coerentes em média, mas a semântica dos códigos numéricos ainda precisa de confirmação documental.
- **Critério futuro:** comparar a inferência com estado oficial do equipamento, manual ou documentação do portal. Avaliar estados diretamente lidos, como `FAULT`, separadamente; não os confundir com `modo_inferido`.

## 2. `offline_provavel`

- **Fonte:** ausência esperada de registros KSTAR.
- **Cobertura conhecida:** histórico manual até aproximadamente 30/10/2026.
- **Limitação:** a aquisição ainda depende de download manual.
- **Classificação atual:** código reservado, sem geração.
- **Severidade automática:** nenhuma.
- **Decisão provisória:** não inferir estado offline pela ausência de arquivos ou de linhas no banco.
- **Critério futuro:** exigir aquisição automática, frequência esperada definida, execução bem-sucedida da tarefa de aquisição, fonte acessível, tolerância temporal aprovada e distinção entre falha do equipamento, portal e comunicação.

## 3. `inversores_ativos_3`

- **Fonte:** `phb_leitura.inversores_ativos`.
- **Contagem previamente informada:** 8.516 linhas.
- **Contagem reproduzida no banco operacional em 02/12/2026:** **10.334 linhas** com `inversores_ativos=3`, em 71.018 registros PHB. `COUNT(*)`, `COUNT(DISTINCT ts_utc)`, o filtro `ts_local >= '2025-01-01 00:00:00'` e o filtro `potencia_w IS NOT NULL` retornaram cada um 10.334; o período foi de `2025-01-01 05:30:00` a `2026-10-31 17:00:00`. Portanto, neste snapshot, o resultado não é explicado por duplicidade de timestamp, período anterior a 2025 ou potência nula. O Git contém 8.516 apenas como pendência histórica no Plano Mestre; não foi localizada a consulta/filtro que produziu esse número. A diferença permanece sem explicação: 10.334 é uma reprodução do snapshot e dos filtros acima, não uma substituição definitiva da contagem histórica de 8.516.
- **Distribuição do campo não nulo:** 0: 783; 1: 266; 2: 432; 3: 10.334; 4: 21.759. Outros **37.444** registros têm o campo `NULL`; `NULL` não foi tratado como zero.
- **Período com valor 3:** de 01/01/2025 a 31/10/2026. Ocorreu em 526 dos 661 dias que tinham algum valor não nulo; em 4 desses dias, todas as linhas observadas tinham valor 3.
- **Distribuição intradiária:** as ocorrências aparecem entre 04h e 18h, concentradas durante o período diurno, não apenas na primeira ou última leitura do dia.
- **Potência:** mediana de 29,25 kW, P90 de 68,90 kW e máximo de 101,999 kW. Para registros com valor 4, mediana de 41,53 kW, P90 de 93,04 kW e máximo de 115,053 kW.
- **Correntes:** nas 10.334 linhas com valor 3, as três correntes AC estavam presentes e positivas.
- **Hipóteses:** INV04 desligado, perda parcial de comunicação, configuração normal ou limitação/semântica do relatório.
- **Classificação atual:** indicador para investigação.
- **Severidade automática:** nenhuma.
- **Decisão provisória:** não gerar alarme. O valor 3 aparece em potência significativa e com corrente nas três fases; isso não identifica qual inversor está ativo nem comprova falha física. A contagem de 8.516 contra 10.334 também requer reconciliação da consulta ou do snapshot usado anteriormente.
- **Critério futuro:** confirmar a semântica do campo, relacionar cada valor a potência, corrente, horário e estado físico dos inversores e reconciliar a diferença de contagem antes de definir qualquer regra.

## 4. `energia_diverge_da_potencia`

- **Fonte:** `phb_leitura`.
- **Escopo:** análise somente leitura dos dados PHB com `ts_local >= '2025-05-20 00:00:00'`, executada em 03/12/2026.

### Resultado quantitativo da análise PHB

Foram encontrados:

- 26.795 registros com potência e energia;
- 26.268 intervalos comparáveis;
- todos os intervalos comparáveis com 15 minutos;
- mediana do erro absoluto de **0,49 kWh**;
- P90 do erro absoluto de **1,74 kWh**.

A comparação da energia registrada com a integral trapezoidal da potência no intervalo seguinte e no intervalo anterior produziu resultados semelhantes (medianas de 0,492 kWh e 0,491 kWh; P90 de 1,742 kWh em ambos os alinhamentos).

Os 93 registros de qualidade já marcados concentram-se em 29 e 30/06/2025 (46 e 47 registros). Nas somas dos intervalos comparáveis capturados nesses dois dias, a diferença entre energia observada e energia estimada pela integração da potência foi de aproximadamente **79,7%** em cada dia. Essas somas usam os intervalos comparáveis disponíveis, não representam a produção diária completa.

Nos outros 525 dias com intervalos comparáveis, a diferença diária absoluta teve mediana de **0,03%** e P95 de **0,61%**. Para referência, o P95 incluindo todos os 527 dias é 0,62%; a diferença decorre da exclusão dos dois dias anômalos ao calcular “nos demais dias”.

### Decisão

Os resultados sustentam manter as marcações e os dois alarmes PHB existentes, referentes a 29 e 30/06/2025. Não será criado um novo limiar automático neste momento.

A semântica temporal de `energia_intervalo_kwh` ainda precisa ser confirmada: o valor pode representar o intervalo anterior, o seguinte ou uma janela calculada internamente pelo portal. Nenhum percentual fixo será adotado sem essa confirmação.

- **Classificação atual:** aviso validado para os casos existentes.
- **Limitações:** potência instantânea versus média, arredondamento, limites de intervalo e granularidade do portal podem produzir diferenças. A análise não define por si só uma tolerância operacional.
- **Critério futuro:** confirmar a semântica e o alinhamento temporal do portal antes de ampliar automaticamente a marcação ou propor uma regra reproduzível.

## 5. Decisões consolidadas

| Código | Estado | Decisão |
|---|---|---|
| `modo_inferido` | Indicador de qualidade | Não gera alarme; confirmar a semântica do portal e avaliar separadamente estados lidos diretamente. |
| `offline_provavel` | Reservado | Não gerar enquanto a aquisição KSTAR for manual e a frequência esperada não estiver definida. |
| `inversores_ativos_3` | Em investigação | Não gera alarme sem confirmação da semântica; reconciliar 8.516 versus 10.334 linhas. |
| `energia_diverge_da_potencia` | Aviso existente | Preservar as marcações atuais; nenhum novo limiar até validar alinhamento e distribuição. |

## Método, escopo e reavaliação

As consultas foram executadas contra uma conexão SQLite `mode=ro`. A análise PHB usou a regra do trapézio, comparando alinhamentos anterior e seguinte em intervalos de 15 minutos, sem alterar os dados de origem. O script reprodutível ficou fora do repositório, em `C:\dev\analise_energia_phb_pos_2025-05-20.py`.

Não houve geração de alarmes nesta etapa. Não foram alterados `app/alarmes.py`, `phb_leitura`, `kstar_leitura` ou `meteorologia_15min`.

Reavaliar as decisões quando houver documentação oficial do portal/inversores, aquisição automática KSTAR com frequência conhecida, confirmação física do estado dos inversores e validação da janela temporal da energia PHB.
