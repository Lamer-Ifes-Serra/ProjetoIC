# Cadastro lógico de ativos do ProjetoIC

## Objetivo

Este documento define um cadastro documental e lógico para identificar de forma estável os ativos relacionados às aquisições MAWS55, usina PHB, KSTAR e à futura microrrede do IFES Campus Serra. Define identificadores, atributos, estados de confirmação, relações e regras para representar informações desconhecidas.

Esta versão é documental e versionada. Não cria tabelas, migrações nem presume dados que ainda não foram confirmados. O cadastro descreve ativos; o contrato de ingestão descreve as leituras associadas a eles.

## Princípios de identificação

1. Cada ativo recebe um `equipamento_id` lógico, único e estável.
2. O identificador não depende de endereço Modbus, caminho, endereço IP, porta serial ou nome exibido pelo portal.
3. Mudanças de endereço ou protocolo não alteram o `equipamento_id`.
4. Informações desconhecidas permanecem nulas e recebem estado `pendente_confirmacao`.
5. Hipóteses não são registradas como fatos confirmados.
6. Números de série, credenciais e informações sensíveis não devem ser publicados sem necessidade.
7. A associação física entre identificadores lógicos e equipamentos reais exige evidência documental ou inspeção em campo.
8. Um ativo desativado não é excluído; seu estado operacional e histórico são preservados.
9. O cadastro deve preservar a validade temporal quando um atributo mudar.
10. O cadastro não autoriza escrita ou comando nos equipamentos; a integração deve ser somente leitura.

## Estados de confirmação

O estado é atribuído a cada atributo relevante e a cada relação, não apenas ao equipamento inteiro.

| Estado | Uso |
|---|---|
| `confirmado_documento` | Confirmado por manual, datasheet, diagrama ou inventário institucional. |
| `confirmado_campo` | Confirmado em visita técnica, etiqueta ou inspeção física. |
| `confirmado_sistema` | Confirmado por dados, portal ou comunicação reproduzível. |
| `informado_usuario` | Informação relatada pelo usuário, ainda sem referência documental ou evidência direta revisável no repositório. |
| `inferido` | Deduzido pelo comportamento, ainda sem prova oficial. |
| `pendente_confirmacao` | Informação desconhecida ou insuficiente. |
| `nao_aplicavel` | Campo não aplicável ao tipo de ativo. |
| `historico` | Informação válida anteriormente, mas que não representa o estado atual. |

`informado_usuario` registra a proveniência do relato, não uma confirmação técnica. Uma informação confirmada deve indicar sua fonte de evidência. Para dados desconhecidos, use `valor: null`, `confirmacao: pendente_confirmacao` e `evidencia: null`. Não use zero, texto vazio ou um valor provável como substituto para desconhecido. Não use `confirmado_campo` sem inspeção física documentada.

Exemplo de atributo:

```yaml
potencia_nominal_w:
  valor: null
  unidade: W
  confirmacao: pendente_confirmacao
  evidencia: null
  valido_desde: null
  valido_ate: null
```

`estado_cadastro` e estado de confirmação são conceitos diferentes: o primeiro descreve a situação do ativo no inventário; o segundo, a confiabilidade de cada informação.

## Tipos de ativos

Valores controlados iniciais para `tipo_ativo`:

```text
site
usina_fotovoltaica
inversor
datalogger
estacao_meteorologica
sensor
medidor
gateway
controlador_microrrede
bateria
conversor
carga
outro
```

Não há tipo físico `microrrede`: ela pode ser referenciada por um identificador de sistema lógico e descrita como composição de controlador, fontes, cargas, armazenamento e pontos de medição. O identificador do sistema lógico não deve ser interpretado como um equipamento nem receber atributos físicos incompatíveis.

## Campos do cadastro

Os campos abaixo formam a estrutura documental reutilizável para um contrato de inventário. Campos opcionais desconhecidos ficam nulos. A confirmação e a evidência devem acompanhar cada atributo relevante; não se presume que todos os campos tenham a mesma confirmação.

### Identidade

| Campo | Obrigatório | Regra |
|---|---:|---|
| `equipamento_id` | Sim | Slug estável, minúsculo, sem espaços; seguir a convenção deste documento. |
| `nome_exibicao` | Sim | Nome legível, sem substituir o identificador estável. |
| `tipo_ativo` | Sim | Um valor da lista controlada. Para um sistema lógico, identificar explicitamente que não é um equipamento físico. |
| `fonte_sistema` | Sim | `maws55`, `phb`, `kstar`, `microrrede` ou `infraestrutura`. |
| `estado_cadastro` | Sim | `ativo`, `planejado`, `desativado` ou `desconhecido`. Não inferir estado físico a partir de dados agregados. |

### Fabricação

| Campo | Obrigatório | Regra |
|---|---:|---|
| `fabricante` | Não | Nulo quando desconhecido; não inferir a partir do nome do produto ou família. |
| `modelo` | Não | Nulo quando desconhecido; não inferir pelo protocolo. |
| `numero_serie` | Não | Não publicar sem necessidade e autorização. |
| `firmware` | Não | Registrar o valor e a data da leitura, quando conhecidos. |
| `data_fabricacao` | Não | Informar somente com evidência. |

### Instalação

| Campo | Obrigatório | Regra |
|---|---:|---|
| `local_instalacao` | Não | Descrição institucional, sem inventar posição física. |
| `data_instalacao` | Não | Nulo quando desconhecida. |
| `latitude` | Não | Para ativo/site que exija coordenadas; registrar confirmação. |
| `longitude` | Não | Usar o mesmo sistema geodésico documentado para latitude. |
| `elevacao_m` | Não | Registrar a fonte. |
| `inclinacao_graus` | Não | Aplicável a arranjo ou sensor; documentar convenção. |
| `azimute_graus` | Não | Documentar convenção. |
| `orientacao_descricao` | Não | Complemento textual à orientação numérica. |

### Características elétricas

| Campo | Obrigatório | Unidade/regra |
|---|---:|---|
| `potencia_nominal_w` | Não | W |
| `potencia_dc_stc_wp` | Não | Wp |
| `potencia_ac_nominal_w` | Não | W |
| `tensao_nominal_v` | Não | V |
| `corrente_nominal_a` | Não | A |
| `numero_mppts` | Não | Inteiro |
| `numero_strings` | Não | Inteiro |
| `numero_fases` | Não | Inteiro |

Potências e demais medidas numéricas são armazenadas como número e unidade separada, nunca como texto como `"140 kWp"`. A unidade indicada não substitui a confirmação nem a evidência do valor.

### Comunicação

| Campo | Obrigatório | Regra |
|---|---:|---|
| `protocolo` | Não | Por exemplo, FTP, Modbus RTU, Modbus TCP ou protocolo proprietário; confirmar antes de registrar como fato. |
| `interface_fisica` | Não | Por exemplo, Ethernet, RS-485, USB ou Wi-Fi; não deduzir do protocolo. |
| `endereco_logico` | Não | ID Modbus ou equivalente; não compõe o `equipamento_id`. |
| `baud_rate` | Não | Inteiro, quando aplicável. |
| `paridade` | Não | Valor controlado, quando aplicável. |
| `stop_bits` | Não | Número, quando aplicável. |
| `data_bits` | Não | Número, quando aplicável. |
| `ip` | Não | Não inventar ou publicar sem necessidade. |
| `porta` | Não | TCP/UDP, quando aplicável. |
| `mestre_barramento` | Não | Ativo que exerce atualmente esse papel, se confirmado. |
| `somente_leitura` | Sim para futura integração | Padrão `true`; nenhum comando ou escrita é autorizado por este cadastro. |

Credenciais não pertencem ao cadastro.

### Proveniência e validade

| Campo | Obrigatório | Regra |
|---|---:|---|
| `fonte_evidencia` | Sim para informação confirmada | Documento, sistema, inspeção ou outra fonte que sustente o atributo. |
| `referencia_evidencia` | Não | Caminho, seção, URL institucional ou referência local não sensível. |
| `data_confirmacao` | Não | Data em que a confirmação foi realizada. |
| `confirmado_por` | Não | Pessoa ou função responsável, se apropriado. |
| `observacoes` | Não | Notas sem transformar hipóteses em fatos. |
| `valido_desde` | Não | Início da validade conhecida do atributo. |
| `valido_ate` | Não | Fim da validade; manter o registro anterior como histórico quando houver mudança. |

## Convenção de identificadores

IDs iniciais propostos:

```text
ifes-serra
usina-phb
phb-inv01
phb-inv02
phb-inv03
phb-inv04
phb-datalogger
maws55
maws55-lppyra02
maws55-lpnet14
kstar-inv01
microrrede
```

`microrrede` identifica somente o sistema lógico. Equipamentos futuros recebem IDs próprios, por exemplo:

```text
microrrede-controlador01
microrrede-medidor01
microrrede-bateria01
microrrede-carga01
```

Para agrupamentos documentais de módulos, podem ser usados `arranjo-phb` e
`arranjo-kstar`. Esses IDs representam agrupamentos lógicos; não confirmam
existência, instalação ou associação física de um arranjo. Até que o vocabulário
de `tipo_ativo` seja formalmente ampliado, não os apresentar como novos
equipamentos físicos.

Regras para IDs:

- Somente letras ASCII minúsculas, números e hífen.
- Não incluir fabricante, modelo, endereço Modbus, data ou número de série.
- IDs nunca são reutilizados.
- Mudança de endereço ou protocolo não altera o ID.
- A substituição real de um equipamento físico exige novo ID; o anterior permanece no histórico.

## Ativos atualmente conhecidos

Esta lista identifica entidades lógicas, não certifica por si só a presença ou o estado físico de cada equipamento.

| `equipamento_id` | Nome | Tipo | Fonte | Estado cadastral | Confirmação/observação |
|---|---|---|---|---|---|
| `ifes-serra` | IFES Campus Serra | `site` | `infraestrutura` | `ativo` | Contexto institucional confirmado. |
| `usina-phb` | Usina fotovoltaica PHB | `usina_fotovoltaica` | `phb` | `ativo` | Usina identificada pelos dados/sistema; características nominais individuais ainda requerem evidência própria. |
| `phb-inv01` | Inversor PHB INV01 | `inversor` | `phb` | `desconhecido` | Modelo documental informado: PHB35K-MT; associação física ao telhado e módulos pendente. |
| `phb-inv02` | Inversor PHB INV02 | `inversor` | `phb` | `desconhecido` | Modelo documental informado: PHB35K-MT; associação física ao telhado e módulos pendente. |
| `phb-inv03` | Inversor PHB INV03 | `inversor` | `phb` | `desconhecido` | Modelo documental informado: PHB35K-MT; zeros históricos não confirmam falha nem desativação; associação física pendente. |
| `phb-inv04` | Inversor PHB INV04 | `inversor` | `phb` | `desconhecido` | Modelo PHB14K-DT conforme interpretação documental informada; existência e associação física pendentes de confirmação. |
| `phb-datalogger` | Datalogger da usina PHB | `datalogger` | `phb` | `desconhecido` | Modelo e topologia pendentes. |
| `maws55` | Estação meteorológica MAWS55 | `estacao_meteorologica` | `maws55` | `ativo` | Aquisição FTP operacional; fabricante, modelo instalado e atributos físicos devem ser confirmados individualmente. |
| `maws55-lppyra02` | Sensor LPPYRA02 | `sensor` | `maws55` | `ativo` | Material informado indica Delta OHM, instalação horizontal e GHI; posição física e calibração pendentes. |
| `maws55-lpnet14` | Sensor LPNET14 | `sensor` | `maws55` | `ativo` | Material informado indica Delta OHM, instalação horizontal e GHI; posição física e calibração pendentes. |
| `kstar-inv01` | Inversor KSTAR | `inversor` | `kstar` | `desconhecido` | Modelo 5KDM e estado Online em instantâneo do portal informado em 14/12/2026; estado físico atual e comunicação automática pendentes. |
| `microrrede` | Microrrede do laboratório | Sistema lógico, não equipamento físico | `microrrede` | `planejado` | Ainda não construída; composição e topologia não confirmadas. |

Não registrar os quatro inversores PHB como fisicamente ativos sem confirmação individual. Quando o único suporte for relatório agregado ou histórico, manter `estado_cadastro: desconhecido`. O estado `ativo` da usina não se propaga automaticamente para seus inversores.

## Evidências relatadas em 14/12/2026

Os dados abaixo foram apresentados pelo usuário como evidências obtidas em 14/12/2026. Como os documentos, capturas e etiquetas de origem não foram anexados ou referenciados no repositório nesta atualização, a classificação inicial é `informado_usuario`; isso não equivale a `confirmado_documento`, `confirmado_sistema` ou `confirmado_campo`. Quando a fonte original for arquivada de forma segura, registrar sua referência, data, versão e, quando apropriado, hash. Números de série, IPs, credenciais e outros dados restritos não devem ser incluídos.

### Usina PHB e arranjos

| Atributo | Valor informado | Classificação e ressalva |
|---|---:|---|
| Modelo documental dos módulos | Jinko JKM330M-72-V | `informado_usuario`; etiqueta e associação física ainda não verificadas em campo. |
| Quantidade documental | 425 módulos | `informado_usuario`; distribuição física a confirmar. |
| Potência unitária | 330 Wp | `informado_usuario`; datasheet aplicável ainda deve ser referenciado. |
| Potência DC STC calculada | 140,25 kWp | `inferido` por cálculo aritmético a partir dos valores informados: 425 × 330 Wp = 140.250 Wp. É a melhor estimativa documental disponível, não medição de campo. |
| Potência AC nominal total | 119 kW | `informado_usuario`; valor AC agregado, distinto dos 140,25 kWp DC STC. |
| Inclinação | 12° | `informado_usuario`; geometria física dos arranjos pendente de levantamento. |
| Azimute | 0° Norte | `informado_usuario`; convenção e correspondência física ainda precisam de referência. |

Distribuição documental informada; a soma dos módulos é 425 e a soma das
potências DC calculadas é 140,25 kWp. Esses dados não confirmam em quais
telhados os equipamentos ou módulos estão fisicamente instalados.

| Ativo lógico | Modelo documental informado | Módulos | Potência DC STC calculada |
|---|---|---:|---:|
| `phb-inv01` | PHB35K-MT | 128 | 42,24 kWp |
| `phb-inv02` | PHB35K-MT | 128 | 42,24 kWp |
| `phb-inv03` | PHB35K-MT | 112 | 36,96 kWp |
| `phb-inv04` | PHB14K-DT, conforme interpretação documental adotada | 57 | 18,81 kWp |

A associação entre inversores, telhados, strings e módulos permanece
`pendente_confirmacao` e exige diagrama ou inspeção autorizada. A interpretação
documental do modelo do INV04 não é confirmação física.

A classificação de potência deve permanecer explícita:

- 119 kW é potência AC nominal total informada, não potência DC instalada.
- 29 módulos de 330 Wp representam 9,57 kWp DC STC (29 × 330 Wp).
- 140,25 kWp é a melhor estimativa documental da potência DC STC, calculada a
  partir de 425 módulos de 330 Wp.
- Preservar a ressalva sobre divergências entre a documentação disponível e o
  TCC; não declarar que a divergência foi resolvida sem revisar as fontes
  originais.

Instantâneo do portal PHB relatado para 14/12/2026:

| Informação exibida | Valor | Classificação |
|---|---:|---|
| Dispositivos com estado Running | 4 | `informado_usuario` sobre instantâneo do portal; não confirma estado físico permanente. |
| Potência instantânea conjunta | 87,04 kW | `informado_usuario`; valor momentâneo, não potência instalada nem série histórica. |
| Energia diária conjunta exibida | 355,70 kWh | `informado_usuario`; leitura exibida no instantâneo, não total histórico validado independentemente. |

Não propagar o estado Running aos atributos permanentes dos quatro inversores
nem inferir, a partir desse instantâneo, associação física ou disponibilidade
contínua.

### KSTAR e arranjo associado

| Atributo | Valor informado | Classificação e ressalva |
|---|---|---|
| Modelo no portal | 5KDM | `informado_usuario` sobre portal; confirmar pela etiqueta e documentação do equipamento instalado. |
| Potência AC nominal exibida | 5 kW | `informado_usuario`; dado de portal, não confirmação de etiqueta/datasheet. |
| Estado no instantâneo de 14/12/2026 | Online | `informado_usuario`; estado momentâneo, não prova continuidade desde datas anteriores. |
| Endereço de comunicação exibido | 1 | `informado_usuario`; não afirmar que seja endereço físico Modbus. |
| Latitude cadastrada | -20.198010 | `informado_usuario` sobre cadastro do portal; referência geográfica, não posição física verificada. |
| Longitude cadastrada | -40.217787 | `informado_usuario` sobre cadastro do portal; referência geográfica, não posição física verificada. |
| Localização cadastrada | Serra, Espírito Santo | `informado_usuario`. |

Arranjo associado, informação preliminar:

- Quantidade de módulos: 14, `informado_usuario`; quantidade e ligação física
  permanecem `pendente_confirmacao`.
- Marca, modelo e potência DC STC dos módulos: desconhecidos,
  `pendente_confirmacao`.
- PV2 provavelmente conectado aos módulos: `inferido`, ainda sem diagrama ou
  inspeção física.
- Não presumir que os módulos KSTAR sejam iguais aos módulos PHB.
- Não inferir que PV1, PV2 e PV3 sejam MPPTs independentes.

A fonte de relatórios KSTAR disponível termina em 30/10/2026 (`confirmado_sistema`
quanto à cobertura do arquivo consultado). O estado Online no instantâneo do
portal de 14/12/2026 foi relatado separadamente; portanto, não afirmar que o
equipamento permaneceu offline desde 30/10/2026.

### Sensores MAWS55

O material técnico apresentado foi relatado pelo usuário; a referência
documental específica ainda deve ser adicionada. Os atributos abaixo ficam
classificados como `informado_usuario` até que o documento original seja
referenciado e sua aplicabilidade ao equipamento instalado seja confirmada.

| Ativo | Atributo informado | Classificação e pendência |
|---|---|---|
| `maws55-lppyra02` | Piranômetro principal; fabricante indicado Delta OHM; instalação horizontal indicada; grandeza GHI indicada | `informado_usuario`; posição física, nivelamento, unidade, certificado e fator de calibração pendentes. |
| `maws55-lpnet14` | Radiômetro secundário; fabricante indicado Delta OHM; instalação horizontal indicada; medição GHI indicada no material | `informado_usuario`; função, posição física, nivelamento, unidade, certificado e fator de calibração pendentes. |

O material informa ausência de sensor POA instalado no plano dos módulos
(`informado_usuario`). Essa informação não foi verificada por inspeção
metrológica independente. Certificados e fatores de calibração de ambos os
sensores permanecem `pendente_confirmacao`. GHI não deve ser tratada como POA.

### Decisões científicas relacionadas

- Manter 140,25 kWp como melhor estimativa documental de potência DC STC PHB,
  com classificação `inferido` por cálculo sobre entradas `informado_usuario`.
- O `PR_GHI_experimental_v1` mantém o padrão anterior de 140,0 kWp até decisão
  explícita e revisão da metodologia; este cadastro não altera parâmetros ou
  cálculos do PR.
- A diferença entre 140,0 e 140,25 kWp é aproximadamente 0,1786% em termos
  relativos, usando 140,0 kWp como referência; não são 0,1786 pontos
  percentuais de PR.
- A modelagem POA é uma frente experimental separada. Parâmetros disponíveis
  como informação relatada: inclinação PHB 12°, azimute 0° Norte, coordenadas
  cadastradas no portal KSTAR e indicação de GHI pelos sensores. Coordenadas,
  geometria, identidade funcional dos sensores e calibração ainda requerem
  validação das fontes.
- Não declarar PR oficial e não implementar `pvlib` com base somente nestas
  informações.

### Rastreabilidade e atualização

Para as informações deste registro, a origem atualmente disponível é a
declaração do usuário referente a materiais e instantâneos de 14/12/2026. A
referência específica (arquivo, versão, página, captura ou etiqueta), hash e
data de validação independente permanecem pendentes. Não classificar esses
dados como `confirmado_campo`; atualizar a classificação somente após revisar
a evidência correspondente.

Exemplo documental conservador para a MAWS55:

```yaml
- equipamento_id: maws55
  nome_exibicao: Estação meteorológica MAWS55
  tipo_ativo: estacao_meteorologica
  fonte_sistema: maws55
  estado_cadastro: ativo
  fabricante:
    valor: null
    confirmacao: pendente_confirmacao
    evidencia: null
  modelo:
    valor: null
    confirmacao: pendente_confirmacao
    evidencia: null
  local_instalacao:
    valor: IFES Campus Serra
    confirmacao: confirmado_sistema
    evidencia: Aquisição operacional associada à estação do projeto
  protocolo:
    valor: FTP
    confirmacao: confirmado_sistema
    evidencia: Pipeline de aquisição MAWS55 operacional
  somente_leitura: true
  observacoes:
    - Fabricante e modelo instalado não são inferidos pelo nome MAWS55.
```

## Relações entre ativos

Relações controladas:

```text
contem
pertence_a
mede
comunica_com
conectado_a
agrega_dados_de
controla
substitui
```

Cada relação também precisa de estado de confirmação, evidência quando confirmada e validade temporal quando aplicável.

| Origem | Relação | Destino | Estado/observação |
|---|---|---|---|
| `usina-phb` | `contem` | `phb-inv01` | `inferido`; associação física pendente. |
| `usina-phb` | `contem` | `phb-inv02` | `inferido`; associação física pendente. |
| `usina-phb` | `contem` | `phb-inv03` | `inferido`; associação física pendente. |
| `usina-phb` | `contem` | `phb-inv04` | `pendente_confirmacao` física. |
| `phb-datalogger` | `agrega_dados_de` | `phb-inv01` | `pendente_confirmacao`. |
| `maws55-lppyra02` | `pertence_a` | `maws55` | `confirmado_sistema`; vínculo lógico da estação. |
| `maws55-lpnet14` | `pertence_a` | `maws55` | `confirmado_sistema`; vínculo lógico da estação. |
| `kstar-inv01` | `pertence_a` | `ifes-serra` | `confirmado_documento` pelo contexto institucional. |

Relações PHB inferidas descrevem somente uma composição lógica sugerida pelos relatórios; não confirmam equipamento instalado nem operação atual. A relação `microrrede` `contem` `kstar-inv01` não é uma relação ativa e não deve ser registrada como tal enquanto a microrrede não existir e o vínculo não for confirmado.

## Dados pendentes

| Ativo | Informação pendente | Como confirmar | Fase relacionada |
|---|---|---|---|
| `usina-phb` | Referência documental da quantidade/modelo dos módulos, potência AC agregada e estimativa DC STC; revisar divergências do TCC | Projeto, datasheet e documentos originais | Fase 8/10 |
| `phb-inv01` a `phb-inv04` | Confirmar modelos por etiquetas/datasheet e associar fisicamente inversores, telhados, strings e módulos | Etiquetas, projeto e diagrama | Fase 8 |
| `phb-datalogger` | Modelo e protocolo | Visita técnica ou manual | Fase 8 |
| `arranjo-phb` | Confirmar módulos por string, geometria e associação aos inversores; revisar divergências do TCC | Etiquetas, projeto e inspeção autorizada | Fase 8/10 |
| `maws55-lppyra02` | Posição, orientação, nivelamento, função GHI e calibração | Manual, visita e certificado | Fase 10 |
| `maws55-lpnet14` | Posição, orientação, nivelamento, função GHI e calibração | Manual, visita e certificado | Fase 10 |
| `kstar-inv01` | Confirmar modelo 5KDM, protocolo, endereço físico, mapa oficial e estado fora do instantâneo | Etiqueta, manual e teste autorizado | Fase 9 |
| `arranjo-kstar` | Confirmar existência, marca/modelo, 14 módulos, ligação PV2 e potência DC STC | Etiquetas, diagrama e inspeção autorizada | Fase 9/10 |
| `microrrede` | Ativos e topologia | Projeto físico | Fase 9 |

## Regras de atualização

- Criar ou alterar entradas somente com necessidade identificada e evidência registrável.
- Preservar valores desconhecidos como nulos com `pendente_confirmacao`; não completar por analogia com outro equipamento.
- Não converter inferências em confirmações sem nova evidência.
- Ao mudar um atributo, fechar a validade do registro anterior com `valido_ate` e manter seu estado como histórico; registrar o novo valor e sua própria evidência.
- Não reutilizar IDs nem apagar um ativo substituído ou desativado; registrar a substituição e manter a relação `substitui`, quando confirmada.
- Atualizar o estado operacional somente com evidência apropriada; zeros, lacunas de telemetria ou ausência de comunicação isoladamente não comprovam falha, desativação ou ausência física.
- Não publicar credenciais, números de série ou endereços de rede sem necessidade e autorização.
- Mudanças neste cadastro documental não autorizam escrita ou comando em equipamentos.

## Uso futuro na ingestão

O contrato de ingestão deverá referenciar o cadastro por `equipamento_id`. Cada leitura automática futura deverá conter ou resolver os campos:

```text
fonte
equipamento_id
timestamp_utc
variavel
valor
unidade
qualidade
origem_transacao
ingerido_em
```

O cadastro descreve ativos; o contrato de ingestão descreve leituras. Não misturar no cadastro:

- Detalhes de cada medição;
- Credenciais;
- Volumes de leituras;
- Estados transitórios como “online” ou “gerando”.

Estados transitórios pertencem à telemetria ou aos eventos, não aos atributos permanentes do cadastro. Aquisições futuras devem permanecer somente leitura.

## Critérios para implementação

A primeira versão será um cadastro documental versionado. Nenhuma tabela nova ou migração será criada nesta etapa.

A persistência futura somente será considerada se houver necessidade real de múltiplos adaptadores automáticos, joins frequentes, validade temporal consultável, gestão por interface ou inventário operacional dinâmico. Se necessária, usar a migração `011` ou posterior; não editar migrações anteriores.

O D.1 está concluído quando este documento mantiver identificadores estáveis, tipos, campos, estados por atributo, ativos conhecidos, relações, pendências, regras de atualização, separação entre cadastro e telemetria, referência futura pelo contrato de ingestão e a decisão explícita de não persistir em banco nesta etapa.
