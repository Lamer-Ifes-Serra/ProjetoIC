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
| `inferido` | Deduzido pelo comportamento, ainda sem prova oficial. |
| `pendente_confirmacao` | Informação desconhecida ou insuficiente. |
| `nao_aplicavel` | Campo não aplicável ao tipo de ativo. |
| `historico` | Informação válida anteriormente, mas que não representa o estado atual. |

Uma informação confirmada deve indicar sua fonte de evidência. Para dados desconhecidos, use `valor: null`, `confirmacao: pendente_confirmacao` e `evidencia: null`. Não use zero, texto vazio ou um valor provável como substituto para desconhecido.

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
| `phb-inv01` | Inversor PHB INV01 | `inversor` | `phb` | `desconhecido` | ID lógico; associação física e estado operacional não confirmados por este cadastro. |
| `phb-inv02` | Inversor PHB INV02 | `inversor` | `phb` | `desconhecido` | ID lógico; associação física e estado operacional não confirmados por este cadastro. |
| `phb-inv03` | Inversor PHB INV03 | `inversor` | `phb` | `desconhecido` | Zeros históricos de geração não confirmam falha nem desativação. |
| `phb-inv04` | Inversor PHB INV04 | `inversor` | `phb` | `desconhecido` | Existência indicada logicamente; dados e associação física pendentes. |
| `phb-datalogger` | Datalogger da usina PHB | `datalogger` | `phb` | `desconhecido` | Modelo e topologia pendentes. |
| `maws55` | Estação meteorológica MAWS55 | `estacao_meteorologica` | `maws55` | `ativo` | Aquisição FTP operacional; fabricante, modelo instalado e atributos físicos devem ser confirmados individualmente. |
| `maws55-lppyra02` | Sensor LPPYRA02 | `sensor` | `maws55` | `ativo` | Posição, função geométrica e calibração pendentes. |
| `maws55-lpnet14` | Sensor LPNET14 | `sensor` | `maws55` | `ativo` | Posição, função geométrica e calibração pendentes. |
| `kstar-inv01` | Inversor KSTAR | `inversor` | `kstar` | `desconhecido` | Histórico de dados disponível; comunicação automática e estado físico atual pendentes. |
| `microrrede` | Microrrede do laboratório | Sistema lógico, não equipamento físico | `microrrede` | `planejado` | Ainda não construída; composição e topologia não confirmadas. |

Não registrar os quatro inversores PHB como fisicamente ativos sem confirmação individual. Quando o único suporte for relatório agregado ou histórico, manter `estado_cadastro: desconhecido`. O estado `ativo` da usina não se propaga automaticamente para seus inversores.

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
| `usina-phb` | Potência DC STC | Projeto ou datasheet | Fase 10 |
| `phb-inv01` a `phb-inv04` | Fabricante, modelo e associação física | Etiquetas e diagrama | Fase 8 |
| `phb-datalogger` | Modelo e protocolo | Visita técnica ou manual | Fase 8 |
| `maws55-lppyra02` | Posição, orientação e calibração | Visita técnica ou certificado | Fase 10 |
| `maws55-lpnet14` | Posição, orientação e calibração | Visita técnica ou certificado | Fase 10 |
| `kstar-inv01` | Modelo, protocolo e estado atual | Etiqueta, manual ou portal | Fase 9 |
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
