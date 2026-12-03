# Plano Mestre do ProjetoIC (pós-carga)

**Atualizado em:** 02/12/2026
**Responsável:** Nicolas Soares Nascimento
**Projeto:** ProjetoIC - IFES Campus Serra

Este documento substitui o antigo plano de próximos passos e os planos pós-carga anteriores. Ele é a referência ativa para o estado do ProjetoIC, as decisões técnicas, os riscos, as limitações das fontes e a ordem de trabalho.

> **Fonte única editável:** este arquivo Markdown. PDFs devem ser tratados como exportações deste documento, não como outra fonte independente.

## Como ler

**Legenda:** ✅ concluído · 🟡 parcial/em preparação · ⬜ pendente · ⚠️ requer atenção · 🗑️ legado

Princípios:

- implementação pronta não significa ativação no banco operacional;
- ausência, `NULL` e valor zero não são equivalentes;
- hipótese técnica não é tratada como fato;
- nenhuma escrita deve ser feita em inversores;
- migração aplicada nunca é alterada; mudanças posteriores entram em nova migração;
- dados agregados não substituem a granularidade original.

## Estado atual

A aquisição e a análise meteorológica estão operacionais. Os históricos PHB e KSTAR e o histórico de alarmes estão ativos no banco operacional. O dashboard reúne meteorologia, usina, KSTAR e alarmes. As principais pendências estão na aquisição automática dos inversores, na microrrede física, na validação científica das análises e na implantação do sistema.

| Área | Estado | Evidência ou lacuna |
|---|---:|---|
| Carga histórica MAWS55 | ✅ | Histórico carregado diretamente do FTP; aquisição continua ampliando a cobertura |
| Aquisição FTP MAWS55 | ✅ | Layouts de 52 e 56 valores; idempotente, retomável e agendada a cada 15 minutos |
| Lacunas da estação | ✅ | Reais e não preenchidas; contagem depende do snapshot. Em 02/12/2026 havia 104 lacunas |
| Banco e migrações 001 a 010 | ✅ | Versão: 10 no banco operacional; migração aplicada nunca é alterada; a 010 corrigiu aditivamente `temperatura_c` da PHB |
| Banco operacional fora do Git | ✅ | `dados/leituras.db` é local e ignorado; schema e migrações são versionados |
| PHB no banco | ✅ | 71.018 registros; 33.552 com `temperatura_c`; origem ainda manual por relatórios exportados |
| KSTAR no banco | ✅ | 106.081 registros; origem ainda manual por relatórios exportados |
| Histórico de alarmes | 🟡 | 107 eventos no snapshot de 02/12/2026: 104 meteorológicos, 2 PHB e 1 KSTAR; CLI idempotente; primeira execução natural da tarefa diária ainda não confirmada |
| Dashboard | ✅ | Páginas originais mais Meteorologia, Histórico PHB, Histórico KSTAR e Histórico de Alarmes validadas no banco real |
| Usina x meteorologia e PR | 🟡 | Código existente; metodologia científica ainda precisa de revisão |
| Modbus PHB | ⬜ | Sem conversor/teste físico; mapa oficial e topologia RS-485 pendentes |
| KSTAR automático / microrrede | ⬜ | KSTAR é atualmente uma fonte separada; protocolo não confirmado e microrrede ainda não construída |
| README e documentação ativa | 🟡 | README bilíngue existente; deve refletir banco versão 10, páginas novas, migrações 005 a 010 e fontes ainda manuais |
| Credencial FTP | ⚠️ | Risco aceito temporariamente; `config.env` fora do Git e varredura de segredos limpa |
| Descoberta automática do `config.env` | ⚠️ | Dívida técnica; usar `--config` absoluto no ambiente validado |
| Organização / nome institucional | ✅ | Lames Ifes Serra; slug GitHub `Lamer-Ifes-Serra`; repositório `Lamer-Ifes-Serra/ProjetoIC` |

## Estado operacional validado em 01/12/2026

| Item | Estado validado |
|---|---:|
| `PRAGMA user_version` | 10 |
| `meteorologia_15min` | 123.834 registros no snapshot; continua crescendo |
| `phb_leitura` | 71.018 registros |
| `kstar_leitura` | 106.081 registros |
| PHB + KSTAR | 177.099 registros |
| `historico_alarmes` | 106 registros |
| Integridade SQLite | `ok` |
| Aquisição MAWS55 | habilitada; última execução validada com resultado 0 |
| Backup pré-carga | `C:\dev\leituras_antes_carga_20261201_143655.db` |

### Validação do agendamento dos alarmes

A tarefa `GeracaoAlarmesProjetoIC` foi validada por execução manual e por acionamento manual no Agendador, ambos com código de saída 0.

A primeira execução natural prevista para 03/12/2026 às 00:30 não foi confirmada:

- `LastRunTime`: 02/12/2026 15:14:24;
- `LastTaskResult`: 0, referente à execução manual anterior;
- `NextRunTime`: 04/12/2026 00:30;
- o log consultado não contém execução em 03/12/2026 às 00:30.

O Windows estava iniciado desde 12/11/2026 às 16:42. O canal operacional do Agendador estava habilitado, mas não apresentou eventos da tarefa no intervalo investigado.

A causa permanece indeterminada. Condições que podem ter contribuído, mas não foram comprovadas:

- `LogonType = InteractiveToken`;
- `WakeToRun = False`;
- suspensão do computador;
- restrições de execução em bateria.

A tarefa não foi alterada. A próxima execução natural deve ser observada antes de considerar o agendamento validado de ponta a ponta.

- Log operacional: `C:\dev\logs\geracao_alarmes.log`.
- Snapshot operacional: 123.859 registros meteorológicos e 107 alarmes (104 meteorologia, 2 PHB, 1 KSTAR); `PRAGMA integrity_check=ok`.
- `AquisicaoMAWS55` permaneceu habilitada e `Ready`.

## Arquitetura operacional atual

```text
MAWS55 / FTP ------------------------------> meteorologia_15min
          |                                  ingestao_arquivos
          |                                  alarmes de lacuna
          |
Relatórios PHB normalizados --------------> phb_leitura
Relatórios KSTAR normalizados ------------> kstar_leitura
          |
          +--------------------------------> views e consultas
                                             dashboard
                                             historico_alarmes
```

A MAWS55 possui aquisição automática. PHB e KSTAR ainda dependem de arquivos baixados manualmente.

## Histórico PHB e KSTAR

O normalizador `pipeline/normaliza_relatorios_inversores.py` processou 2.695 arquivos e gerou:

- PHB: 71.018 linhas;
- KSTAR: 106.081 linhas;
- total: 177.099 linhas.

Decisões já aplicadas:

- PHB e KSTAR não foram inseridos diretamente em `leitura_15min`;
- foram criadas tabelas próprias, com chave `ts_utc` e rastreabilidade;
- granularidade original do KSTAR foi preservada;
- agregações são feitas por views e consultas;
- conflitos de timestamp usam `ON CONFLICT(ts_utc) DO NOTHING`;
- a carga foi validada em piloto, mês completo, histórico completo e banco operacional;
- a migração 010 corrigiu bancos existentes cuja versão anterior da 005 não possuía `temperatura_c`.

### Cobertura conhecida

- PHB: 2022, 2024, 2025 e 2026; sem relatórios operacionais detalhados de 2023;
- PHB em 2022 e 2024: apenas correntes AC, sem potência e energia;
- potência PHB: desde 01/01/2025;
- energia PHB por intervalo: desde 20/05/2025;
- KSTAR: 30/06/2022 a 30/10/2026, com grandes lacunas em 2023;
- KSTAR 2024: quase completo;
- KSTAR entre 01/08/2025 e 30/06/2026: horários corrigidos e marcados;
- 134 arquivos apresentaram coluna UTC incorreta e 13 arquivos continham conteúdo de outro dia; o normalizador utilizou o conteúdo confiável.

## Dados ainda faltantes e limitações das fontes

Este inventário separa:

1. dado realmente ausente;
2. dado existente apenas em relatórios manuais;
3. dado com cobertura parcial;
4. dado presente, mas com unidade, semântica ou critério de qualidade ainda não confirmado.

### MAWS55

Já existem 56 variáveis, histórico e aquisição automática. Ainda faltam:

- documentação oficial de unidades, escalas e faixas válidas de parte dos sensores;
- unidade e escala confirmadas da umidade do solo;
- significado de SPF e de `temp_int_c`;
- validação dos valores negativos de radiação IV, SPF, líquida e refletida;
- confirmação se o timestamp representa início, fim ou instante central do intervalo;
- calibração e seleção do sensor de irradiância para análises científicas;
- irradiância no plano dos módulos, POA;
- inclinação e azimute dos arranjos;
- critério mínimo de cobertura para Performance Ratio.

Variáveis sem regra validada permanecem como dados brutos. Lacunas reais não são interpoladas.

### PHB

Os dados representam a resultante da usina, não séries temporais separadas de INV01 a INV04. Ainda faltam:

- potência e energia temporal individual dos quatro inversores;
- tensões e correntes DC por string ou MPPT;
- alarmes e códigos de falha por inversor;
- tensão, corrente e frequência AC completas;
- potência reativa, fator de potência e rendimento;
- temperatura individual dos quatro equipamentos;
- associação física documentada entre INV01-INV04 e os equipamentos;
- confirmação documental definitiva do INV04;
- mapa de módulos, strings e MPPTs;
- diagrama unifilar atualizado;
- mapa oficial de registradores Modbus;
- endereços, baud rate, paridade e stop bits;
- topologia, terminação, polarização e mestre atual do RS-485.

Pendências de qualidade:

- explicar 8.516 linhas com 3 inversores ativos;
- investigar diferenças contra o portal em out/2025 e mar, jun e jul/2026;
- definir tolerância reprodutível para divergência energia x potência;
- investigar a origem dos zeros atribuídos ao INV03 entre 2020 e 2024.

Ausências antes do início da potência e da energia permanecem `NULL`, não zero.

### KSTAR

Já existem potência, energia, PV1/PV2/PV3, temperatura parcial, modos e marcadores de qualidade. Ainda faltam:

- grande parte de 2023 e alguns dias de 2024;
- dados posteriores a aproximadamente 30/10/2026;
- códigos de alarme e falha;
- grande parte da temperatura do radiador;
- energia por intervalo em toda a cobertura;
- tensão, corrente e frequência AC completas;
- potência reativa, fator de potência, rendimento e estado detalhado da rede;
- motivo de estados offline e logs de comunicação;
- protocolo oficial e mapa de registradores;
- interface física, parâmetros seriais e acesso autorizado ao datalogger;
- aquisição automática.

A ausência após 30/10/2026 não comprova equipamento offline. `offline_provavel` não deve ser gerado enquanto não houver frequência esperada de aquisição automática.

### Microrrede

A microrrede ainda não foi construída. Faltam:

- topologia AC ou DC;
- geração, cargas e armazenamento;
- controladores, conversores, proteções e pontos de medição;
- potência ativa e reativa, tensão, corrente e frequência;
- energia importada/exportada;
- estado de carga e potência de baterias, caso existam;
- modos conectado e ilhado;
- estados, alarmes, disponibilidade e estratégia de despacho;
- protocolo de comunicação e identificação temporal.

Até a construção, o KSTAR permanece uma fonte separada.

### Dados comuns ainda necessários

Cada fonte automática futura deve preservar:

- `timestamp_utc`;
- timestamp local derivado;
- origem;
- equipamento;
- variável;
- valor;
- unidade;
- qualidade;
- arquivo ou transação de origem;
- data de ingestão.

Também faltam cadastro formal dos ativos, identificação física de INV01-INV04, unidades oficiais, fatores de escala, códigos inválidos, resolução, precisão, sincronização de relógios e comportamento em perda/recuperação de comunicação.

### Resumo das lacunas por fonte

| Fonte | Dados existentes | Principal lacuna |
|---|---|---|
| MAWS55 | 56 variáveis, histórico e aquisição automática | documentação dos sensores, POA e critérios científicos |
| PHB | 71.018 registros agregados | dados individuais dos quatro inversores e aquisição automática |
| KSTAR | 106.081 registros e três entradas PV | períodos ausentes, códigos de falha, protocolo e aquisição automática |
| Microrrede | ainda não operacional | arquitetura física, equipamentos, medições e comunicação |
| Integração | banco, UTC, qualidade e dashboard | cadastro de ativos, unidades oficiais e contrato das fontes automáticas |

## Alinhamento com o Plano de Trabalho oficial

| # | Atividade oficial | Estado | O que já existe | O que falta |
|---:|---|---:|---|---|
| 1 | Pesquisa sobre comunicação, protocolos e integração | 🟢 avançada | Dicionário técnico e decisões arquiteturais | Revisão bibliográfica formal |
| 2 | Mapear comunicação de usina, estação e microrrede | 🟡 | MAWS55/FTP operacional; portais e exportações conhecidos | PHB físico/Modbus; KSTAR automático; microrrede |
| 3 | Definir dados essenciais | 🟢 | 56 variáveis, qualidade, PHB, KSTAR e alarmes | cadastro formal e dados da microrrede |
| 4 | Projetar protocolo/interface de integração | 🟡 | FTP, arquivos normalizados, banco e contrato preliminar | aquisições automáticas PHB/KSTAR e microrrede |
| 5 | Sistema web que centraliza os dados | 🟢 | dashboard validado com meteorologia, PHB, KSTAR e alarmes | deploy, monitoramento e acesso público |
| 6 | Modelo computacional da rede integrada | 🟡 | PR inicial, correlações e qualidade | revisão científica, geração esperada e modelo completo |
| 7 | Interoperabilidade e validação | 🟡 | testes, idempotência, histórico e recuperação | validar comunicações físicas futuras |
| 8 | Documentação técnica e relatórios | 🟢 | README bilíngue, relatórios e Plano Mestre | manter documentação ativa sincronizada |

## As 13 fases

| Fase | Atividades | Estado | Situação |
|---|---|---:|---|
| 1. Operacionalizar a MAWS55 | 2, 4, 7 | ✅ | carga histórica, aquisição automática, retomada, logs e validação concluídos |
| 2. Institucionalização no Git | 8 | ✅ | banco fora do Git, segredos verificados e repositório institucional |
| 3. Saneamento | 8 | ✅ | nomenclatura, estrutura e relatórios históricos contextualizados |
| 4. Documentação | 8 | ✅ | README bilíngue e documentação meteorológica atualizada |
| 5. Executar o que já existe | 5, 7 | ✅ | dashboard validado e erros de cobertura corrigidos |
| 6. Meteorologia no dashboard | 3, 5 | ✅ | consultas independentes, escalas, vento circular, precipitação acumulada, lacunas e diário |
| 7. Histórico de alarmes | 3, 5 | ✅ | ativo no banco real; 107 alarmes no snapshot de 02/12; CLI e agendamento diário ativos; critérios adicionais pendentes |
| 8. Usina e comunicação | 2, 4 | 🟡 preparação | aquisição automática bloqueada por topologia, mapa oficial, conversor e autorização |
| 9. Microrrede | 2, 3, 4 | ⬜ | KSTAR histórico integrado; aquisição automática e microrrede física pendentes |
| 10. Integração científica | 6 | 🟡 | pode avançar com dados históricos de 2025 em diante; faltam revisão de PR, POA, pvlib e geração esperada |
| 11. Interoperabilidade | 7 | 🟡 | banco e timestamps integrados; faltam unidades oficiais, cadastro dos ativos e validação das comunicações futuras |
| 12. Publicação | 5 | ⬜ | deploy, HTTPS, domínio, backup e monitoramento após estabilidade |
| 13. Relatórios dos inversores | 2, 4, 7 | ✅ | 177.099 registros ativos; migrações 005 a 010; páginas e alarmes validados |

## Decisões pendentes, riscos e regras

| Decisão ou risco | Bloqueia | Regra ou recomendação |
|---|---|---|
| Conversor, topologia e permissão PHB | Fase 8 | somente leitura; não conectar segundo mestre sem confirmar a topologia |
| Protocolo KSTAR | Fase 9 | não assumir compatibilidade com PHB/GoodWe |
| Microrrede ainda não construída | Fase 9 | preparar contrato e cadastro; não inventar dados ou arquitetura física |
| PR com 140,25 kWp | Fase 10 | confirmar marca, datasheet, inclinação e azimute |
| Senha FTP exposta anteriormente | nenhuma, risco aceito | manter `config.env` fora do Git e planejar conta exclusiva de leitura |
| Plano e README podem divergir | documentação | Markdown do Plano Mestre é a fonte editável; PDFs são exportações |

Regras permanentes:

1. Migração aplicada nunca muda. Nova estrutura entra em migração posterior; a próxima será 011 ou superior.
2. Toda operação estrutural no banco começa com backup consistente e, quando necessário, pausa breve da MAWS55.
3. Commits pequenos e temáticos; não misturar documentação, banco, dashboard e comunicação.
4. Localizar o problema real, verificar dependências, ajustar testes, aplicar a mudança mínima, validar e documentar.
5. Nunca versionar `config.env` ou `dados/leituras.db`.
6. Nada de escrita no inversor.
7. Ausência é `NULL`, não zero.
8. Granularidade original é preservada; agregações ficam em views e consultas.

# Roteiro atualizado

## Bloco A - Fechar documentação e operação

1. Confirmar que este arquivo está na `main` e adotá-lo como fonte única.
2. Atualizar `README.md` e `README.pt-BR.md` com:
   - banco versão 10;
   - migrações 005 a 010;
   - páginas Meteorologia, Histórico PHB, Histórico KSTAR e Histórico de Alarmes;
   - 71.018 registros PHB;
   - 106.081 registros KSTAR;
   - PHB e KSTAR ainda dependentes de relatórios manuais;
   - variável `PROJETOIC_RELATORIOS_DB_PATH`.
3. Manter a distinção entre o nome institucional Lames Ifes Serra e o slug GitHub `Lamer-Ifes-Serra`.
4. Tratar avisos de depreciação `use_container_width` em commit separado.

## Bloco B - Fechar pendências de dados e alarmes

1. ✅ CLI explícita para geração de alarmes implementada e mesclada.
2. ✅ Geração idempotente agendada diariamente às 00:30; sem alterar a tarefa MAWS55.
3. Manter `modo_inferido` como indicador de qualidade, salvo critério posterior.
4. Não gerar `offline_provavel` enquanto a aquisição KSTAR for manual.
5. Não gerar `inversores_ativos_3` como falha antes de confirmar seu significado.
6. Definir metodologia para divergência energia x potência da PHB.
7. Investigar:
   - 8.516 linhas PHB com 3 inversores ativos;
   - diferenças contra o portal;
   - períodos ausentes do KSTAR;
   - modo numérico do KSTAR;
   - PNG, PDF e tarifas do ZIP de 12 meses.
8. Registrar sempre o snapshot usado na contagem de lacunas.

## Bloco C - Avançar na Fase 10

1. Limitar análises de potência PHB a 01/01/2025 em diante.
2. Limitar análises de energia PHB a 20/05/2025 em diante.
3. Revisar a metodologia de PR:
   - GHI x POA;
   - sensor e calibração;
   - potência instalada;
   - período diurno;
   - cobertura mínima;
   - tratamento de lacunas;
   - unidades.
4. Confirmar marca, modelo e datasheet dos módulos.
5. Registrar inclinação e azimute dos arranjos.
6. Implementar posição solar e geração esperada com `pvlib`.
7. Comparar potência esperada com PHB apenas no período válido.
8. Analisar desvios, anomalias e dias meteorologicamente semelhantes.
9. Nunca interpretar ausência de potência anterior a 2025 como geração zero.

## Bloco D - Preparar aquisições futuras sem depender do protocolo disponível

1. Criar cadastro lógico de ativos com identificador, fabricante, modelo, local, potência, protocolo, endereço e data de instalação.
2. Definir contrato comum de ingestão com UTC, origem, equipamento, variável, unidade, valor, qualidade e referência.
3. Criar interfaces de software sem inventar registradores:
   - `FontePHB`;
   - `FonteKSTAR`;
   - `FonteMicrorrede`.
4. Preservar granularidade, idempotência e rastreabilidade.
5. Fazer agregação apenas em views e consultas.
6. Reservar mudanças estruturais para migração 011 ou superior.

## Preparação paralela da Fase 8 - PHB e RS-485

Mesmo sem conversor:

1. confirmar modelos dos inversores e datalogger;
2. obter diagrama unifilar;
3. desenhar a topologia RS-485;
4. identificar A, B e GND;
5. verificar terminação e polarização;
6. confirmar mestre ativo;
7. obter mapa oficial de registradores;
8. confirmar endereços e parâmetros seriais;
9. obter autorização formal para leitura;
10. definir teste somente leitura e plano de rollback.

Não conectar segundo mestre sem confirmar a topologia. Não executar escrita no inversor.

## Preparação paralela da Fase 9 - KSTAR e microrrede

Antes da microrrede:

1. tratar KSTAR como fonte separada;
2. obter modelo, protocolo e mapa oficiais;
3. mapear datalogger e interfaces;
4. não assumir compatibilidade com PHB;
5. documentar cobertura e períodos ausentes.

Depois da construção:

1. cadastrar equipamentos;
2. mapear pontos de medição;
3. definir topologia e controlador;
4. integrar estados, potência, energia e alarmes;
5. validar modos conectado e ilhado;
6. usar o contrato comum de ingestão.

## Próximos passos, nesta ordem

1. Confirmar este Plano Mestre e sua fonte única na `main`.
2. Atualizar os READMEs para o estado operacional da versão 10.
3. Definir formalmente que `modo_inferido` permanece indicador de qualidade, e não alarme automático.
4. Fechar os critérios pendentes de alarmes e qualidade.
5. Investigar diferenças dos relatórios e materiais adicionais do ZIP.
6. Criar cadastro lógico dos ativos e contrato das futuras fontes.
7. Iniciar a Fase 10 com dados PHB de 2025 em diante.
8. Preparar visita técnica e documentação da Fase 8.
9. Obter modelo, topologia, mapa oficial, autorização e conversor.
10. Executar teste PHB exclusivamente de leitura.
11. Preparar a Fase 9 sem assumir protocolo igual ao PHB.
12. Iniciar aquisição automática somente após validação física e protocolar.
13. Avançar para interoperabilidade integrada e publicação.
