# Especificação da metodologia revisada de Performance Ratio

**Escopo:** especificação documental para orientar a revisão futura do PR.
Este documento não substitui [`auditoria_metodologia_pr.md`](./auditoria_metodologia_pr.md),
que registra a implementação atual. Nenhuma regra aqui descrita foi
implementada ou validada quantitativamente nesta etapa.

**Status:** especificação-alvo com decisões provisórias e dependências
documentais e de dados explicitadas. Não declara conformidade formal com a
IEC 61724.

## 2.1 Fórmula-alvo

O Performance Ratio alvo é:

```text
PR = Yf / Yr

Yf = E_AC / P0
Yr = H_POA / G_STC

PR = E_AC / (P0 × H_POA / G_STC)
```

onde:

- `E_AC` é a energia AC entregue no período, em kWh;
- `P0` é a potência nominal DC instalada, em kWp;
- `H_POA` é a irradiação no plano dos módulos, em kWh/m²;
- `G_STC` é a irradiância de referência, igual a 1 kW/m²;
- `PR` é adimensional e pode ser exibido em porcentagem.

O modelo relaciona energia AC, capacidade DC nominal e irradiação incidente
no plano do arranjo. GHI horizontal não será tratado diretamente como POA.
A fórmula é o alvo metodológico deste projeto; sua eventual conformidade com
uma classe e edição específicas da IEC exige revisão da norma integral e dos
dados necessários.

## 2.2 Fonte da energia

### PR oficial futuro

Fonte-alvo:

```text
phb_leitura.energia_intervalo_kwh
```

Período de cobertura conhecido: **20/05/2025 em diante**. O início efetivo
para cada cálculo também depende da disponibilidade de POA pareada e válida.

Regras:

- somar somente valores de energia não nulos e válidos;
- não converter ausência em zero;
- excluir intervalos marcados com `energia_diverge_da_potencia` do PR oficial
  ou reportá-los separadamente; documentar a regra adotada;
- somar energia somente nos intervalos com POA correspondente, válida e
  temporalmente alinhada;
- não integrar potência para preencher energia ausente no PR oficial;
- não misturar energia de `phb_leitura` com potência de `leitura_15min` dentro
  do mesmo resultado oficial.

**Decisão-alvo:** a energia AC oficial será a energia medida da PHB a partir de
20/05/2025. A integração de potência será usada apenas para análise auxiliar
e comparação.

Antes do pareamento, continua pendente confirmar se `energia_intervalo_kwh`
representa o intervalo anterior, seguinte ou outra janela do portal. A regra
de exclusão dos registros divergentes também deverá ser aplicada de modo
reprodutível e aparecer nos metadados do resultado.

### PR estimado de compatibilidade

O indicador legado pode ser mantido separadamente como:

```text
PR_estimado_potencia
```

Fonte elétrica:

```text
leitura_15min.potencia_fv_kw
```

Este resultado deve ser rotulado claramente como estimativa legada; não pode
substituir silenciosamente o PR oficial nem preencher lacunas da energia PHB.

## 2.3 Fonte da irradiância

Três cenários são considerados:

### Cenário A — POA medida

É a fonte preferencial se for confirmado documentalmente que um sensor MAWS55
está instalado no mesmo plano do arranjo ao qual o PR se aplica.

Antes de aceitar a medição, registrar:

- modelo do sensor;
- posição física e arranjo associado;
- inclinação e azimute;
- data e validade da calibração;
- unidade e faixa válida;
- evidência de que a medição é POA.

### Cenário B — POA modelada

Se os sensores disponíveis medirem GHI horizontal, a POA deverá ser modelada a
partir de componentes solares apropriados:

- GHI;
- DHI;
- DNI, medido ou decomposto por método documentado;
- posição solar;
- inclinação e azimute do arranjo;
- albedo;
- modelo de transposição e seus parâmetros.

`pvlib` pode ser avaliado para uma etapa futura de transposição, mas seu uso
depende dos dados de geometria e irradiância acima. Não instalar nem implementar
`pvlib` nesta C.2.

### Cenário C — somente GHI

Enquanto POA medida ou modelada não estiver disponível e validada, calcular
somente:

```text
PR_GHI_experimental
```

Esse valor será identificado como exploratório, não como PR conforme a
metodologia-alvo.

### Decisão sobre LPPYRA02 e LPNET14

Não combinar definitivamente os dois sensores por média simples sem justificar
e documentar:

- equivalência metrológica;
- calibração e incerteza;
- orientação e instalação;
- disponibilidade por intervalo;
- regra de seleção ou fallback;
- tratamento da divergência entre sensores.

Os campos atuais são descritos como radiação global. A geometria e a natureza
horizontal ou inclinada de cada sensor permanecem pendentes de confirmação.

## 2.4 Potência instalada

Hipóteses conhecidas:

```text
Hipótese A: 140,0 kWp
Hipótese B: 425 × 330 Wp = 140,25 kWp
```

O valor oficial permanece pendente de:

- marca e modelo dos módulos;
- datasheet;
- quantidade instalada e potência nominal STC;
- confirmação de substituições ou módulos fora de serviço;
- strings e arranjos efetivamente conectados.

**Regra:** não alterar o cálculo oficial por arredondamento ou conveniência.
A potência instalada deverá ser configurável e registrar fonte documental,
data de validade e versão. O PR usa a capacidade nominal DC; não usar a
potência AC dos inversores como substituto.

## 2.5 Sincronização temporal

Convenção-alvo:

```text
Armazenamento: UTC
Exibição: UTC−3
Granularidade de análise: 15 minutos
```

Para cada intervalo:

- alinhar energia PHB e irradiância POA referentes ao mesmo intervalo civil;
- documentar se cada timestamp representa início, fim ou centro do intervalo;
- não usar `nearest` sem limite explícito e justificativa baseada nos
  timestamps observados;
- conservar o timestamp original e o timestamp normalizado;
- definir a janela e a convenção de borda para os agregados diários e mensais.

Pendências que bloqueiam a implementação do pareamento:

```text
energia_intervalo_kwh representa o intervalo anterior, seguinte ou outra janela?
timestamp meteorológico representa início, fim ou instante central?
```

Até essas semânticas serem confirmadas, nenhuma tolerância temporal será
inventada.

## 2.6 Cobertura mínima

Um indicador de cobertura deverá acompanhar qualquer PR; verificar apenas que
existe pelo menos uma leitura não é suficiente. Registrar, no mínimo:

```text
intervalos_esperados
intervalos_esperados_solares
intervalos_com_energia
intervalos_com_poa
intervalos_pareados_validos
cobertura_energia
cobertura_irradiancia
cobertura_pareada
```

Para um dia civil completo de 15 minutos existem **96 intervalos esperados**.
Os intervalos noturnos não entram no denominador de cobertura solar. Após
confirmar coordenadas, `intervalos_esperados_solares` deverá ser definido a
partir dos slots esperados com elevação solar acima de 0°, sem depender de a
leitura POA observada existir; assim, uma lacuna de POA não reduz artificialmente
o denominador.

Definições de contagem e cobertura:

- `intervalos_com_energia`: slots solares esperados com energia PHB não nula e
  aprovada pelas regras de qualidade;
- `intervalos_com_poa`: slots solares esperados com POA disponível e aprovada
  pelas regras de qualidade;
- `intervalos_pareados_validos`: slots solares esperados com energia e POA
  válidas e timestamps compatíveis;
- `cobertura_energia = intervalos_com_energia / intervalos_esperados_solares`;
- `cobertura_irradiancia = intervalos_com_poa / intervalos_esperados_solares`;
- `cobertura_pareada = intervalos_pareados_validos / intervalos_esperados_solares`.

Para intervalos sem POA, a cobertura pareada continua contabilizando o slot
solar esperado como não pareado. As mesmas contagens devem ser agregáveis ao
mês usando os slots solares esperados do período mensal.

Proposta operacional inicial para validação, não requisito atribuído à IEC:

| Cobertura pareada dos intervalos solares esperados | Classificação proposta |
|---|---|
| `>= 95%` | Válido para PR diário oficial |
| `>= 80% e < 95%` | Parcial; diagnóstico apenas |
| `< 80%` | Não calcular PR diário |

Os limiares de 95% e 80% são propostas iniciais. Devem ser validados com a
distribuição real das lacunas e não serão descritos como limites normativos
antes de revisão da norma integral e do enquadramento de classe.

### Agregação mensal

- somar energia AC e geração de referência somente nos intervalos pareados e
  válidos;
- informar cobertura do mês sobre os intervalos solares esperados;
- não calcular o resultado mensal como média simples dos PRs diários;
- calcular a razão das somas:

```text
PR_mensal =
    (Σ E_AC_intervalo / P0)
    /
    (Σ H_POA_intervalo / G_STC)
```

O método não deve ocultar dias ou intervalos excluídos; suas contagens e
motivos devem acompanhar o resultado.

## 2.7 Janela diurna e baixa irradiância

Na validação inicial, candidatos ao cálculo diurno devem satisfazer:

```text
elevação solar > 0°
POA > 20 W/m²
```

Testar também sensibilidade com:

```text
POA > 50 W/m²
```

A C.3 deverá avaliar a diferença entre limiares com a base real e registrar o
limite escolhido. Intervalos noturnos e os abaixo do limite adotado não entram
no denominador de cobertura solar nem no acumulado de irradiância. Para evitar
que ausência de leitura seja confundida com baixa irradiância, a cobertura
deverá continuar referenciada aos slots solares esperados, não apenas aos
intervalos que possuem valor POA.

Esta seção é uma especificação para avaliação; não implementar corte de
irradiância ou cálculo de elevação solar na C.2.

## 2.8 Regras de qualidade

### Energia PHB

Excluir do cálculo oficial ou classificar separadamente:

- `NULL`;
- valores negativos;
- registros marcados com `energia_diverge_da_potencia`;
- timestamps duplicados;
- intervalos fora da janela temporal definida;
- períodos anteriores a 20/05/2025.

Ausência não é zero. Nenhuma potência será usada para preencher energia
medida ausente.

### Irradiância

Não aplicar uma regra genérica de valores negativos a todas as variáveis
meteorológicas. Para o sensor POA escolhido:

- definir e documentar uma faixa física válida;
- avaliar offset noturno;
- identificar flags instrumentais;
- excluir valores inválidos segundo documentação e regra versionada;
- preservar valor bruto e decisão de qualidade.

### Pareamento

Um intervalo válido exige simultaneamente:

```text
energia válida
+ POA válida
+ timestamp compatível
+ intervalo dentro da janela diurna adotada
+ qualidade aprovada
```

Motivo de exclusão deverá ser registrado por intervalo, permitindo reproduzir
as contagens de cobertura e a soma usada.

## 2.9 Indicadores e metadados do resultado

O dashboard não deverá exibir apenas o percentual. Cada resultado deverá
informar:

```text
PR
energia_AC_kWh
H_POA_kWh_m2
potencia_instalada_kWp
intervalos_esperados
intervalos_validos
cobertura_pct
sensor_ou_modelo_poa
metodo
inicio
fim
flags_de_qualidade
```

Exibir também:

```text
PR_status = valido | parcial | indisponivel | experimental
```

O status deve distinguir resultado oficial válido, diagnóstico parcial,
ausência de dados suficientes e indicador exploratório baseado somente em GHI.

## 2.10 Resultados separados

Manter nomes não ambíguos:

| Indicador | Definição e uso |
|---|---|
| `PR_oficial` | Energia PHB medida + POA medida ou modelada e validada |
| `PR_GHI_experimental` | Energia PHB + GHI, sem afirmar conformidade com o PR-alvo |
| `PR_estimado_potencia` | Energia estimada de `leitura_15min` + irradiância atual |
| `PR_corrigido_temperatura` | Futuro, somente após dados térmicos e coeficientes oficiais |

O PR corrigido por temperatura é uma metodologia separada, fora da primeira
implementação. Exige temperatura de módulo ou modelo térmico validado e
coeficiente aplicável ao módulo confirmado.

## Matriz de decisões

| Tema | Decisão | Estado |
|---|---|---|
| Energia oficial | `phb_leitura.energia_intervalo_kwh` | Aprovado como fonte-alvo; válido desde 20/05/2025 |
| Energia estimada da potência | Apenas indicador legado | Aprovado |
| Irradiância oficial | POA medida ou modelada | Pendente da geometria e dos sensores |
| GHI direto | Somente indicador experimental | Aprovado |
| Potência instalada | Configurável; fonte documental obrigatória | Pendente |
| Granularidade | 15 minutos | Aprovado |
| Armazenamento temporal | UTC; exibição UTC−3 | Aprovado como convenção-alvo |
| Cobertura diária | Proposta inicial de 95% dos intervalos solares | Pendente de validação |
| Cobertura parcial | 80% a menos de 95%, diagnóstico | Pendente de validação |
| Baixa irradiância | Testar 20 e 50 W/m² | Pendente |
| Intervalos noturnos | Excluídos do denominador de cobertura solar | Aprovado |
| Agregação mensal | Razão das somas, não média dos PRs | Aprovado |
| Valores negativos | Regra específica do sensor | Pendente |
| Temperatura | PR corrigido fica fora da primeira implementação | Aprovado |

## Dados necessários antes da implementação

- [ ] Marca e modelo dos módulos;
- [ ] datasheet dos módulos;
- [ ] quantidade instalada confirmada;
- [ ] potência DC STC confirmada e decisão documentada entre 140,0 e 140,25 kWp;
- [ ] inclinação dos arranjos;
- [ ] azimute dos arranjos;
- [ ] coordenadas oficiais do local;
- [ ] modelo e instalação dos sensores LPPYRA02 e LPNET14;
- [ ] identificação documentada de GHI ou POA para cada sensor;
- [ ] calibração, unidade e faixa válida dos sensores;
- [ ] semântica temporal de `energia_intervalo_kwh`;
- [ ] semântica temporal do timestamp meteorológico;
- [ ] albedo adotado ou medido;
- [ ] critério final de cobertura e classificação de validade;
- [ ] critério final de baixa irradiância;
- [ ] regra versionada de pareamento, qualidade e exclusão de intervalos.

## Critério de conclusão da C.2

A etapa estará documentada quando estiverem definidos:

1. PR oficial e indicadores auxiliares;
2. fonte oficial da energia;
3. requisito de POA;
4. status provisório do GHI;
5. potência instalada como configuração documentada;
6. alinhamento temporal;
7. cobertura e classificação de validade;
8. janela diurna;
9. filtros de qualidade;
10. agregação diária e mensal;
11. metadados obrigatórios do resultado;
12. dados ainda faltantes e responsáveis por obtê-los.

Esta especificação registra as decisões-alvo e as pendências, mas não confirma
que os dados indispensáveis já foram obtidos nem autoriza implementar o novo
indicador.

## Não fazer na C.2

- não instalar `pvlib`;
- não alterar consultas;
- não criar migração;
- não modificar o dashboard;
- não alterar o PR legado;
- não inventar inclinação, azimute, coordenadas ou datasheet;
- não declarar conformidade formal com a IEC sem a norma e os dados requeridos;
- não recalcular o histórico.

## Referências

Referências de contexto metodológico; não substituem a norma integral, a
documentação dos sensores ou os documentos específicos da usina:

- [AMMP — How to calculate Performance Ratio](https://www.ammp.io/pt/blog/calculate-performance-ratio-solar-portfolio)
- [Zumatic — PV Performance Ratio IEC 61724-1](https://zumatic.co.id/insights/pv-performance-ratio-iec-61724-1/)
- [Solarz — O que é e como calcular Performance Ratio](https://solarz.com.br/o-que-e-e-como-calcular-performance-ratio-de-uma-usina-solar/)
- [pvlib — Perez transposition model chain](https://pvlib-python.readthedocs.io/en/stable/gallery/irradiance-transposition/use_perez_modelchain.html)
- [pvlib — Transposition gain](https://pvlib-python.readthedocs.io/en/stable/gallery/irradiance-transposition/plot_transposition_gain.html)
- [Julian R. Sterling — Solar Performance Ratio explained](https://julianrsterling.com/articles/solar-performance-ratio-explained/)
