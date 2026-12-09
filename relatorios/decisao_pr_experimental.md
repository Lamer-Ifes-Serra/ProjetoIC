# Decisão da metodologia experimental de Performance Ratio

**Etapa:** C.4 — decisão metodológica documental

**Nome da metodologia:** `PR_GHI_experimental_v1`

**Status:** experimental; para análise científica e validação interna
**Escopo:** estabelecer o contrato da futura implementação sem calcular PR nesta etapa.

Esta metodologia não é `PR_oficial`, não declara conformidade com a IEC e não
substitui o indicador legado. O PR legado e o resultado experimental deverão
coexistir até uma validação posterior. A implementação está prevista para a
C.5, em módulo e consultas separados, com testes unitários e sem integração
imediata ao dashboard.

## Contexto

A C.3 encontrou 26.702 registros PHB candidatos após excluir 93 registros com
`energia_diverge_da_potencia`. Desses, 26.584 têm timestamp meteorológico
exatamente correspondente; 118 não têm linha meteorológica correspondente.
Parear por `floor("15min")` não recuperou pares adicionais.

Para a análise de cobertura exploratória da C.3, a união dos slots em que pelo
menos um dos sensores ultrapassou o corte foi usada como denominador observado.
Com a estratégia de média, os valores de referência foram:

| Corte | Slots observados | Slots pareados válidos | Cobertura observada |
|---|---:|---:|---:|
| 20 W/m² | 23.284 | 22.936 | 98,505% |
| 50 W/m² | 21.519 | 21.179 | 98,420% |

Com 20 W/m², 520 de 527 dias classificáveis atingiram 95%, um ficou entre
80% e 95% e seis ficaram abaixo de 80%.

Esses valores são referências da análise exploratória, não garantias para cada
combinação de sensor, corte ou potência da V1. A cobertura observada não
representa a cobertura solar real: slots sem qualquer linha meteorológica não
entram no denominador observado.

## Escopo da versão 1

A V1 produzirá resultados experimentais paralelos a partir de energia PHB e
GHI, sem afirmar que GHI equivale a POA. O nome da metodologia permanece
`PR_GHI_experimental_v1`; cada resultado identifica separadamente sensor,
corte e potência.

Nomes descritivos dos resultados:

| Sensor/estratégia | Resultados por corte |
|---|---|
| `LPPYRA02` | `PR_GHI_LPPYRA02_20`, `PR_GHI_LPPYRA02_50` |
| `LPNET14` | `PR_GHI_LPNET14_20`, `PR_GHI_LPNET14_50` |
| `MEDIA_SENSORES` — opcional | `PR_GHI_MEDIA_SENSORES_20`, `PR_GHI_MEDIA_SENSORES_50` |

Os nomes acima identificam cenários, não sensores oficiais. A média é apenas
uma proxy exploratória e não será usada como fonte oficial.

Fora do escopo da V1:

- modificar, substituir ou recalcular o PR legado;
- alterar consultas existentes, o dashboard ou o banco;
- instalar ou usar `pvlib`;
- calcular ou publicar PR nesta C.4;
- escolher um sensor oficial ou tratar GHI como POA;
- preencher lacunas de energia ou irradiância;
- aplicar fallback, seleção automática de sensor ou média com apenas um sensor.

## Dados de entrada

| Uso | Tabela/campo | Regra |
|---|---|---|
| Timestamp PHB | `phb_leitura.ts_local` | Horário civil local usado no pareamento |
| Energia AC | `phb_leitura.energia_intervalo_kwh` | kWh por intervalo; não estimar por potência |
| Qualidade PHB | `phb_leitura.qualidade` | Excluir a ocorrência de `energia_diverge_da_potencia` |
| Timestamp meteorológico | `meteorologia_15min.timestamp_15min` | Horário civil local usado no pareamento |
| GHI | `ghi_lppyra02_w_m2`, `ghi_lpnet14_w_m2` | W/m²; manter a identidade de cada sensor |
| Qualidade GHI | `flag_ghi_lppyra02_w_m2`, `flag_ghi_lpnet14_w_m2` | Valor válido somente quando a flag correspondente é zero |

Os timestamps são comparados como horários civis locais, sem substituir o
pareamento por conversão para UTC, arredondamento ou aproximação. Valores de
irradiância são válidos para esta regra operacional quando finitos, não
negativos e acompanhados de flag igual a zero. Uma flag nula ou diferente de
zero invalida o valor do sensor naquele slot.

Para a estratégia `MEDIA_SENSORES`, ambos os sensores devem ser válidos no
mesmo slot. A média é a média aritmética dos dois valores. Se um deles estiver
ausente ou inválido, a média do slot fica inválida; não se usa o outro sensor
como substituto.

Se houver mais de um registro PHB para o mesmo `ts_local`, o slot é ambíguo:
todos os registros duplicados desse horário são excluídos e contabilizados
como inválidos. Não escolher arbitrariamente um deles. Erros de leitura,
timestamp ilegível ou schema incompatível devem ser reportados explicitamente,
não convertidos em ausência ou valor zero.

## Período válido

O início mínimo é `2025-05-20 00:00:00`, no horário civil local:

```text
ts_local >= 2025-05-20 00:00:00
```

O fim de cada consulta é exclusivo. Assim, uma consulta usa o intervalo
`[inicio, fim_exclusivo)`, ambos expressos no horário civil local. Para
agregação diária, mensal ou anual, incluem-se as datas civis completas cobertas
pelo período solicitado, respeitando o início mínimo. Não converter ausência
de energia ou datas anteriores ao início mínimo em zero.

Uma data de borda parcialmente coberta continua tendo 96 slots civis esperados.
Sua cobertura e estado refletem a incompletude; não a remover silenciosamente.
Por isso, a contagem exploratória de 520/527 dias da C.3, que excluiu dias
parciais de borda, não deve ser apresentada como contagem garantida da V1.

## Pareamento temporal

O pareamento é igualdade exata dos timestamps locais:

```text
phb_leitura.ts_local = meteorologia_15min.timestamp_15min
```

Não usar `nearest`, `floor`, `ceil` ou tolerância temporal na V1. Um registro
PHB sem timestamp meteorológico exato não entra no cálculo; continua visível
nas contagens de cobertura e ausência. A igualdade dos timestamps não comprova
que energia e meteorologia representam a mesma janela física. A semântica de
`energia_intervalo_kwh` e de `timestamp_15min` permanece uma limitação a
confirmar documentalmente.

## Sensores e irradiância

Calcular `LPPYRA02` e `LPNET14` em resultados independentes. Não alternar entre
eles quando um valor estiver ausente, inválido ou abaixo do corte. Não escolher
o sensor de maior correlação e não fundir as séries.

A estratégia opcional `MEDIA_SENSORES` só é calculável quando ambos os
sensores têm valores válidos no mesmo timestamp. Deve ser rotulada como
`proxy exploratória`, inclusive em consultas, exportações e relatórios.

Nenhum sensor foi validado metrologicamente como referência oficial. A
correlação entre séries não demonstra equivalência, e os dados da C.3 exibem
diferenças por horário. Identidade, valores e flags de cada sensor devem ser
preservados.

## Cortes de irradiância

Executar cenários separados:

| Cenário | Regra estrita |
|---|---|
| Principal | `GHI > 20 W/m²` |
| Sensibilidade | `GHI > 50 W/m²` |

Não combinar os resultados nem selecionar automaticamente o maior ou menor.
O corte é aplicado ao sensor ou estratégia do resultado para determinar quais
intervalos podem contribuir para energia e irradiação.

## Cobertura

### Grade civil independente

Construir, para cada data civil local do período, uma grade independente de
96 slots: `00:00`, `00:15`, ..., `23:45`. A grade existe mesmo que não haja
linha PHB ou meteorológica. Ela identifica ausência de linhas e não é uma
estimativa de janela solar.

Para cada dia e para o agregado:

- `intervalos_civis_esperados`: número de slots da grade; 96 por dia;
- `slots_phb_ausentes`: slots sem qualquer linha PHB;
- `slots_meteorologicos_ausentes`: slots sem qualquer linha meteorológica;
- `slots_civis_ausentes`: slots sem linha PHB **ou** sem linha meteorológica,
  contados uma única vez mesmo quando ambas faltam;
- `intervalos_phb_validos`: slots PHB únicos com energia não nula, não negativa
  e sem a flag de divergência;
- `intervalos_meteorologicos_validos`: slots com valor válido para o sensor ou
  estratégia em avaliação, sem aplicar o corte de irradiância;
- `intervalos_pareados_validos`: slots com energia PHB válida, timestamp
  meteorológico exato, irradiância válida para o resultado e irradiância acima
  do corte.

Valores inválidos não são slots ausentes: são linhas presentes, mas não
aprovadas para cálculo. A implementação deve manter suas contagens de
exclusão separadas das ausências.

### Percentuais de cobertura

`cobertura_civil_pct` mede completude de presença de linhas na grade civil:

```text
100 × (intervalos_civis_esperados − slots_civis_ausentes)
    / intervalos_civis_esperados
```

Ela não avalia validade energética, validade do sensor, corte ou janela solar.

`cobertura_observada_pct` preserva o denominador proxy da C.3. Para cada
período e corte, o denominador é a união dos slots em que pelo menos um dos
sensores LPPYRA02 ou LPNET14 tem valor válido acima do corte. O numerador é
`intervalos_pareados_validos` para o sensor ou estratégia específica do
resultado. Portanto, todos os resultados de sensor no mesmo período e corte
compartilham o denominador observado, mas podem ter numeradores diferentes.
Para `MEDIA_SENSORES`, o slot só entra no numerador quando os dois sensores
são válidos e a média excede o corte; não há fallback.

```text
cobertura_observada_pct =
    100 × intervalos_pareados_validos
        / slots com pelo menos um sensor válido acima do corte
```

Se o denominador observado for zero, a cobertura observada fica indisponível e
o status é `indisponivel`. A cobertura observada não é cobertura solar
independente: se não houver linha meteorológica, o slot não pode entrar nesse
denominador. Os 158 slots civis ausentes encontrados na C.3 demonstram essa
limitação.

A V1 deve retornar `cobertura_civil_pct` e `cobertura_observada_pct` com nomes
distintos. Não chamar nenhuma delas de `cobertura_solar_real_pct`. Uma versão
futura poderá calcular `cobertura_solar_esperada_pct` usando posição solar e
uma grade esperada independente.

### Estados de validade

Aplicar os limites à `cobertura_observada_pct` de cada resultado:

| Condição | `status` |
|---|---|
| Cobertura `>= 95%`, com denominador e resultado calculável | `valido_experimental` |
| Cobertura `>= 80%` e `< 95%`, com denominador e resultado calculável | `parcial` |
| Cobertura `< 80%`, denominador zero ou ausência de irradiação/resultado calculável | `indisponivel` |

Os limiares são regras operacionais experimentais, não limites normativos.
Aplicá-los separadamente a cada sensor, corte, potência e período. Para
agregados mensal e anual, calcular a cobertura sobre o período agregado e
classificar por esse percentual; não inferir o status mensal/anual pela média
dos status diários.

## Fórmula experimental

Para um sensor, corte e período definidos, somar somente os intervalos
pareados válidos:

```text
E_AC = Σ energia_intervalo_kwh
H_GHI = Σ (GHI_W_m2 × 0,25 h) / 1000
G_STC = 1 kW/m²

PR_GHI_experimental =
    E_AC / (P0 × H_GHI / G_STC)
```

Como `G_STC = 1 kW/m²`, numericamente:

```text
PR_GHI_experimental = E_AC_kWh / (P0_kWp × H_GHI_kWh_m2)
PR_GHI_experimental_pct = 100 × PR_GHI_experimental
```

`E_AC` e `H_GHI` devem usar exatamente os mesmos intervalos pareados válidos.
Sem energia válida, irradiação válida acima do corte ou `H_GHI > 0`, não há PR
calculável e o estado é `indisponivel`; não gerar zero ou valor substituto.
Este resultado usa GHI, não POA, e deve sempre ser chamado
`PR_GHI_experimental`.

## Potência instalada

Receber `potencia_instalada_kwp` como parâmetro positivo e finito. O padrão
provisório é `140,0 kWp`, com metadado obrigatório:

```text
potencia_instalada_status = hipotese_nao_confirmada
```

Executar `140,25 kWp` somente como cenário opcional de sensibilidade, separado
do padrão. Registrar o valor efetivamente usado em cada resultado; não fixar
140,25 kWp como verdade nem chamar qualquer cenário de potência oficial. A
potência DC nominal ainda depende de datasheet e confirmação da quantidade de
módulos.

## Agregação diária, mensal e anual

Para cada combinação de sensor/estratégia, corte e potência:

- calcular PR diário pela razão entre a soma de energia AC válida do dia e o
  produto da potência pelo total de GHI válido do mesmo dia;
- calcular PR mensal e anual pela razão das somas de energia e irradiação
  válidas de todos os intervalos do período;
- não calcular PR mensal ou anual como média simples dos PRs diários;
- reportar separadamente dias válidos, parciais e indisponíveis, além das
  contagens e coberturas do período.

```text
PR_período = Σ E_AC_válida / (P0 × Σ H_GHI_válida)
```

As somas usam os mesmos intervalos pareados, sensor, corte e parâmetros.
Intervalos excluídos não contribuem para energia ou irradiação; suas ausências
e invalidações permanecem refletidas nas contagens e flags.

## Saída e metadados

Cada resultado diário, mensal ou anual deve conter, no mínimo:

```text
inicio
fim
metodo
sensor
corte_irradiancia_w_m2
potencia_instalada_kwp
potencia_instalada_status
energia_ac_kwh
irradiacao_ghi_kwh_m2
pr_experimental
pr_experimental_pct
intervalos_civis_esperados
intervalos_phb_validos
intervalos_meteorologicos_validos
intervalos_pareados_validos
slots_civis_ausentes
cobertura_civil_pct
cobertura_observada_pct
status
flags
```

`metodo` identifica `PR_GHI_experimental_v1`; `sensor` identifica
`LPPYRA02`, `LPNET14` ou `MEDIA_SENSORES`. `inicio` é inclusivo e `fim` é
exclusivo, em horário civil local. Para facilitar diagnóstico da grade, a
implementação também deverá retornar `slots_phb_ausentes` e
`slots_meteorologicos_ausentes`. Para agregados mensal e anual, retornar ainda
`dias_validos`, `dias_parciais` e `dias_indisponiveis`.

## Flags e estados

As flags abaixo são metadados booleanos, presentes em todos os resultados:

| Flag | Valor/regra |
|---|---|
| `usa_ghi` | `true` |
| `nao_usa_poa` | `true` |
| `potencia_instalada_nao_confirmada` | `true` enquanto não houver confirmação documental |
| `sensor_nao_validado_metrologicamente` | `true` para todos os sensores/estratégias da V1 |
| `cobertura_observada_proxy` | `true` |
| `intervalos_ausentes` | `true` se `slots_civis_ausentes > 0`; caso contrário `false` |

`status` aceita somente `valido_experimental`, `parcial` ou `indisponivel`,
conforme os limites e condições definidos na seção de cobertura. `status` não
declara conformidade IEC nem validação metrológica.

## Comparações de sensibilidade

Produzir comparações independentes para:

1. `GHI > 20 W/m²` e `GHI > 50 W/m²`;
2. `LPPYRA02` e `LPNET14`;
3. opcionalmente, `MEDIA_SENSORES`, sempre como proxy exploratória;
4. `140,0 kWp` e, opcionalmente, `140,25 kWp`.

Cada resultado conserva seu sensor/estratégia, corte e potência nos metadados.
Não escolher automaticamente a variante com maior PR, maior cobertura ou maior
correlação. A diferença entre 140,0 e 140,25 kWp é uma sensibilidade de
parâmetro, não evidência para fixar a potência instalada.

## Limitações

- GHI não é POA; o resultado não deve ser chamado de PR oficial.
- A grade civil de 96 slots não identifica sozinha quais slots são solares.
- A cobertura observada pode superestimar a cobertura real quando faltam
  linhas meteorológicas inteiras.
- Permanecem desconhecidas a semântica física do intervalo de energia PHB e a
  convenção temporal do timestamp meteorológico; igualdade temporal não
  resolve essa questão.
- A identidade, instalação, orientação, calibração e equivalência metrológica
  dos sensores não foram confirmadas.
- 140,0 kWp é hipótese provisória; 140,25 kWp é apenas sensibilidade opcional.
- Limites de 95% e 80% são critérios experimentais, não requisitos normativos.
- O PR legado permanece inalterado e deve continuar identificável como
  indicador distinto.

## Matriz final de decisões

| Tema | Decisão da V1 |
|---|---|
| Nome e status | `PR_GHI_experimental_v1`; experimental, não oficial |
| Energia | `phb_leitura.energia_intervalo_kwh` |
| Período mínimo | `ts_local >= 2025-05-20 00:00:00` |
| Energia inválida | Excluir nulos, negativos, divergência e timestamps PHB duplicados |
| Lacunas | Não preencher nem estimar energia pela potência |
| Pareamento | Igualdade exata entre timestamps locais PHB e meteorológicos |
| Tolerância/floor/nearest | Não usar |
| Sensores | Calcular LPPYRA02 e LPNET14 em separado |
| Média dos sensores | Opcional; somente com ambos válidos e rotulada proxy exploratória |
| Fallback | Não usar |
| Corte principal | `GHI > 20 W/m²` |
| Sensibilidade de corte | `GHI > 50 W/m²` |
| Grade civil | 96 slots independentes por dia local |
| Cobertura | Retornar cobertura civil e observada, sem chamar observada de solar real |
| Estados | `>=95%` válido experimental; `80–<95%` parcial; `<80%` indisponível |
| Potência padrão | Parâmetro `140,0 kWp`, hipótese não confirmada |
| Sensibilidade de potência | `140,25 kWp`, opcional e separada |
| Fórmula | Energia AC dividida por potência DC vezes irradiação GHI |
| Agregação | Razão das somas para períodos diário, mensal e anual |
| POA | Não disponível na V1 |
| PR legado | Preservado sem alteração |
| Integração ao dashboard | Não nesta etapa |

## Critérios para implementação

A C.5 poderá implementar a metodologia em módulo e consultas separados quando
atender a todos os itens:

- [ ] Filtrar período local a partir de 20/05/2025 e usar fim exclusivo.
- [ ] Validar energia PHB e excluir a flag de divergência sem preencher lacunas.
- [ ] Rejeitar slots PHB duplicados sem escolher um registro arbitrariamente.
- [ ] Fazer somente pareamento exato de timestamps locais.
- [ ] Construir a grade civil independente de 96 slots por data.
- [ ] Contabilizar ausência PHB, ausência meteorológica, slots civis ausentes e
  intervalos válidos separadamente.
- [ ] Calcular LPPYRA02 e LPNET14 em separado; não usar fallback.
- [ ] Se implementada, calcular média somente quando ambos os sensores forem
  válidos e identificá-la como proxy exploratória.
- [ ] Calcular cortes de 20 e 50 W/m² em cenários independentes.
- [ ] Reproduzir as definições documentadas de cobertura civil e observada,
  sem alegar cobertura solar independente.
- [ ] Calcular a fórmula por razão das somas e agregar mês/ano sem média de PRs
  diários.
- [ ] Expor todos os campos, estados e flags definidos neste documento.
- [ ] Tratar erros e parâmetros inválidos explicitamente, sem retornos com
  aparência de sucesso.
- [ ] Adicionar testes unitários para filtros, pareamento, grade, cobertura,
  sensores, cortes, estados e agregação.
- [ ] Manter PR legado, dashboard e banco inalterados nesta etapa de
  implementação; integração ao dashboard fica para decisão posterior.

Nenhum PR foi calculado nesta C.4. O documento define a decisão experimental;
não confirma POA, sensor oficial, potência instalada oficial ou cobertura solar
independente.
