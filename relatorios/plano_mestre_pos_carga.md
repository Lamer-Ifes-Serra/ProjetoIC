# Plano Mestre do ProjetoIC (pós-carga)

**Atualizado em:** 18/12/2026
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
| PHB no banco | ✅ | 71.018 registros; 33.552 com `temperatura_c`; origem ainda manual por relatórios exportados; evidências de equipamentos/arranjos relatadas em 14/12, associação física pendente |
| KSTAR no banco | ✅ | 106.081 registros; origem ainda manual por relatórios exportados; portal Online em instantâneo relatado em 14/12, sem provar estado contínuo |
| Histórico de alarmes | 🟡 | 107 eventos no snapshot de 02/12/2026: 104 meteorológicos, 2 PHB e 1 KSTAR; CLI idempotente; primeira execução natural da tarefa diária ainda não confirmada |
| Dashboard | ✅ | Páginas originais mais Meteorologia, Histórico PHB, Histórico KSTAR e Histórico de Alarmes validadas no banco real |
| Health check operacional | 🟡 | Implementado e testado; validação operacional pontual concluída com ressalvas; execução natural dos alarmes não comprovada |
| Backup e restauração SQLite | 🟡 | Um backup operacional e sua restauração isolada foram validados em 18/12/2026; origem e destino local ficam em C:, sincronização OneDrive não confirmada; sem cópia externa, automação, retenção ou RPO/RTO aprovados |
| Interoperabilidade (Fase 11) | 🟡 | Bloco E.2 validado em ambiente isolado; fluxo comum PHB/KSTAR testado com CSV sintético e SQLite temporário; sem homologação operacional |
| Usina x meteorologia e PR | 🟡 | `PR_GHI_experimental_v1` mantém 140,0 kWp; estimativa documental DC STC PHB de 140,25 kWp relatada em 14/12; PR continua experimental |
| Modbus PHB | ⬜ | Sem conversor/teste físico; mapa oficial e topologia RS-485 pendentes |
| KSTAR automático / microrrede | ⬜ | KSTAR é atualmente uma fonte separada; protocolo não confirmado e microrrede ainda não construída |
| README e documentação ativa | 🟡 | README bilíngue existente; deve refletir banco versão 10, páginas novas, migrações 005 a 010 e fontes ainda manuais |
| Credencial FTP | ⚠️ | Risco aceito temporariamente; `config.env` fora do Git e varredura de segredos limpa |
| Descoberta automática do `config.env` | ⚠️ | Dívida técnica; usar `--config` absoluto no ambiente validado |
| Organização / nome institucional | ✅ | Lames Ifes Serra; slug GitHub `Lamer-Ifes-Serra`; repositório `Lamer-Ifes-Serra/ProjetoIC` |

## Consolidação de evidências de 14/12/2026 (E.1)

As novas informações foram relatadas pelo usuário como obtidas em 14/12/2026.
Os documentos de origem, etiquetas e capturas do portal não foram anexados ou
referenciados nesta atualização. Portanto, os fatos abaixo ficam classificados
como `informado_usuario` até a referência da fonte original; cálculos derivados
ficam como `inferido`. Não há nova confirmação de campo. Registrar a referência
ou hash dos documentos quando disponíveis, sem versionar credenciais, números
de série ou dados de rede restritos.

### PHB

- Módulos indicados documentalmente: Jinko JKM330M-72-V; 425 unidades de
  330 Wp; inclinação informada de 12° e azimute informado de 0° Norte. Etiquetas,
  distribuição física, strings e orientação ainda não foram inspecionadas.
- Melhor estimativa documental de potência DC STC: 140,25 kWp, cálculo
  `425 × 330 Wp = 140.250 Wp` (`inferido` a partir de dados
  `informado_usuario`).
- Potência AC nominal total indicada: 119 kW. Este valor é AC e não deve ser
  confundido com a potência DC STC de 140,25 kWp.
- Distribuição documental informada:

  | Inversor | Modelo indicado | Módulos | Potência DC STC calculada |
  |---|---|---:|---:|
  | INV01 | PHB35K-MT | 128 | 42,24 kWp |
  | INV02 | PHB35K-MT | 128 | 42,24 kWp |
  | INV03 | PHB35K-MT | 112 | 36,96 kWp |
  | INV04 | PHB14K-DT, conforme interpretação documental adotada | 57 | 18,81 kWp |

- Os módulos totalizam 425 e as potências DC calculadas totalizam 140,25 kWp.
  A correspondência física entre inversores, telhados, módulos e strings segue
  pendente. Preservar a ressalva sobre as divergências entre a documentação e
  o TCC; não declarar que foram resolvidas sem revisar as fontes originais.
- Correção aritmética: 29 módulos de 330 Wp representam 9,57 kWp DC STC.
- Instantâneo do portal relatado em 14/12: quatro dispositivos exibidos como
  Running, potência instantânea conjunta de 87,04 kW e energia diária exibida
  de 355,70 kWh. São valores momentâneos do portal, não potência instalada nem
  série histórica, e não comprovam estado operacional permanente dos quatro
  ativos.

### KSTAR

- O portal foi relatado exibindo modelo 5KDM, potência AC nominal de 5 kW,
  estado Online e endereço de comunicação 1 em 14/12/2026. A classificação é
  `informado_usuario` sobre um instantâneo; confirmar o modelo pela etiqueta.
- O endereço 1 exibido não é necessariamente o endereço Modbus físico. Protocolo,
  interface e mapa oficial continuam pendentes.
- Coordenadas cadastradas no portal: latitude -20.198010 e longitude
  -40.217787; localização indicada: Serra, Espírito Santo. São dados de cadastro
  relatados, não levantamento geodésico independente.
- Quantidade preliminar de módulos informada: 14. Marca, modelo e potência DC
  STC são desconhecidos. PV2 é provavelmente conectado (`inferido`), ainda sem
  confirmação física. Não presumir que os módulos sejam iguais aos da PHB nem
  que PV1/PV2/PV3 sejam MPPTs independentes.
- A cobertura dos relatórios KSTAR disponíveis termina em 30/10/2026, enquanto
  o portal foi relatado Online em 14/12. Não afirmar que o equipamento
  permaneceu offline desde 30/10/2026.

### MAWS55 e implicações científicas

- Material apresentado indica LPPYRA02 como piranômetro principal Delta OHM,
  instalado horizontalmente e medindo GHI; indica LPNET14 como radiômetro
  secundário Delta OHM, também horizontal e com medição GHI. Esses atributos
  ficam `informado_usuario` até referência e revisão do material de origem.
- O material informa ausência de sensor POA no plano dos módulos; não é
  verificação metrológica independente. Certificados e fatores de calibração
  permanecem pendentes. Não tratar GHI como POA.
- `PR_GHI_experimental_v1` permanece com o padrão anterior de 140,0 kWp até
  decisão explícita; o E.1 não altera o PR nem seus cálculos. A diferença entre
  140,0 e 140,25 kWp é aproximadamente 0,1786% relativamente a 140,0 kWp, não
  0,1786 ponto percentual de PR.
- A modelagem POA é uma frente experimental separada. Parâmetros disponíveis
  para estudo, ainda sujeitos à validação da fonte: inclinação PHB 12°, azimute
  0° Norte, coordenadas cadastradas no KSTAR e indicação de GHI pelos sensores.
- Não declarar PR oficial e não implementar `pvlib` nesta consolidação.

### Pendências priorizadas e classificação

Prioritárias:

- etiquetas e datasheets dos módulos PHB e KSTAR;
- quantidade e ligação dos módulos KSTAR, inclusive associação com PV2;
- geometria física dos arranjos e convenção do azimute;
- associação dos inversores PHB aos telhados, módulos e strings;
- posição física e nivelamento dos sensores MAWS55;
- certificados e fatores de calibração dos sensores.

Difíceis ou improváveis, sem impedir análises científicas exploratórias:

- diagrama unifilar original;
- certificados históricos de calibração;
- semântica temporal oficial da energia;
- regra original que gerou `modo_inferido`;
- albedo medido;
- mapas oficiais de registradores.

A ausência desses itens pode limitar interpretação e precisão, mas não impede
análises exploratórias claramente identificadas como tais. A comunicação física
permanece bloqueada até haver documentação aplicável, topologia confirmada e
autorização específica. `confirmado_campo` só poderá ser usado após inspeção
física documentada.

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
- referência documental, posição física e nivelamento dos sensores de irradiância;
- certificados e fatores de calibração e seleção validada do sensor para análises científicas;
- irradiância no plano dos módulos, POA; o material apresentado informa ausência de sensor POA, ainda sem verificação metrológica independente;
- confirmação física da inclinação de 12° e azimute informado de 0° Norte dos arranjos;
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
- associação física documentada entre INV01-INV04, telhados, módulos e strings; a distribuição documental informada não substitui essa confirmação;
- confirmação por etiqueta/datasheet dos modelos PHB35K-MT (INV01-INV03) e PHB14K-DT (INV04, conforme interpretação documental informada);
- etiquetas e datasheet dos módulos Jinko JKM330M-72-V e confirmação física dos 425 módulos;
- mapa de módulos, strings e MPPTs;
- diagrama unifilar atualizado, original ainda não localizado;
- mapa oficial de registradores Modbus;
- endereços, baud rate, paridade e stop bits;
- topologia, terminação, polarização e mestre atual do RS-485.

Pendências de qualidade:

- explicar 8.516 linhas com 3 inversores ativos;
- manter a ressalva: as diferenças alegadas contra o portal em out/2025 e mar, jun e jul/2026 não foram resolvidas pelo instantâneo de 14/12/2026;
- definir tolerância reprodutível para divergência energia x potência;
- investigar a origem dos zeros atribuídos ao INV03 entre 2020 e 2024.

Ausências antes do início da potência e da energia permanecem `NULL`, não zero.
Melhor estimativa documental da potência DC STC: 140,25 kWp (425 × 330 Wp),
derivada de informações relatadas e ainda sem confirmação de campo. Os 119 kW
indicados referem-se à potência AC nominal total. O `PR_GHI_experimental_v1`
mantém 140,0 kWp até decisão explícita.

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
- etiquetas e documentação dos 14 módulos preliminarmente informados; marca,
  modelo e potência DC STC permanecem desconhecidos;
- ligação física dos módulos e associação a PV1/PV2/PV3; PV2 é apenas uma
  hipótese informada como provável;
- confirmação por etiqueta do modelo 5KDM e da potência AC nominal de 5 kW
  exibidos pelo portal;
- confirmação do endereço físico; o endereço 1 exibido no portal não prova
  endereço Modbus;
- revisar as coordenadas do portal (-20.198010, -40.217787) como referência
  cadastrada, não levantamento geodésico independente;
- protocolo oficial e mapa de registradores;
- interface física, parâmetros seriais e acesso autorizado ao datalogger;
- aquisição automática.

A fonte de relatórios disponível termina em 30/10/2026, mas um instantâneo do
portal foi relatado Online em 14/12/2026. A ausência de relatórios nesse
intervalo não comprova equipamento offline nem continuidade de estado.
`offline_provavel` não deve ser gerado enquanto não houver frequência esperada
de aquisição automática.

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

Também faltam referências rastreáveis para os novos atributos relatados, identificação física de INV01-INV04, unidades oficiais, fatores de escala, códigos inválidos, resolução, precisão, sincronização de relógios e comportamento em perda/recuperação de comunicação. O cadastro lógico documental existe; a confirmação física dos ativos permanece pendente.

### Resumo das lacunas por fonte

| Fonte | Dados existentes | Principal lacuna |
|---|---|---|
| MAWS55 | 56 variáveis, histórico e aquisição automática; material relatado indica sensores GHI horizontais | referência documental, posição/nivelamento e calibração; POA não verificada independentemente |
| PHB | 71.018 registros agregados; melhor estimativa documental DC STC 140,25 kWp; instantâneo de portal relatado em 14/12 | associação física, etiquetas/datasheet e aquisição automática |
| KSTAR | 106.081 registros; modelo 5KDM e Online em instantâneo de portal relatado em 14/12 | módulos preliminarmente informados, ligação, protocolo, mapa e aquisição automática |
| Microrrede | ainda não operacional | arquitetura física, equipamentos, medições e comunicação |
| Integração | banco, UTC, qualidade, dashboard e cadastro lógico documental | confirmar evidências físicas, unidades oficiais e comunicações futuras |

## Alinhamento com o Plano de Trabalho oficial

| # | Atividade oficial | Estado | O que já existe | O que falta |
|---:|---|---:|---|---|
| 1 | Pesquisa sobre comunicação, protocolos e integração | 🟢 avançada | Dicionário técnico e decisões arquiteturais | Revisão bibliográfica formal |
| 2 | Mapear comunicação de usina, estação e microrrede | 🟡 | MAWS55/FTP operacional; portais e exportações conhecidos | PHB físico/Modbus; KSTAR automático; microrrede |
| 3 | Definir dados essenciais | 🟢 | 56 variáveis, qualidade, PHB, KSTAR, alarmes e cadastro lógico documental | confirmar evidências físicas e dados da microrrede |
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
| 8. Usina e comunicação | 2, 4 | 🟡 preparação | cadastro e preparação documental atualizados; aquisição PHB bloqueada por confirmação física, topologia, mapa oficial, conversor e autorização |
| 9. Microrrede | 2, 3, 4 | ⬜ | KSTAR histórico integrado; aquisição automática e microrrede física pendentes |
| 10. Integração científica | 6 | 🟡 | estimativa documental PHB de 140,25 kWp registrada; PR GHI experimental segue 140,0 kWp; POA é frente experimental separada; faltam validações científicas |
| 11. Interoperabilidade | 7 | 🟡 | Bloco E.2 validou contrato, adaptadores CSV PHB/KSTAR e persistência somente em ambiente temporário; cadastro continua documental, MAWS55 segue no pipeline legado e comunicações físicas/integração de produção não foram homologadas |
| 12. Publicação | 5 | 🟡 | health check e ferramenta manual de backup implementados; backup real e restauração isolada de um snapshot validados; cópia externa, política, retenção, automação, monitoramento, deploy, HTTPS, domínio e homologação do dashboard continuam pendentes |
| 13. Relatórios dos inversores | 2, 4, 7 | ✅ | 177.099 registros ativos; migrações 005 a 010; páginas e alarmes validados |

## Decisões pendentes, riscos e regras

| Decisão ou risco | Bloqueia | Regra ou recomendação |
|---|---|---|
| Conversor, topologia e permissão PHB | Fase 8 | somente leitura; não conectar segundo mestre sem confirmar a topologia |
| Etiquetas, topologia e autorização PHB/KSTAR | Fases 8 e 9 | dados documentais relatados não substituem inspeção, mapa aplicável ou autorização; comunicação física continua bloqueada |
| Protocolo KSTAR | Fase 9 | modelo 5KDM e endereço 1 foram relatados no portal; não assumir protocolo ou endereço Modbus físico nem compatibilidade com PHB/GoodWe |
| Microrrede ainda não construída | Fase 9 | preparar contrato e cadastro; não inventar dados ou arquitetura física |
| Estimativa PHB de 140,25 kWp versus parâmetro PR | Fase 10 | manter `PR_GHI_experimental_v1` em 140,0 kWp até decisão explícita; diferença relativa de capacidade é cerca de 0,1786%, não pontos percentuais de PR |
| Dados POA e metrologia | Fase 10 | modelagem POA é experimental; confirmar posição, geometria e calibração; não declarar PR oficial |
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
4. Referenciar e validar as informações documentais dos módulos PHB; melhor
   estimativa atual: 140,25 kWp DC STC, ainda sem confirmação de campo.
5. Validar fisicamente inclinação e azimute informados (12° e 0° Norte).
6. Manter `PR_GHI_experimental_v1` com 140,0 kWp até decisão explícita.
7. Tratar POA como frente experimental separada; não implementar `pvlib` nesta
   consolidação documental.
8. Após revisão metodológica, comparar geração esperada com PHB apenas no
   período válido e analisar desvios/dias semelhantes.
9. Nunca declarar PR oficial nem interpretar ausência de potência anterior a
   2025 como geração zero.

## Bloco D - Preparação de aquisições futuras

**Estado:** concluído documental e experimentalmente, sem aquisição física.

- D.1 cadastro lógico de ativos;
- D.2 contrato comum de ingestão;
- D.3 interfaces de fontes;
- D.4 adaptadores PHB/KSTAR para arquivos;
- D.5 persistência validada somente em banco temporário, sem migração 011;
- D.6 preparação documental da visita e dos testes futuros.

O D.6 não autorizou conexão. As tabelas legadas continuam operacionais e a
persistência genérica permanece reservada para aquisições futuras autorizadas.

## Bloco E.1 - Consolidar evidências de 14/12/2026

**Estado:** consolidação documental realizada; a referência das fontes originais
das evidências ainda está pendente. Somente o Plano Mestre e o cadastro lógico
foram alterados nesta etapa.

- Registrar informações PHB, KSTAR e MAWS55 com classificação e origem.
- Manter separadas potência DC STC, potência AC nominal e valores instantâneos
  do portal.
- Preservar pendências de inspeção física, etiquetas, calibração, mapas oficiais
  e topologia.
- Manter os parâmetros de `PR_GHI_experimental_v1` em 140,0 kWp até decisão
  explícita; não declarar PR oficial nem implementar `pvlib` nesta etapa.
- Não modificar código, dashboard, banco, migrações ou cálculos do PR.

As fontes originais das evidências precisam de referência rastreável antes de
promover atributos classificados como `informado_usuario` para confirmados.

## Bloco E.2 - Validação da interoperabilidade (Fase 11)

**Estado:** validação técnica documental concluída em ambiente isolado. A Fase 11
permanece parcialmente validada; não há homologação operacional.

- E.2.1 auditou contrato, adaptadores CSV PHB/KSTAR, fontes simuladas,
  persistência temporária, pipeline legado MAWS55 e cobertura de testes.
- E.2.2 aprovou 93 testes: 65 de fontes/contrato e 28 de persistência. Fluxos
  sintéticos PHB e KSTAR foram persistidos em SQLite temporário; reexecução,
  conflito, preservação do registro original e rollback estrito foram verificados.
- E.2.3-A aprovou 28 testes de persistência e verificou reexecução integral,
  lote ampliado, falha controlada, reabertura de arquivo temporário,
  `PRAGMA integrity_check` e recuperação após encerramento abrupto em subprocesso.
  Não foram simuladas falhas físicas de armazenamento ou queda real de energia.
- E.2.3-B aprovou como política futura a alternativa A: SHA-256 validado nos
  metadados do registro, nome lógico e linha do arquivo, associação futura ao
  ID da execução e ausência de caminho absoluto como identidade. A política
  ainda não foi implementada; o histórico de múltiplas origens fica adiado.
- E.2.4 registra os resultados em
  [`validacao_interoperabilidade_e2.md`](./validacao_interoperabilidade_e2.md).

Não houve alteração de código de produção, banco operacional ou migrações. A
migração 011 continua bloqueada. Permanecem pendentes a integração futura da
MAWS55 ao contrato comum, aquisição física PHB/KSTAR, validação dos IDs contra
o cadastro em runtime, implementação da proveniência aprovada e integração de
produção.

## Bloco E.3 - Health check operacional (Fase 12)

**Estado:** implementação e testes automatizados concluídos; validação operacional pontual realizada com ressalvas. A Fase 12 permanece parcial, sem homologação operacional completa.

- E.3.1 auditou a operação existente; a MAWS55 está agendada a cada 15 minutos. A execução natural dos alarmes ainda não estava comprovada.
- E.3.2 implementou `app/healthcheck.py`, com diagnóstico somente leitura de SQLite/schema, frescor MAWS55, ingestão, tarefas e logs, espaço em disco e endpoint local do dashboard.
- E.3.3 aprovou 82 testes automatizados: 29 do health check, 42 do banco, 5 dos alarmes e 6 da CLI de alarmes. Os testes do health check usaram SQLite temporário; não houve teste de queda real de energia ou falha física de armazenamento.
- E.3.4-A executou a CLI em modo JSON com e sem `quick_check`. Ambas as saídas foram parseáveis, retornaram código 1 (`AVISO`), e o `quick_check` habilitado retornou `ok`. O banco operacional permaneceu com o mesmo tamanho e horário de modificação durante as verificações; a aquisição MAWS55 agendada havia gravado dados antes do snapshot inicial.
- E.3.4-B confirmou uma execução da tarefa de alarmes com código 0, mas não encontrou evento de gatilho agendado 107 nem manual 110 correlacionado. A execução natural permanece **NÃO COMPROVADA**, não sendo classificada como falha comprovada. O log apresentou 10 inícios, 10 términos e nenhum código de saída identificável.
- E.3.5 consolida os resultados em [`validacao_healthcheck_e3.md`](./validacao_healthcheck_e3.md).

Permanecem pendentes: comprovar a origem natural de uma execução de alarmes; tornar identificável o código de saída no log e ajustar sua mensagem diagnóstica; homologar o dashboard com endpoint local confirmado; aprovar política e retenção de backups; e definir monitoramento contínuo. O health check é pontual e não substitui esses controles. Nenhuma alteração de aquisição, alarmes, dashboard, tarefas ou banco operacional foi feita nesta etapa.

## Bloco E.4 - Backup e restauração SQLite (Fase 12)

**Estado:** implementação manual e validação de restauração com bancos sintéticos concluídas; backup/restauração operacionais não homologados. A política definitiva permanece pendente.

- E.4.1 inventariou 11 candidatos a backup; o mais recente era de 01/12/2026. Apenas um tinha integridade documentada, nenhuma restauração foi comprovada e não foi identificada automação periódica. Os backups conhecidos estavam na unidade C:.
- E.4.2 recomendou `sqlite3.Connection.backup()`, backup diário futuro, 7 diários/4 semanais/3 mensais como retenção inicial, `quick_check`, SHA-256 e restauração temporária. Esses parâmetros não são uma política definitiva aprovada; RPO, RTO, destino externo, retenção final, janela, automação e monitoramento seguem pendentes.
- E.4.3 implementou `app/backup_sqlite.py`: CLI manual, origem `mode=ro` com `PRAGMA query_only=ON`, backup SQLite, temporário, validação, SHA-256 e publicação sem sobrescrita. Não há log persistente automático, agendamento ou retenção.
- E.4.4 validou em diretórios temporários a restauração de bancos sintéticos, `integrity_check`, schema, índices, contagens, valores, SHA-256, arquivos inválidos, destino existente, falha de permissão e snapshot durante escrita concorrente. O banco operacional não foi acessado.
- As suítes E.4.3/E.4.4 contabilizaram 26 casos: 24 aprovados e 2 testes de symlink ignorados (`WinError 1314` por falta de privilégio no Windows).
- E.4.5 consolida os resultados em [`validacao_backup_sqlite_e4.md`](./validacao_backup_sqlite_e4.md).

No encerramento do E.4, não havia sido executado backup real nem restauração de `dados/leituras.db`; essa lacuna foi tratada no E.5 com um backup operacional e restauração isolada. Os testes de symlink continuam sem comprovação no Windows utilizado. O banco operacional está sob OneDrive Desktop e os backups locais conhecidos ficam em C:, portanto não há segunda cópia externa confirmada nem proteção contra perda completa da unidade C:.

Permanecem pendentes: aprovar política, RPO/RTO e retenção definitivos; selecionar destino externo/institucional; definir registro persistente de resultados; e somente depois planejar automação, monitoramento e qualquer limpeza. A Fase 12 permanece parcial.

## Bloco E.5 - Validação operacional controlada do backup SQLite (Fase 12)

**Estado:** E.5.1 a E.5.4 aprovados para um snapshot operacional local; E.5.5 consolida a documentação. A Fase 12 continua parcial e a recuperação de desastre não está homologada.

- E.5.1 auditou a origem, o código da ferramenta, o destino, o espaço, os processos e as tarefas. A origem foi aberta em modo somente leitura; a tarefa MAWS55 não estava em execução. O arquivo está sob OneDrive Desktop e o estado de sincronização não foi confirmado.
- E.5.2 criou uma única cópia real em `C:\dev\backups` com `app/backup_sqlite.py`, código 0, `quick_check=ok`, schema 10, 125.243.392 bytes e SHA-256 `df981f15da330c5858a276b5ca4cb0a913ba6a1b52af463cc25ec0136733b28d`.
- E.5.3 confirmou `quick_check=ok`, `integrity_check=ok`, `user_version=10`, tabelas prioritárias e hash.
- E.5.4 restaurou o backup em diretório temporário. SHA-256, manifesto, schema, índices, contagens e intervalos temporais coincidiram; o temporário foi removido.
- E.5.5 registra os resultados em [`validacao_backup_operacional_e5.md`](./validacao_backup_operacional_e5.md).

As contagens são snapshot de 18/12/2026: meteorologia 124.041, PHB 71.018, KSTAR 106.081, alarmes 116 e ingestão 124.041. A origem manteve tamanho e horário de modificação, e sua comparação somente leitura coincidiu com o snapshot validado.

Origem e destino estão na mesma unidade física C:. Não há segunda cópia externa, automação, retenção implementada, monitoramento contínuo nem RPO/RTO aprovados. A validação local não homologa recuperação de desastre nem autoriza substituição do banco operacional.

**Próximo bloco proposto:** E.6 — automação, retenção e monitoramento dos backups. E.6 ainda não foi iniciado.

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

1. Arquivar/referenciar os documentos e capturas de 14/12 que sustentam os
   atributos `informado_usuario`, sem incluir conteúdo sensível no Git.
2. Confirmar etiquetas e datasheets dos módulos e inversores PHB/KSTAR.
3. Confirmar quantidade, ligação, geometria e associação física dos arranjos,
   incluindo PV2 do KSTAR e os telhados associados a INV01-INV04.
4. Confirmar posição, nivelamento, função e calibração dos sensores MAWS55;
   manter POA como experimento separado.
5. Manter `PR_GHI_experimental_v1` em 140,0 kWp até decisão explícita; revisar
   metodologia antes de qualquer PR oficial ou modelagem com `pvlib`.
6. Obter manuais e mapas oficiais, identificar topologia/mestre e autorização
   antes de propor comunicação física PHB ou KSTAR.
7. Continuar a Fase 10 com dados exploratórios válidos e limitações declaradas;
   a falta de evidências difíceis não bloqueia análises exploratórias, mas não
   libera comunicação física.
8. Prosseguir com as pendências de qualidade/alarmes e atualização dos READMEs
   sem misturar mudanças funcionais com documentação.
9. Iniciar aquisição automática somente após validação física e protocolar,
   testes somente leitura, aprovação e decisão operacional separada.
10. Manter a Fase 11 como parcialmente validada; somente propor integração de
    produção após implementar e testar a proveniência aprovada, confirmar os
    IDs e fechar os requisitos físicos, protocolar e operacionais das fontes.
