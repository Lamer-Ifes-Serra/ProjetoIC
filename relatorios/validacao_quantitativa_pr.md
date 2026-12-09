# Validacao quantitativa da metodologia de Performance Ratio

**Etapa:** C.3 — analise somente leitura
**Escopo:** disponibilidade, pareamento temporal e sensibilidade; nao substitui
nem recalcula o indicador legado.
**Relacao:** esta validacao complementa
[`especificacao_metodologia_pr.md`](./especificacao_metodologia_pr.md), sem
alterar suas decisoes ou pendencias.

## Resumo executivo

- Desde 20/05/2025, `phb_leitura` tem 26.795 registros; todos possuem energia
  nao nula e nao negativa. Noventa e tres estao marcados
  `energia_diverge_da_potencia` e foram excluidos da disponibilidade-base,
  restando 26.702.
- 26.677 timestamps PHB coincidem exatamente com
  `meteorologia_15min.timestamp_15min`. Excluir a flag de divergencia deixa
  26.584 intervalos com energia valida e meteorologia pareada; 118 intervalos
  PHB validos nao encontram uma linha meteorologica. Aplicar `floor("15min")`
  nao recupera nenhum deles.
- Os campos medidos `ghi_lppyra02_w_m2` e `ghi_lpnet14_w_m2` estao completos e
  sem flags invalidantes nas linhas meteorologicas existentes. Isso nao
  significa cobertura temporal completa: no periodo de sobreposicao PHB-
  meteorologia faltam 158 dos 50.688 slots civis esperados.
- No denominador exploratorio formado pela uniao dos slots em que ao menos um
  sensor ultrapassa o corte, a estrategia de media resulta em 83,939% de
  pareamento com corte de 0 W/m², 98,505% com 20 W/m² e 98,420% com 50 W/m².
  Esses percentuais nao sao a cobertura solar normativa definida na C.2:
  dependem de irradiancia observada e nao contam slots solares em que ambos os
  sensores estejam ausentes.
- Os sensores tem correlacao alta, mas apresentam diferenca sistematica por
  hora. Os dados nao demonstram equivalencia metrologica nem justificam
  escolher um sensor ou combinar os dois.
- E possivel produzir um numero exploratorio `PR_GHI_experimental` sob
  hipoteses explicitas, mas esta etapa nao o calculou. A semantica temporal da
  energia, a potencia instalada e a adequacao/calibracao dos sensores ainda
  nao foram confirmadas; GHI tambem nao e POA.

## Fonte e reproducao

O banco `dados/leituras.db` foi consultado em `mode=ro`, com
`PRAGMA query_only=ON`. O worktree estava limpo antes da criacao desta branch.
Contagens do banco antes e depois da analise permaneceram em 71.018 linhas
`phb_leitura` e 123.912 linhas `meteorologia_15min`.

O schema confirmou:

| Tabela | Timestamp usado | Campo de energia/irradiancia |
|---|---|---|
| `phb_leitura` | `ts_local` (pareado no horario civil local) | `energia_intervalo_kwh` |
| `meteorologia_15min` | `timestamp_15min` (horario local UTC-3) | `ghi_lppyra02_w_m2`, `ghi_lpnet14_w_m2`, em W/m² |

O relatorio do catalogo descreve os dois campos como radiacao global. A
analise nao os presume POA nem presume equivalencia de instalacao ou
calibracao.

Script analitico, mantido fora do Git conforme o procedimento da C.3:
`C:\dev\analise_cobertura_pr_c3.py`. Saida reproduzivel:
`C:\dev\analise_cobertura_pr_c3_saida.txt`. Executar com:

```powershell
& "C:\Users\katin\AppData\Local\Programs\Python\Python314\python.exe" `
  -X utf8 `
  "C:\dev\analise_cobertura_pr_c3.py"
```

O script rejeita colunas ausentes, timestamps duplicados e baldes PHB
ambiguos; nao usa `nearest`, nao grava no banco e nao calcula PR.

### Regras aplicadas

- Energia PHB candidata: nao nula, nao negativa e sem
  `energia_diverge_da_potencia`.
- Irradiancia candidata: valor finito, nao negativo e flag do campo igual a
  zero. Todas as flags observadas eram zero.
- Pareamento inicial: `phb_leitura.ts_local` com
  `meteorologia_15min.timestamp_15min`; comparacao adicional com floor de 15
  minutos.
- Para cobertura diaria, foram excluidas as datas de borda PHB parcialmente
  observadas: 20/05/2025 e 31/10/2026. A janela foi 21/05/2025 a 30/10/2026.
- O denominador solar exploratorio por corte e a uniao dos timestamps com
  valor acima do corte em pelo menos um sensor. A energia so conta no
  numerador quando esta valida, pareada e o sensor/estrategia avaliado tambem
  supera o corte.
- Os limites de 95% e 80% sao os criterios operacionais provisórios da C.2;
  aqui servem somente para classificar essa cobertura proxy, nao para atestar
  validade cientifica ou conformidade IEC.

## Resultados

### Energia PHB e pareamento

| Ano | Registros PHB | Energia nao nula | Excluidos por divergencia | Energia valida | Timestamps exatos em meteo | Energia valida pareada |
|---:|---:|---:|---:|---:|---:|---:|
| 2025 | 11.403 | 11.403 | 93 | 11.310 | 11.322 | 11.229 |
| 2026 | 15.392 | 15.392 | 0 | 15.392 | 15.355 | 15.355 |
| **Total** | **26.795** | **26.795** | **93** | **26.702** | **26.677** | **26.584** |

Taxa de pareamento valido da energia PHB:
`26.584 / 26.702 = 99,56%`.

Nao foram encontrados valores nulos ou negativos de energia neste recorte.
Todos os 93 registros com divergencia tinham timestamp meteorologico exato e
foram excluidos da contagem de energia valida. Os 118 registros validos sem
correspondencia meteorologica exata distribuem-se principalmente em
21/05/2025 (48) e 20/05/2025 (33); os restantes sao lacunas pontuais, com dois
em 16/07/2026. A lista detalhada esta na saida do script.

Todos os timestamps PHB e meteorologicos observados estao na grade de 15
minutos, sem duplicatas. O pareamento exato e o pareamento por floor produzem
os mesmos 26.677 matches e as mesmas metricas. A diferenca de 118 nao e
corrigida pelo floor; e ausencia de timestamp na tabela meteorologica, nao
desalinhamento que justifique tolerancia.

O timestamp coincidente nao prova que a energia representa o mesmo intervalo
civil da irradiancia. Continua pendente saber se
`energia_intervalo_kwh` representa o intervalo anterior, seguinte ou outra
janela, e se o timestamp meteorologico marca inicio, fim ou centro.

### Completude dos sensores

Nas 52.056 linhas meteorologicas existentes:

| Sensor | Valores nulos | Negativos | Flags nao-zero/NULL | Zeros | Minimo–maximo |
|---|---:|---:|---:|---:|---:|
| LPPYRA02 | 0 | 0 | 0 | 25.680 | 0–1.424 W/m² |
| LPNET14 | 0 | 0 | 0 | 20.247 | 0–1.462 W/m² |

Logo, 100% das linhas armazenadas tem valor aprovado por essas regras
operacionais. Essa proporcao nao detecta timestamps ausentes. Para tornar a
lacuna visivel, a grade civil completa foi usada apenas como diagnostico:

| Periodo | Slots civis esperados | Linhas presentes/leituras validas | Cobertura civil |
|---|---:|---:|---:|
| 2025, no periodo de sobreposicao | 21.600 | 21.515 | 99,606% |
| 2026, no periodo de sobreposicao | 29.088 | 29.015 | 99,749% |
| **Sobreposicao PHB-meteorologia** | **50.688** | **50.530** | **99,688%** |

Na sobreposicao, 456 dias tinham 96 linhas meteorologicas, 72 tinham pelo
menos um slot civil ausente e nenhum dia estava totalmente sem linhas. Os 158
slots civis ausentes nao devem ser tratados automaticamente como diurnos ou
noturnos: faltam coordenadas/posicao solar para construir o denominador solar
independente da leitura.

Como contexto, a tabela meteorologica estende-se ate 09/12/2026, depois do
ultimo registro PHB em 31/10/2026. Entre as datas internas completas da tabela
meteorologica (21/05/2025–08/12/2026), ha 2.422 slots civis ausentes em 567
dias, incluindo 11 datas sem qualquer linha:
14, 15, 20, 21, 22, 28 e 29/11/2026; 05, 06, 07 e 08/12/2026. Essas datas
posteriores ao fim da PHB nao entraram na cobertura diaria PHB-meteorologia.

### Cobertura diaria e cortes

As contagens abaixo consideram somente os 528 dias entre 21/05/2025 e
30/10/2026. “Slots solares observados” e o denominador proxy: slots em que
LPPYRA02 ou LPNET14 excedeu o corte. Dias sem leitura acima do corte nao entram
na classificacao; ha 528 dias com algum valor acima de 0 W/m² e 527 dias com
valor acima de 20 ou 50 W/m².

| Corte | Estrategia | Slots solares observados | Slots pareados validos | Cobertura ponderada | Dias >=95% | Dias 80–<95% | Dias <80% |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0 W/m² | LPPYRA02 | 30.696 | 25.041 | 81,577% | 116 | 218 | 194 |
| 0 W/m² | LPNET14 | 30.696 | 25.752 | 83,894% | 156 | 205 | 167 |
| 0 W/m² | Media | 30.696 | 25.766 | 83,939% | 158 | 204 | 166 |
| 20 W/m² | LPPYRA02 | 23.284 | 22.904 | 98,368% | 520 | 1 | 6 |
| 20 W/m² | LPNET14 | 23.284 | 22.927 | 98,467% | 519 | 2 | 6 |
| 20 W/m² | Media | 23.284 | 22.936 | 98,505% | 520 | 1 | 6 |
| 50 W/m² | LPPYRA02 | 21.519 | 21.146 | 98,267% | 515 | 6 | 6 |
| 50 W/m² | LPNET14 | 21.519 | 21.169 | 98,374% | 519 | 2 | 6 |
| 50 W/m² | Media | 21.519 | 21.179 | 98,420% | 518 | 3 | 6 |

Ao elevar o corte de 20 para 50 W/m², o denominador da media diminui em 1.765
intervalos e os pareamentos validos diminuem em 1.757; a cobertura ponderada
muda de 98,505% para 98,420%. Incluir todos os intervalos acima de zero reduz
a cobertura proxy para 83,939%, evidenciando a sensibilidade aos intervalos de
irradiancia baixa.

Com o corte de 20 W/m², dos 527 dias classificaveis pela irradiancia
observada, 520 (98,67%) atingem 95%, um (0,19%) fica entre 80% e 95%, e seis
(1,14%) ficam abaixo de 80%. Esses percentuais descrevem a classificacao da
proxy observada, nao uma aprovacao de dias segundo a grade solar esperada.

Uma verificacao diagnostica adicional encontrou 158 lacunas civis no periodo
de sobreposicao. Somente lacunas de um unico slot, imediatamente cercadas por
leituras solares, foram acrescentadas ao denominador: 46 slots no corte de
0 W/m² e quatro em cada corte de 20/50 W/m². Para a media, isso altera os
percentuais de 81,577% para 81,455%, de 98,505% para 98,488% e de 98,420%
para 98,402%, respectivamente. Esse teste nao identifica sequencias maiores
de lacunas nem prova a natureza solar dos slots ausentes; e apenas um limite
diagnostico parcial.

### Comparacao dos sensores e estrategias

Considerando o recorte meteorologico completo (20/05/2025–09/12/2026), que
inclui datas posteriores ao fim da PHB, os pares com ambos os sensores validos
e irradiancia media de pelo menos 50 W/m²:

| Ano | Pares | Viés medio A-B | MAE | P95 da diferenca absoluta | Mediana da diferenca relativa | Correlacao |
|---:|---:|---:|---:|---:|---:|---:|
| 2025 | 9.200 | +5,42 W/m² | 29,36 W/m² | 105 W/m² | 4,30% | 0,98904 |
| 2026 | 13.017 | +4,38 W/m² | 30,56 W/m² | 103 W/m² | 4,64% | 0,98822 |

Nesse recorte dos sensores, 566 de 22.217 pares (2,55%) diferem mais de 20%,
usando a media absoluta dos dois sensores como denominador. 1.270 pares
(5,72%) diferem mais de 100 W/m². O viés tambem depende da hora: A-B e
-24,38 W/m² as 09h, +42,93 W/m² as 12h e +47,03 W/m² as 13h. A correlacao
alta nao elimina essa diferenca sistematica nem demonstra equivalencia
metrologica.

Como as duas variaveis estao presentes e aprovadas em todas as linhas
meteorologicas armazenadas, fallback para um sensor quando o outro esta
ausente produz exatamente os mesmos resultados que usar o sensor preferido.
A media muda pouco os pareamentos acima de 20/50 W/m²: em relacao a LPPYRA02,
acrescenta 32 e 33 intervalos; em relacao a LPNET14, acrescenta 9 e 10.
Nenhuma estrategia e escolhida nesta C.3.

## Matriz final de decisoes da C.3

| Questao | Resultado | Decisao para a proxima etapa |
|---|---|---|
| Energia PHB | 26.702 registros validos candidatos; 93 divergentes excluidos | Usar como candidata ao PR experimental, apos confirmar a semantica do intervalo |
| Pareamento exato | 26.584 pares validos | Adotar pareamento exato na primeira implementacao experimental |
| `floor("15min")` | Nao recupera pares | Nao utilizar |
| Tolerancia temporal | Sem ganho observado | Nao utilizar tolerancia arbitraria nem `nearest` |
| Corte de 20 W/m² | 98,505% de cobertura observada; 520 de 527 dias >=95% | Levar a C.4 como opcao principal de teste, nao como limite definitivo |
| Corte de 50 W/m² | 98,420% de cobertura observada | Manter como analise de sensibilidade |
| Cobertura de 95% | 520/527 dias no corte de 20 W/m² | Avaliar como regra experimental, nao como norma definitiva |
| Slots civis ausentes | 158 na sobreposicao | Criar denominador solar independente da irradiancia medida |
| Media dos sensores | Alta cobertura proxy; diferencas por hora permanecem | Manter apenas como estrategia exploratoria |
| Sensor de referencia | Nenhum comprovado como equivalente ou POA | Nao definir sensor oficial sem documentacao de instalacao e metrologia |
| PR final | Nenhum valor calculado | Permanece pendente |

## Conclusao

A base possui cobertura elevada e pareamento temporal suficiente para uma
implementacao experimental controlada.

Entretanto, os percentuais de cobertura desta analise usam intervalos com
irradiancia observada como denominador. Eles nao representam cobertura solar
independente, pois linhas meteorologicas inteiramente ausentes nao entram no
conjunto observado.

A primeira implementacao devera:

- construir uma grade temporal independente;
- definir a janela solar por posicao solar ou metodologia equivalente;
- manter pareamento temporal exato;
- exibir cobertura e estado de validade;
- testar separadamente os cortes de 20 e 50 W/m²;
- preservar a identidade de cada sensor;
- nao adotar media ou fallback como fonte oficial sem validacao metrologica.

Nenhum PR foi calculado nesta etapa. A semantica temporal da energia,
identificacao POA/GHI e calibracao dos sensores, e potencia DC instalada
continuam pendentes. Nenhum calculo do dashboard, banco, teste ou indicador
legado foi alterado.

## Proximas confirmacoes antes da C.4

- Confirmar, com documentacao da fonte, a janela temporal representada por
  `energia_intervalo_kwh` e o significado de `timestamp_15min`.
- Obter coordenadas, geometria e instalacao dos sensores para definir os slots
  solares esperados sem depender de GHI medido.
- Obter calibracao, orientacao e identificacao GHI/POA de cada sensor.
- Confirmar potencia DC nominal e sua documentacao.
- Depois dessas evidencias, decidir se e como calcular `PR_GHI_experimental`
  em paralelo, sem substituir o indicador legado.

## Escopo nao executado

- Nenhum valor de PR foi calculado.
- Nenhum sensor, corte ou potencia instalada foi adotado como decisao final.
- Nenhuma transposicao GHI-POA foi feita; `pvlib` nao foi instalado.
- Nenhuma consulta da aplicacao, dashboard, teste, CSV ou banco foi alterado.
