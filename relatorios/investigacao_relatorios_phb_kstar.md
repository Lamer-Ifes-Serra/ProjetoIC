# Investigação dos relatórios PHB e KSTAR

## PHB: `inversores_ativos` e `inversores_total`

A comparação entre o CSV normalizado e o banco operacional confirmou que ambos
possuem 10.334 registros com `inversores_ativos = 3`, com os mesmos totais e
cruzamentos. No banco, valores históricos nulos de `inversores_ativos` são
mantidos como `NULL`; na comparação agregada com o CSV, eles correspondem à
categoria zero apresentada no arquivo normalizado.

O relatório de qualidade registra 10.958 linhas com total igual a 3. Essa
contagem se refere ao denominador observado em `modo_texto`, armazenado em
`inversores_total`, e não ao número de inversores ativos.

Cruzamento observado:

| Modo | Registros |
|---|---:|
| `3/3` | 8.137 |
| `3/4` | 2.197 |
| `0/3` convertido para `NULL/3` antes de 2025 | 2.442 |
| `0/3` preservado como `0/3` | 218 |
| `1/3` | 40 |
| `2/3` | 121 |

Assim, a diferença de 624 entre 10.958 e 10.334 não representa perda de dados.
Ela resulta da sobreposição entre 2.821 registros com total 3 e ativos diferente
de 3 e 2.197 registros com ativos 3 e total 4.

Não foram encontradas linhas com ativos 4 e total 3.

Interpretação e decisão:

- `inversores_total` acompanha o denominador de `modo_texto` e representa o
  total visto/declarado pelo relatório. A análise não confirma se o denominador
  representa equipamentos cadastrados, equipamentos reconhecidos pelo portal
  ou outra regra interna.
- `inversores_ativos` acompanha o numerador de `modo_texto`. Zeros anteriores
  a 2025 podem aparecer como `NULL` no banco pela regra histórica observada.
  Esse campo não identifica individualmente qual inversor estava ativo ou
  ausente.
- O subconjunto `3/4` (2.197 registros) permanece como indicador para
  investigação e não gera alarme automático.
- O modo `3/3` aparece em 8.137 registros e pode ocorrer com potência alta,
  incluindo máximo próximo de 102 kW; portanto, não representa simplesmente
  baixa geração.

## Achados de consistência dos arquivos PHB e KSTAR

- Pacote `_v2`: 15 arquivos continham dados de outro dia.
- Divergências de UTC: 61 registros PHB e 73 KSTAR, totalizando 134.
- Duplicatas unificadas: 203 PHB e 1.169 KSTAR.
- Conflitos de valores: zero.
- O ZIP normalizado não contém arquivos PNG/JPG, capturas do portal, PDF, XLSX
  ou tarifas.

## Diferenças contra o portal

As referências históricas citam diferenças em outubro/2025 e março, junho e
julho/2026. A busca no Git encontrou essas referências no Plano Mestre, mas não
os totais do portal usados na comparação. A busca por nomes de planilhas
consolidadas fora de arquivos compactados também não encontrou resultados.
O filtro aplicado ao inventário CSV anterior retornou zero candidatos: aquele
inventário não incluiu os ZIPs anuais cujos nomes usam identificadores com
timestamp, sem os termos pesquisados. A descoberta desses ZIPs veio da busca
direta por arquivos compactados; o CSV de inventário foi mantido inalterado.

As planilhas foram localizadas dentro de ZIPs anuais em `C:\Users\katin\Downloads`.
Os metadados abaixo vêm das entradas do ZIP; os arquivos não foram extraídos nem
abertos. Os hashes SHA-256 foram calculados em fluxo diretamente das entradas,
sem executar macros.

| Fonte | Período | Arquivo dentro do ZIP | Tamanho | Modificação da entrada | SHA-256 |
|---|---|---|---:|---|---|
| PHB* | 2025-10 | `2025/10 - OUTUBRO/CONSOLIDADO_SOLARoutubro.xlsx` | 89.183 B | 2026-08-04 12:21:54 | `57012D5054007E8AF6DFBDD8197F30C6AE307C3EA5B927B25BB4A022B6A0AE3E` |
| PHB | 2026-03 | `2026/3 - MARÇO/CONSOLIDADO_SOLAR_Março.xlsx` | 87.151 B | 2026-08-04 12:25:18 | `40C01488E82ABCE4763529114407845C40856E983E8BF77F43DA5F9D1E168987` |
| PHB | 2026-06 | `2026/6 - JUNHO/CONSOLIDADO_SOLAR_junho.xlsx` | 75.148 B | 2026-08-04 12:26:12 | `C981E6271ED904F38100B4802F45C3C41C946FC3726EDC6D6C4BCC8592536B2E` |
| PHB | 2026-07 | `2026/7 - JULHO/CONSOLIDADO_SOLAR_PHB_1.xlsx` | 79.043 B | 2026-08-27 13:54:02 | `A84539B79B63230BED523D2AF3F6A27EF09EC9A206AF7ED6BC73406731FDB1B6` |
| KSTAR | 2026-07 | `2026/07 - Julho 2026/CONCATENADO_GERA_SOLAR_KSTAR.xlsx` | 75.939 B | 2026-09-21 12:17:24 | `28ECF5C6BDDFF31EED49129FC957DA7DBAA3DC02B90C132D3A9F97BAAED5355D` |

Cada planilha está no ZIP indicado abaixo; os caminhos dos membros são
relativos à raiz do respectivo arquivo compactado:

| ZIP | Tamanho | Modificação | SHA-256 | Conteúdo relevante |
|---|---:|---|---|---|
| `C:\Users\katin\Downloads\2025-20261112T170532Z-1-001.zip` | 3.133.733 B | 2026-11-13 14:25:16 | `A835F039897041505FBCE59AFD2F7CB0DCC3BD7EE81BDAC1B41C8DFA23BCBCD2` | Relatórios diários PHB e consolidados de agosto a dezembro/2025 |
| `C:\Users\katin\Downloads\2026-20261112T170533Z-1-001.zip` | 3.059.423 B | 2026-11-13 14:25:14 | `114247144006A8D284E825746788B8D1CED4AEDD66EF97201F4D95C83C2CA231` | Relatórios diários PHB e consolidados de janeiro a outubro/2026 |
| `C:\Users\katin\Downloads\2026-20261112T170523Z-1-001.zip` | 3.186.883 B | 2026-11-13 14:25:14 | `A9BE9D35A30E309D1DC11C7300944E0303211EEB75098CC2278E44B7999F3CFA` | Arquivos KSTAR e consolidados de julho a outubro/2026 |

*A classificação de outubro/2025 como PHB é inferida pelos arquivos diários
`PROCESSED_IFES_SOLAR_PHB_*.xlsx` no mesmo diretório do consolidado. Os arquivos
consolidados PHB de março, junho e julho/2026 também estão junto dos relatórios
diários PHB correspondentes.

Também foi localizado o ZIP anual KSTAR
`C:\Users\katin\Downloads\2025-20261112T170521Z-1-001.zip`: 4.825.438 B,
modificado em 2026-11-13 14:25:18, SHA-256
`99D129846681EAE676923663A220B1A9E4F681B1A841E321F4EFFBEC96BD4D91`. Ele
contém 364 planilhas XLSX com arquivos diários nos doze meses de 2025.

As três cópias encontradas de `normalizados_2022_2026_v2.zip` — em `C:\dev` e
em `C:\Users\katin\Downloads` (duas cópias) — têm 3.592.696 B e o mesmo SHA-256:
`5E90210ABC707D6A49B462DD2F27A00EFD085E058BEE7653AC553BC515D8568D`. Cada
cópia contém somente `normalizado_phb.csv`, `normalizado_kstar.csv`,
`relatorio_qualidade.md` e `relatorio_qualidade.json`.

### Capturas e relatórios do portal já disponíveis

Foram encontradas capturas na pasta
`C:\Users\katin\OneDrive\Imagens\Screenshots`:

| Fonte | Caminho | Tamanho | Modificação | SHA-256 | Conteúdo visível |
|---|---|---:|---|---|---|
| KSTAR | `Captura de tela 2026-09-21 130408.png` | 86.675 B | 2026-09-21 13:04:08 | `92DB53BFF9C0744EC24849DC5DAC54D71B1036CB65C83EFEA0F9B2569C223E88` | Visão geral do portal |
| KSTAR | `Captura de tela 2026-09-21 130450.png` | 17.204 B | 2026-09-21 13:04:50 | `DCEB9339C25F0291D4DD9B980F7A47ABFCF14A08784B6EFF60FE99C2C90E0CC8` | Dispositivo 5KDM e potência nominal de 5 kW |
| PHB | `Captura de tela 2026-09-21 134503.png` | 194.674 B | 2026-09-21 13:45:03 | `B889D8AF0053A28B5F9EAB929DBAC26E1E15BA06FCA77B885B86FD5CC7BC5B44` | Lista de alarmes, incluindo eventos de junho/2026 |
| PHB | `Captura de tela 2026-09-21 134945.png` | 1.108.486 B | 2026-09-21 13:49:45 | `BCEA641E7F7699F409AD8955BECCA87CE07732931A50B9C80EBF7D802D260E0D` | Data Comparison Results selecionado para 09/2026 |

As capturas confirmam que há telas do portal, mas não mostram os totais
comparativos de outubro/2025, março/2026, junho/2026 ou julho/2026.

O repositório também contém seis exportações XLSX PHB em
`C:\Users\katin\OneDrive\Desktop\ProjetoIC\dados\brutos\usina_powerstation`.
São relatórios de operação para dois dias e relatórios estatísticos `ALL`:

| Fonte | Período/tipo | Arquivo | Tamanho | Modificação | SHA-256 |
|---|---|---|---:|---|---|
| PHB | Usina, operação 2025-09-22 | `Relatório de operação da usina(20250922)_2102821090552160258.xlsx` | 21.357 B | 2026-10-27 13:30:24 | `4A898918E55AE7F57F7970141A77BFCD2C8BBC6050CEC1222B0BE4C934375DCD` |
| PHB | Usina, operação 2026-09-22 | `Relatório de operação da usina(20260922)_2102810017891590146.xlsx` | 12.380 B | 2026-10-27 13:30:24 | `F70C89FDBB80F7D4784FB61E134DF6B01A665B650B1C2A6BC623B87E47A94459` |
| PHB | Inversores, operação 2025-09-22 | `Relatório de operação do inversor(20250922)_2102820429567598594.xlsx` | 36.936 B | 2026-10-27 13:30:24 | `7AFADCECD39649FE52194546FFBCEB21E1586784131E8C8FCA04E54FD9C7574B` |
| PHB | Inversores, operação 2026-09-22 | `Relatório de operação do inversor(20260922)_2102810434427920385.xlsx` | 22.050 B | 2026-10-27 13:30:24 | `62BCA601ECF67C77EF88BE2D7E1AC67844E6D12E77BEDFDAE5B2ABA345F8754C` |
| PHB | Usina, estatístico `ALL` | `Relatório estatístico da usina(ALL)_2102809734264365058.xlsx` | 7.863 B | 2026-10-27 13:30:24 | `CD4112CF59E209D46E2BB6C0A05E0295F763C2900DC0A6DE17D12F5B0383085A` |
| PHB | Inversores, estatístico `ALL` | `Relatório estatístico do inversor(ALL)_2102810305633427458.xlsx` | 8.310 B | 2026-10-27 13:30:24 | `72DCF65EA12811A97DDF972F26E20C9D57C747B1AEE62C9C89193497F3432A22` |

Esses seis arquivos não correspondem aos consolidados mensais citados acima.

### Inspeção estrutural e comparação PHB

Os quatro consolidados PHB têm uma aba (`Sheet1`) e dez colunas: horário local
UTC-3, UTC, modo de operação, três correntes AC, energia (kWh), potência (W),
temperatura e arquivo de origem. São linhas de leituras, não uma tabela com um
total mensal explícito. Nenhuma das planilhas contém fórmulas; portanto, não há
valores de fórmulas em cache a comparar com `data_only=True`.

Os arquivos e ZIPs passaram na validação de estrutura ZIP. A comparação foi
feita em memória, sem extrair ou salvar as planilhas. O banco foi consultado com
`mode=ro`.

| Período | Arquivo de referência | Métrica | Valor na planilha | Valor no banco | Diferença | Unidade | Conclusão |
|---|---|---|---:|---:|---:|---|---|
| 2025-10 | `CONSOLIDADO_SOLARoutubro.xlsx` | Soma de `Energia (kwh)` / `energia_intervalo_kwh` | 16.767,5 | 16.767,5 | 0,0 | kWh | Soma coincide; valores por registro coincidem |
| 2026-03 | `CONSOLIDADO_SOLAR_Março.xlsx` | Soma de `Energia (kwh)` / `energia_intervalo_kwh` | 18.091,1 | 18.091,1 | 0,0 | kWh | Soma coincide; valores por registro coincidem |
| 2026-06 | `CONSOLIDADO_SOLAR_junho.xlsx` | Soma de `Energia (kwh)` / `energia_intervalo_kwh` | 13.146,5 | 13.146,5 | 0,0 | kWh | Soma coincide; valores por registro coincidem, mas o dia 29 está ausente |
| 2026-07 | `CONSOLIDADO_SOLAR_PHB_1.xlsx` | Soma de `Energia (kwh)` / `energia_intervalo_kwh` | 15.319,8 | 15.319,8 | 0,0 | kWh | Soma coincide; valores por registro coincidem |

Verificações de cobertura e igualdade:

| Período | Registros na planilha / banco | Timestamps e energia, potência e modo iguais | Dias com registros | Potência máxima na planilha / banco |
|---|---:|---|---:|---:|
| 2025-10 | 1.651 / 1.651 | 1.651; nenhuma diferença | 31/31 | 115.052,9 / 115.052,9 W |
| 2026-03 | 1.608 / 1.608 | 1.608; nenhuma diferença | 31/31 | 108.293,3 / 108.293,3 W |
| 2026-06 | 1.378 / 1.378 | 1.378; nenhuma diferença | 29/30; sem registros em 29/06 | 96.231,9 / 96.231,9 W |
| 2026-07 | 1.485 / 1.485 | 1.485; nenhuma diferença | 31/31 | 96.307,7 / 96.307,7 W |

Não há timestamps duplicados. Os registros sucessivos dentro das sequências
diurnas estão separados por 15 minutos; as lacunas longas são noturnas, exceto
o intervalo que atravessa o dia sem registros em 29/06/2026. A coluna UTC está
três horas à frente da coluna UTC-3.

**Conclusão do B.4.3:** a comparação entre cada planilha consolidada e o banco
foi reproduzida, com igualdade exata dos timestamps e dos campos comparados e
diferença zero nas somas de energia. Isso não reproduz, por si só, uma diferença
contra um total mensal do portal: os consolidados contêm leituras por intervalo
e as capturas disponíveis não mostram os totais oficiais dos quatro meses.
Assim, a divergência histórica contra o portal permanece sem confirmação
numérica; a comparação com o banco está reproduzida, mas a causa da diferença
alegada não está identificada. Junho/2026 também deve ser tratado como período
parcial na série local, pois não há registros em 29/06.

Nenhum CSV de dados, registro do banco ou código foi alterado. As planilhas
foram lidas em memória, sem execução de macros ou salvamento.

## KSTAR: cobertura, lacunas e comparação de julho/2026

### ZIP diário de 2025

O ZIP contém 364 planilhas diárias distribuídas pelos doze meses de 2025, mas
isso não significa cobertura de todos os dias. Falta o arquivo nomeado para
2025-10-01. Além disso, sete planilhas têm conteúdo de outra data:

| Data no nome | Data nos registros | Linhas |
|---|---|---:|
| 2025-01-04 | 2025-01-05 | 148 |
| 2025-01-29 | 2025-02-01 | 161 |
| 2025-06-17 | 2025-06-18 | 131 |
| 2025-06-29 | 2025-06-30 | 4 |
| 2025-09-01 | 2025-09-02 | 123 |
| 2025-09-08 | 2025-09-09 | 143 |
| 2025-09-12 | 2025-09-13 | 139 |

As 849 linhas dessas sete planilhas são duplicatas exatas, por timestamp e
valores, de linhas em outros arquivos; não há conflitos entre os duplicados.
O ZIP soma 49.903 linhas, das quais 49.054 timestamps são únicos. O CSV
normalizado contém esses 49.054 registros únicos. Para os registros mantidos,
os campos de medição comparados coincidem com a fonte; `hora_corrigida` indica
o ajuste de horário aplicado: 20.658 linhas foram deslocadas em três horas em
relação à coluna UTC-3 da planilha, e 28.396 não foram deslocadas.

Os oito dias civis sem registros no CSV são 2025-01-04, 2025-01-29, 2025-06-17,
2025-06-29, 2025-09-01, 2025-09-08, 2025-09-12 e 2025-10-01. Para os sete
primeiros, o arquivo disponível tem conteúdo duplicado de outro dia; para
2025-10-01, não há arquivo com esse nome. O conjunto de dias com conteúdo nos
arquivos coincide com o conjunto do CSV: não foi encontrada perda adicional
de dias entre essa fonte e a normalização.

Como indicador descritivo, considerando lacuna intradiária um intervalo maior
que 15 minutos entre leituras no mesmo dia, foram observadas 579 lacunas em
198 dias de 2025, com máximo de 387,7 minutos. A cadência da fonte é irregular;
esse limite não prova, por si só, que faltou uma leitura esperada.

### ZIP diário de 2026

O ZIP contém 288 planilhas diárias, de janeiro a outubro, e não contém arquivos
posteriores a 2026-10-30. Duas datas no nome não correspondem ao conteúdo:
`2026-02-21` contém registros de 2026-02-23, e `2026-03-20` contém registros
de 2026-03-27. As ausências de dias completos no CSV, dentro do intervalo
coberto, são 2026-02-21 e 22; 2026-03-20 a 26; 2026-05-24, 25 e 31;
2026-06-20; 2026-08-01; e 2026-09-17. Esses dias também não têm conteúdo
correspondente nos arquivos diários disponíveis.

As 22.502 linhas do CSV correspondem às 22.502 linhas dos arquivos diários.
As datas com conteúdo na fonte e no CSV coincidem. Os campos numéricos
comparados também coincidem. O modo coincide após considerar a tradução
observada de `0` para `STANDBY` e `1` para `NORMAL`; os rótulos textuais,
incluindo 17 ocorrências de `CHECKING`, já coincidem. Em 17.561 linhas
`hora_corrigida` aplica deslocamento de três horas em relação à coluna UTC-3;
nas outras 4.941, o horário local permanece igual ao da planilha.

Dentro do mesmo dia, usando o mesmo critério de intervalo maior que 15 minutos,
foram observadas 970 lacunas em 230 dias, com máximo de 529,1 minutos. Como em
2025, a amostragem irregular não permite classificar automaticamente cada
intervalo como perda de uma leitura.

O último arquivo disponível cobre 2026-10-30, das 04:45 às 07:30. O CSV e o
banco também terminam em 2026-10-30 07:30. Como não há arquivos fonte
posteriores no ZIP e o registro mais recente coincide, a ausência após esse
horário é compatível com o limite da fonte disponível; não há evidência nesta
comparação de truncamento adicional pelo processo de normalização. O dia
2026-10-31 e os meses de novembro e dezembro também não estão no ZIP.

### Consolidado KSTAR de julho/2026 versus banco

O consolidado
`2026/07 - Julho 2026/CONCATENADO_GERA_SOLAR_KSTAR.xlsx` foi lido em memória,
sem extração ou salvamento. Tem uma aba, 1.037 linhas de dados, leituras nos
31 dias de julho, timestamps locais de 2026-07-01 06:15 a 2026-07-31 17:15
e nenhuma fórmula.

| Verificação | Resultado |
|---|---|
| Registros no consolidado e em `kstar_leitura` | 1.037 / 1.037 |
| Timestamps exclusivos de qualquer lado | Nenhum |
| Timestamps, UTC, PV1–PV3, potência, modo e energias por linha | Coincidem |
| Modos no arquivo | `0`: 140 (`STANDBY`); `1`: 897 (`NORMAL`) |
| Soma de `Energy (kwh)` (energia por intervalo) | 202,38 kWh em ambos |
| `Total energy(kWh)` acumulada, primeira / última leitura | 29.680 / 29.957 kWh em ambos |

O campo `Total energy(kWh)` é acumulado, não deve ser somado linha a linha. A
variação entre a primeira e a última leitura é 277 kWh, diferente da soma de
202,38 kWh da coluna de energia por intervalo. Cada coluna coincide
individualmente entre planilha e banco, mas a relação semântica entre essas
duas métricas não foi estabelecida nesta comparação; não se deve usar essa
diferença como evidência de divergência entre as fontes.

### Decisão

A igualdade do consolidado KSTAR de julho/2026 com `kstar_leitura` foi
reproduzida. Para os arquivos diários, as datas ausentes e os conteúdos com
data divergente estão presentes na própria fonte disponível; não há evidência
de linhas únicas descartadas pela normalização neste recorte. A cobertura após
2026-10-30 permanece indisponível no ZIP examinado. Nenhum CSV, dado ou registro
do banco foi alterado.

## Modos numéricos do KSTAR

Foram analisadas as 106.081 linhas de `kstar_leitura` em modo somente leitura,
entre 2022-06-30 16:45:00 e 2026-10-30 07:30:00, usando os horários locais
armazenados.

### Regra de normalização

A regra que gerou `modo_inferido` não foi localizada no código-fonte
disponível. `pipeline/carrega_relatorios_inversores.py`, em
`_converter_kstar`, apenas converte e carrega `modo`, `modo_original` e
`modo_inferido`; não calcula nem remapeia o modo. Os materiais locais contêm o
CSV normalizado e relatórios derivados, mas não o script upstream que produziu
esses campos.

No snapshot, a associação observada é:

- `modo_original=1` com `modo='NORMAL'` e `modo_inferido=1`: 29.845 linhas;
- `modo_original=0` com `modo='STANDBY'` e `modo_inferido=1`: 4.971 linhas;
- quando `modo_original` contém texto (`NORMAL`, `STANDBY`, `CHECKING` ou
  `FAULT`), `modo` contém o mesmo texto e `modo_inferido=0`: 71.265 linhas.

Todos os registros inferidos têm `modo_original` e `potencia_w` preenchidos.
Isso descarta ausência desses campos como explicação observável para esse
subconjunto, mas não determina se a regra upstream usa o código numérico,
potência, energia, entradas PV, horário ou outra informação. A associação
acima não comprova o algoritmo nem o significado oficial dos rótulos.

### Distribuição

Os valores de `modo` e `modo_original` abaixo são apresentados literalmente
como armazenados; os textos não são tratados como nomes oficiais de estados.

| Modo (literal) | Modo original | Inferido | Registros | Potência média | Potência máxima | Período local |
|---|---|---:|---:|---:|---:|---|
| `NORMAL` | `NORMAL` | Não | 66.530 | 833,10 W | 2.625,00 W | 2024-12-01 05:05:39 a 2026-06-30 17:03:39 |
| `NORMAL` | `1` | Sim | 29.845 | 919,37 W | 2.504,33 W | 2022-06-30 16:45:00 a 2026-10-30 07:30:00 |
| `STANDBY` | `0` | Sim | 4.971 | 38,96 W | 1.411,33 W | 2022-06-30 17:00:00 a 2026-10-30 05:45:00 |
| `STANDBY` | `STANDBY` | Não | 4.625 | 0,00 W | 0,00 W | 2024-12-01 04:59:23 a 2026-06-30 17:08:43 |
| `CHECKING` | `CHECKING` | Não | 92 | 0,00 W | 0,00 W | 2024-12-01 06:28:17 a 2026-06-25 07:13:59 |
| `FAULT` | `FAULT` | Não | 18 | 0,00 W | 0,00 W | 2025-02-26 09:44:02 a 2025-05-28 16:44:11 |

`modo_inferido=1` ocorre em 34.816 de 106.081 registros (32,82%); os outros
71.265 têm `modo_inferido=0`. Não há flags nulas nem potência nula neste
snapshot.

Médias de potência das entradas PV por grupo:

| Modo (literal) | Modo original | Inferido | PV1 média | PV2 média | PV3 média |
|---|---|---:|---:|---:|---:|
| `NORMAL` | `NORMAL` | Não | 0,00 W | 846,68 W | 43,00 W |
| `NORMAL` | `1` | Sim | 0,00 W | 934,51 W | 0,00 W |
| `STANDBY` | `0` | Sim | 0,00 W | 42,55 W | 0,00 W |
| `STANDBY` | `STANDBY` | Não | 0,00 W | 0,00 W | 0,00 W |
| `CHECKING` | `CHECKING` | Não | 0,00 W | 0,00 W | 0,00 W |
| `FAULT` | `FAULT` | Não | 0,00 W | 0,00 W | 0,00 W |

### Comportamento observável

Faixas de potência por grupo (contagens):

| Modo (literal) | Original | Inferido | Zero | 0 < P < 50 W | 50 ≤ P < 500 W | 500 ≤ P < 2.500 W | ≥2.500 W |
|---|---|---:|---:|---:|---:|---:|---:|
| `NORMAL` | `NORMAL` | Não | 1.839 | 4.676 | 18.591 | 41.421 | 3 |
| `NORMAL` | `1` | Sim | 361 | 775 | 8.312 | 20.396 | 1 |
| `STANDBY` | `0` | Sim | 1.230 | 3.117 | 522 | 102 | 0 |
| `STANDBY` | `STANDBY` | Não | 4.625 | 0 | 0 | 0 | 0 |
| `CHECKING` | `CHECKING` | Não | 92 | 0 | 0 | 0 | 0 |
| `FAULT` | `FAULT` | Não | 18 | 0 | 0 | 0 | 0 |

O código original `1` aparece com potência positiva em 29.484 de 29.845
registros (98,79%). Isso permite afirmar que esse código ocorre
predominantemente com potência positiva, sem atribuir-lhe significado oficial.
O código original `0`, associado no CSV ao rótulo `STANDBY`, também tem potência
positiva em 3.741 de 4.971 registros (75,26%), com máximo de 1.411,33 W.
Portanto, nem o código `0` equivale observacionalmente a potência zero, nem a
potência sozinha explica a associação entre os campos.

Por hora local, registros com `modo_original=1` aparecem das 05h às 18h; a
potência média por hora atinge cerca de 1.415 W às 11h e cai para cerca de
1,73 W às 18h. Registros com `modo_original=0` aparecem das 04h às 18h e
incluem leituras positivas durante o período diurno. O horário descreve a
distribuição, mas não identifica o significado oficial dos códigos.

Transições entre registros consecutivos dentro do mesmo dia local (potência
média calculada na linha de destino):

| Modo anterior → modo atual | Inferido anterior → atual | Ocorrências | Potência média na transição |
|---|---|---:|---:|
| `STANDBY` → `NORMAL` | Não → Não | 3.063 | 43,48 W |
| `NORMAL` → `STANDBY` | Não → Não | 2.751 | 0,00 W |
| `STANDBY` → `NORMAL` | Sim → Sim | 2.024 | 148,94 W |
| `NORMAL` → `STANDBY` | Sim → Sim | 1.675 | 87,40 W |
| `CHECKING` → `NORMAL` | Não → Não | 91 | 51,48 W |
| `NORMAL` → `CHECKING` | Não → Não | 89 | 0,00 W |
| `STANDBY` → `CHECKING` | Não → Não | 3 | 0,00 W |
| `NORMAL` → `FAULT` | Não → Não | 1 | 0,00 W |
| `FAULT` → `STANDBY` | Não → Não | 1 | 0,00 W |

Foram contabilizadas 9.698 transições. As quatro combinações recorrentes são
alternâncias entre os rótulos armazenados `STANDBY` e `NORMAL`, tanto em grupos
inferidos quanto não inferidos. Essa recorrência não é evidência suficiente
para atribuir nomes oficiais ou gerar alarmes.

### Limitações

Não foi localizado nos materiais locais examinados o código upstream que gera
`modo_inferido`, nem manual do fabricante, mapa de registradores ou documento
oficial que defina os códigos. Assim, a regra exata de inferência permanece
pendente; seria necessário recuperar o script normalizador e a documentação da
fonte para confirmá-la.

### Decisão

- `modo_inferido` permanece indicador de qualidade, não de falha;
- nenhum código numérico é convertido em alarme;
- nenhum nome oficial é atribuído aos códigos ou rótulos sem documentação KSTAR;
- a aquisição futura deve preservar o valor original, o valor normalizado e o
  marcador de inferência.

## Matriz final de achados e decisões

| Achado | Evidência reproduzida | Classificação | Decisão |
|---|---|---|---|
| CSV PHB e banco operacional | 71.018 registros; contagens e timestamps comparados coerentes | Validado | Nenhuma correção |
| `inversores_ativos = 3` | 10.334 registros no CSV e no banco | Indicador para investigação | Não gerar alarme automático |
| `inversores_total = 3` | 10.958 registros; acompanha o denominador de `modo_texto` | Semântica oficial não confirmada | Preservar e documentar |
| Diferença líquida de 624 | Resultado da sobreposição entre 2.821 casos com `total=3, ativos≠3` e 2.197 casos `3/4` | Explicada | Não representa perda de dados |
| Casos `3/4` | 2.197 registros | Indicador para investigação | Não atribuir automaticamente ao INV04 |
| Casos `3/3` | 8.137 registros, inclusive com potência próxima de 102 kW | Comportamento observado | Não interpretar como baixa geração |
| Casos históricos `0/3` | 2.442 registros anteriores a 2025 armazenados como `NULL/3`, com potência e energia ausentes | Transformação deliberada | Manter `NULL`, sem tratar como zero operacional |
| Consolidados PHB x banco | Igualdade linha a linha em outubro/2025, março/2026, junho/2026 e julho/2026 | Validado | Nenhuma correção |
| Outubro/2025 PHB | 1.651 registros e 16.767,5 kWh iguais na planilha e no banco | Validado | Nenhuma correção |
| Março/2026 PHB | 1.608 registros e 18.091,1 kWh iguais na planilha e no banco | Validado | Nenhuma correção |
| Junho/2026 PHB | 1.378 registros e 13.146,5 kWh iguais; ausência de 29/06 na fonte e no banco | Cobertura parcial | Documentar; não preencher |
| Julho/2026 PHB | 1.485 registros e 15.319,8 kWh iguais na planilha e no banco | Validado | Nenhuma correção |
| Diferenças históricas contra o portal | Consolidados não contêm os totais mensais oficiais exibidos pelo portal | Pendente de evidência específica | Recuperar captura ou exportação contendo o total oficial |
| PHB: energia x potência | 29 e 30/06/2025 apresentam diferença diária aproximada de 79,7%; demais 525 dias têm mediana de 0,03% e P95 de 0,61% | Casos existentes validados | Manter 2 alarmes; não criar novo limiar |
| Pacote KSTAR de 2025 | Contém os 12 meses civis; oito dias sem registros no CSV | Cobertura parcial | Documentar; não preencher |
| Arquivos KSTAR com conteúdo de outro dia | Sete arquivos e 849 linhas duplicadas exatas, sem conflitos | Normalização correta | Manter deduplicação |
| KSTAR em 2026 | Fonte e CSV terminam no mesmo timestamp de 30/10/2026 | Ausência na fonte | Não inferir equipamento offline |
| Julho/2026 KSTAR | 1.037 registros do consolidado correspondem ao banco linha a linha | Validado | Nenhuma correção |
| Energia KSTAR de julho/2026 | Soma por intervalo de 202,38 kWh e variação do contador de 277 kWh | Semântica pendente | Não corrigir sem documentação oficial |
| Lacunas intradiárias KSTAR | Fonte possui amostragem irregular e granularidade mista | Não classificável automaticamente | Não gerar alarme de perda |
| `modo_inferido` | 34.816 registros, equivalentes a 32,82%; regra original não localizada | Indicador de qualidade | Não recalcular nem gerar alarme |
| Rótulo armazenado `NORMAL` | Código original 1; potência positiva em 98,79% dos casos | Comportamento observado | Não atribuir significado oficial adicional |
| Rótulo armazenado `STANDBY` | Código original 0; potência positiva em 75,26% dos casos | Semântica questionável | Preservar o valor original e não reinterpretar |
| Script gerador de `modo_inferido` | Não localizado no repositório ou nos materiais examinados | Pendência de rastreabilidade | Recuperar versão histórica ou documentação reproduzível |
| UTC divergente | 134 arquivos: 61 PHB e 73 KSTAR | Correção reproduzida pelo normalizador | Preservar marcação de qualidade |
| Conteúdo de outro dia | 15 arquivos no pacote `_v2` | Correção reproduzida pelo conteúdo | Preservar rastreabilidade |
| Leituras repetidas | 203 PHB e 1.169 KSTAR unificadas; zero conflitos de valores | Deduplicação validada | Manter regra atual |
| PNG, PDF, XLSX e tarifas | Não estão no pacote normalizado `_v2`; existem materiais externos separados | Fonte externa | Inventariar sem misturar ao pacote normalizado |

## Classificação das ações

### Nenhuma correção necessária

Não foram encontradas evidências que justifiquem alteração em:

- `normalizado_phb.csv`;
- `normalizado_kstar.csv`;
- `phb_leitura`;
- `kstar_leitura`;
- carregador PHB/KSTAR;
- normalização dos timestamps já aplicada;
- deduplicação;
- alarmes atualmente existentes.

### Documentação e rastreabilidade

Devem permanecer documentados:

- distinção entre `inversores_ativos` e `inversores_total`;
- regra histórica que transforma `0` em `NULL` antes de 2025;
- ausência de 29/06/2026 na fonte PHB;
- oito dias ausentes no KSTAR de 2025;
- encerramento da fonte KSTAR em 30/10/2026;
- correções de UTC e de conteúdo deslocado;
- indisponibilidade da regra original de `modo_inferido`.

### Pendências que exigem fonte oficial

Dependem de documentação do portal ou fabricante:

- significado oficial do numerador e denominador de `modo_texto`;
- identificação de qual inversor está ausente nos casos `3/4`;
- totais mensais oficiais do portal PHB;
- semântica de `energia_intervalo_kwh`;
- relação entre energia por intervalo e contador acumulado KSTAR;
- significado oficial dos códigos e rótulos KSTAR;
- regra original que gerou `modo_inferido`.

### Alarmes

Não serão criados automaticamente:

- `inversores_ativos_3`;
- `offline_provavel`;
- `modo_inferido`;
- lacunas intradiárias KSTAR.

Serão mantidos:

- dois alarmes PHB de `energia_diverge_da_potencia`;
- alarmes meteorológicos;
- evento informativo consolidado de correção de horário KSTAR.

## Conclusão

A investigação não encontrou evidência de perda ou corrupção introduzida pelo
normalizador final, pelo carregador ou pelo banco operacional.

As comparações reproduzidas mostraram correspondência entre os CSVs
normalizados, as planilhas consolidadas examinadas e as tabelas operacionais.

As pendências restantes são principalmente de semântica, documentação oficial
ou cobertura da fonte:

- significado dos campos PHB de ativos e total;
- totais mensais oficiais exibidos pelo portal;
- semântica temporal das energias PHB e KSTAR;
- significado oficial dos modos KSTAR;
- períodos ausentes nas fontes;
- regra original de `modo_inferido`.

Nenhum desses pontos justifica reescrever os CSVs, alterar o banco, modificar o
carregador ou criar novos alarmes.

Qualquer alteração futura deverá ser sustentada por documentação oficial,
arquivo original reproduzível ou comparação direta com uma API ou comunicação
Modbus validada.
