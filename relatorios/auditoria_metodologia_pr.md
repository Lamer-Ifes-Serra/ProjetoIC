# Auditoria da metodologia de Performance Ratio

**Escopo:** auditoria documental da implementação existente; nenhuma alteração
foi feita no cálculo, dashboard, testes, banco ou dados.

## Resumo executivo

O dashboard calcula um PR diário a partir das linhas disponíveis em
`leitura_15min`, enriquecidas pela view `vw_leitura_completa`. O numerador não
usa uma coluna de energia medida: estima energia como soma da potência da usina
(`potencia_fv_kw`) vezes 0,25 h por linha. O denominador integra a média
disponível entre os sensores globais MAWS55 LPPYRA02 e LPNET14, em W/m²,
também multiplicada por 0,25 h por linha. A referência instalada fixada no
código é **140,0 kWp**.

O código não lê `phb_leitura` nem `energia_intervalo_kwh`, não converte
irradiância global para POA e não impõe 96 registros por dia. A cobertura
exigida é 100% das linhas elétricas retornadas terem `ghi_disponivel`; essa
flag significa que pelo menos uma das duas leituras está disponível (ou pode
vir da flag legada). A adequação de sensor, plano de irradiância e potência
instalada permanece pendente de validação técnica.

## Trilha de execução

1. `app/consultas.py::datas_disponiveis` oferece os dias presentes em
   `leitura_15min` sem restringir datas; `app/dashboard.py::carregar_dia`
   chama `leitura_15min_do_dia`.
2. `leitura_15min_do_dia` seleciona `potencia_fv_kw`, os dois campos GHI e
   `ghi_disponivel` de `vw_leitura_completa`, filtrando para um único dia local.
3. Na view, a tabela de base é `leitura_15min l`; a meteorologia é associada
   por `LEFT JOIN` com `meteorologia_15min m`. A migração 003 prefere o valor
   meteorológico novo por `COALESCE` e usa a cópia legada em `leitura_15min`
   quando o novo valor é `NULL`.
4. A página “Meteorologia × Geração” chama `pr.calcular_pr(df_dia)` para o dia
   selecionado.

Referências: [`app/consultas.py`](../app/consultas.py#L307),
[`app/dashboard.py`](../app/dashboard.py#L57),
[`app/migracoes/003_meteorologia_valores_legados.sql`](../app/migracoes/003_meteorologia_valores_legados.sql#L26),
[`app/dashboard.py`](../app/dashboard.py#L532).

## Fórmula efetivamente implementada

Em `app/performance_ratio.py::calcular_pr`:

```text
G_STC = 1000 W/m² = 1 kW/m²
P_nominal = 140,0 kWp
Δt = 0,25 h por linha

GHI_médio[i] = média disponível entre LPPYRA02[i] e LPNET14[i]
E_calculada[kWh] = Σ fillna(potencia_fv_kw[i], 0) × 0,25 h
H[kWh/m²] = Σ GHI_médio[i][W/m²] × 0,25 h / 1000
Yf[kWh/kWp] = E_calculada / 140,0 kWp
Yr[h] = H / 1 kW/m²
PR = Yf / Yr
```

Portanto, `E_calculada` é uma estimativa retangular baseada em potência média
por balde, não a soma de energia medida. O cálculo usa diretamente valores sem
arredondamento; arredonda apenas os valores de saída (`energia_ac_kwh`,
`insolacao_kwh_m2`, `Yf`, `Yr` e `PR`).

**Fonte elétrica:** o pipeline lê a linha `Potência FV(kW)` dos relatórios
diários da usina e a grava como `potencia_fv_kw`. `integrar_15min` agrupa
leituras elétricas pelo horário arredondado para o início do balde de 15
minutos e calcula a média de cada variável numérica no balde. O PR multiplica
cada linha presente por 0,25 h. Não há interpolação de potência nem geração de
linhas para baldes elétricos ausentes.

**Energia medida:** não há coluna de energia consultada por `calcular_pr`.
`phb_leitura.energia_intervalo_kwh` não é usada; tampouco se selecionam
`phb_leitura` ou `kstar_leitura`. O caminho corrente do PR é a potência
`leitura_15min.potencia_fv_kw` através da view. Logo, o limite de cobertura
conhecido para comparar a energia medida PHB, 20/05/2025, não é uma condição
implementada no cálculo atual.

Referências: [`app/performance_ratio.py`](../app/performance_ratio.py#L28),
[`app/performance_ratio.py`](../app/performance_ratio.py#L34),
[`app/performance_ratio.py`](../app/performance_ratio.py#L47),
[`pipeline/integra_usina_meteorologia.py`](../pipeline/integra_usina_meteorologia.py#L125),
[`pipeline/integra_usina_meteorologia.py`](../pipeline/integra_usina_meteorologia.py#L290).

## Irradiância, sensores e unidades

- **Tabela consultada:** `meteorologia_15min` por meio de
  `vw_leitura_completa`, com fallback para as colunas legadas de
  `leitura_15min`.
- **Campos:** `ghi_lppyra02_w_m2` e `ghi_lpnet14_w_m2`, identificados no
  catálogo como radiação global instantânea dos sensores LPPYRA02 e LPNET14.
- **Unidade:** W/m², inferida pelo catálogo/nome da coluna; o próprio catálogo
  declara `UNIDADE_CONFIRMADA = False`.
- **Combinação:** média aritmética dos dois valores em cada linha. O pandas
  ignora `NaN` na média por linha; se apenas um sensor tiver valor, esse valor
  sozinho representa a média usada. Não há escolha por calibração, prioridade
  ou comparação de concordância entre sensores.
- **GHI versus POA:** a implementação chama os campos de GHI/radiação global,
  mas os arquivos consultados não confirmam a orientação física do sensor nem
  que sua medição represente irradiância horizontal validada. Não existe
  transposição para plano dos módulos (POA), nem uso de inclinação, azimute ou
  modelo de posição solar no PR.
- **Integração:** cada valor instantâneo armazenado é integrado como retângulo
  de 15 minutos: `W/m² × 0,25 h ÷ 1000 = kWh/m²`. Não é usado o valor médio
  meteorológico do intervalo nem uma integração trapezoidal.

Referências: [`app/catalogo_meteorologia.py`](../app/catalogo_meteorologia.py#L21),
[`app/catalogo_meteorologia.py`](../app/catalogo_meteorologia.py#L56),
[`app/performance_ratio.py`](../app/performance_ratio.py#L54),
[`app/migracoes/003_meteorologia_valores_legados.sql`](../app/migracoes/003_meteorologia_valores_legados.sql#L32),
[`relatorios/dicionario_meteorologia.md`](./dicionario_meteorologia.md#L38).

## Potência instalada

`P_NOMINAL_KWP = 140.0` é a constante usada no cálculo, sem leitura de
configuração externa. O dashboard repete 140 kWp. Não é usado 140,25 kWp
(425 módulos × 330 Wp). O Plano Mestre registra expressamente a alternativa
de 140,25 kWp como risco pendente de confirmação da marca, datasheet,
inclinação e azimute. Esta auditoria não altera nem escolhe entre os valores.

Referências: [`app/performance_ratio.py`](../app/performance_ratio.py#L29),
[`app/dashboard.py`](../app/dashboard.py#L270),
[`relatorios/plano_mestre_pos_carga.md`](./plano_mestre_pos_carga.md#L284).

## Cobertura, lacunas e valores inválidos

`pr_calculavel` aplica estas condições:

1. rejeita DataFrame vazio;
2. rejeita se qualquer linha recebida tiver `ghi_disponivel` falso;
3. calcula a média dos sensores e considera “com sol” somente quando ela é
   **maior que 20 W/m²**;
4. rejeita se houver potência `NULL` em alguma linha considerada com sol.

Não verifica que existam 96 intervalos, que os timestamps cubram o dia civil
completo, que os espaçamentos sejam de 15 minutos ou que não haja lacunas. A
consulta retorna as linhas elétricas existentes para o dia; a view parte de
`leitura_15min` e faz `LEFT JOIN` da meteorologia, não cria os slots ausentes.
Embora a explicação no dashboard diga “96 possíveis”, esse total não é validado
pela função.

`ghi_disponivel` é verdadeiro quando pelo menos um dos sensores tem valor não
nulo; a view também permite que a flag legada de disponibilidade o torne
verdadeiro. As flags de qualidade individuais dos sensores não são selecionadas
por `leitura_15min_do_dia` nem verificadas por `pr_calculavel`.

Depois das verificações, todos os `NULL` em `potencia_fv_kw` são substituídos
por zero ao somar a energia estimada, inclusive os de linhas abaixo ou iguais
ao limiar de 20 W/m². A potência ausente durante linhas acima do limiar impede
o cálculo. A soma de irradiância rejeita o resultado apenas se for menor ou
igual a zero; não há uma filtragem explícita de valores negativos dentro de
`calcular_pr`.

No tratamento da aquisição meteorológica atual, valores negativos do grupo
“Radiação global” são invalidados, viram `NULL` e recebem flag. Esse tratamento
é anterior ao PR; a função não verifica a flag e a view também pode recorrer
ao valor legado. Assim, a regra de aquisição não equivale a uma validação
explícita de cada entrada usada no cálculo.

Referências: [`app/performance_ratio.py`](../app/performance_ratio.py#L34),
[`app/performance_ratio.py`](../app/performance_ratio.py#L55),
[`app/consultas.py`](../app/consultas.py#L316),
[`app/migracoes/003_meteorologia_valores_legados.sql`](../app/migracoes/003_meteorologia_valores_legados.sql#L38),
[`pipeline/aquisicao/tratamento.py`](../pipeline/aquisicao/tratamento.py#L19).

## Período de aplicação e cobertura disponível

O cálculo recebe um dia; não impõe limites de data. A lista do dashboard vem
das datas existentes em `leitura_15min`, e os relatórios desse caminho cobrem
o período para o qual há registros nessa tabela.

As regras de cobertura documentadas para análises PHB são:

- potência PHB desde **01/01/2025**;
- energia PHB por intervalo desde **20/05/2025**;
- 2022 e 2024 têm apenas correntes AC, sem potência e energia;
- 2023 não possui relatórios operacionais PHB detalhados.

Como o PR atual estima energia pela potência, o primeiro limite é o relevante
para a disponibilidade de seu insumo elétrico. O segundo passa a ser
necessário para comparar ou validar o PR com energia PHB medida. Nenhum desses
limites está codificado como validação de data na função.

No banco local consultado em modo somente leitura durante esta auditoria,
`leitura_15min` contém 192 linhas em apenas dois dias: 96 em 22/09/2025 e 96
em 22/09/2026. `phb_leitura` contém o histórico PHB separado. Portanto, o
dashboard atual não está alimentando o PR com todo o histórico `phb_leitura`.

Referências: [`app/consultas.py`](../app/consultas.py#L307),
[`app/dashboard.py`](../app/dashboard.py#L535),
[`README.pt-BR.md`](../README.pt-BR.md#L79),
[`relatorios/plano_mestre_pos_carga.md`](./plano_mestre_pos_carga.md#L125).

## Limitações científicas e recomendações (sem implementação)

1. Confirmar no datasheet a potência DC instalada e a contagem/potência dos
   módulos; documentar a decisão entre 140,0 e 140,25 kWp antes de alterar a
   constante.
2. Confirmar modelo, calibração, unidade, instalação e orientação dos sensores
   MAWS55. Não assumir que os campos “global” são GHI horizontal validado nem
   que sejam equivalentes a POA.
3. Definir se o indicador deve usar GHI ou irradiância no plano dos módulos.
   Se POA for necessária, levantar inclinação/azimute e validar método de
   transposição como etapa científica própria; esta auditoria não instalou
   `pvlib` nem fez transposição.
4. Definir e testar uma regra quantitativa de cobertura: grade de 96 slots,
   tolerância mínima, lacunas e validação por sensor/flag. Hoje a função mede
   cobertura apenas sobre as linhas presentes e disponibilidade de pelo menos
   um sensor.
5. Formalizar a semântica temporal dos dados instantâneos e a duração real
   representada por cada linha antes de integrar irradiância e potência por
   retângulos de 15 minutos. Avaliar o efeito de amostragem irregular, baldes
   ausentes e potência ausente.
6. Separar ausência de medição de zero físico e decidir explicitamente como
   tratar flags meteorológicas e valores inválidos no cálculo.
7. Reconciliar a fonte elétrica legada `leitura_15min` com `phb_leitura` e,
   em uma validação futura, comparar energia estimada por potência com
   `energia_intervalo_kwh` apenas no período em que essa medição existe
   (desde 20/05/2025).
8. Avaliar agregações diárias e períodos mais longos; o PR diário é sensível a
   nuvens, amostragem, arredondamento e cobertura parcial, e não confirma por
   si só conformidade com uma metodologia IEC.

Não foi localizado teste específico de `calcular_pr` em `testes/`.

## Conclusão da auditoria

O cálculo atual de Performance Ratio é uma estimativa preliminar baseada em
energia derivada da potência de `leitura_15min`, irradiância global combinada
dos sensores LPPYRA02 e LPNET14 e potência instalada fixa de 140,0 kWp.

A implementação atual não deve ser apresentada como PR científico definitivo,
pois:

- não utiliza diretamente a energia medida da PHB;
- não confirma que a irradiância usada representa POA;
- não transpõe GHI para o plano dos módulos;
- não confirma a calibração e a equivalência dos dois sensores;
- não exige cobertura diária completa de 96 intervalos;
- não documenta um limite mínimo de cobertura;
- não confirma documentalmente a potência instalada;
- pode comparar fontes com coberturas temporais distintas.

Nenhuma alteração será aplicada ao cálculo antes de definir e validar a
metodologia revisada.

## Decisões que a C.1 deve congelar

| Tema | Decisão após a auditoria |
|---|---|
| Fórmula atual | Preservar temporariamente e identificar como preliminar |
| Energia | Não assumir equivalência com `phb_leitura.energia_intervalo_kwh` |
| Irradiância | Tratar como global/horizontal até confirmação documental |
| LPPYRA02 + LPNET14 | Não combinar definitivamente sem justificar calibração e disponibilidade |
| Potência instalada | Manter como hipótese de 140,0 kWp; 140,25 kWp também não está confirmado |
| Cobertura | Definir regra explícita antes do novo PR |
| Período PHB | Potência desde 01/01/2025; energia desde 20/05/2025 |
| POA | Pendente de geometria e metodologia de transposição |
| `pvlib` | Não implementar antes de confirmar coordenadas, inclinação, azimute e módulos |
| Dashboard | Não substituir ainda o indicador atual |
