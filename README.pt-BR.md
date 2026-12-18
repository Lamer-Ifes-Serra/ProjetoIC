# Monitoramento Integrado de Energia do IFES Campus Serra

[English](README.md)

Projeto de pesquisa e software desenvolvido no IFES Campus Serra para integrar dados da usina fotovoltaica, da estação meteorológica MAWS55 e da microrrede inteligente do campus.

O projeto reúne componentes de aquisição, validação, armazenamento, integração, análise e visualização de dados, com ênfase em rastreabilidade e interoperabilidade entre os diferentes sistemas energéticos.

## Visão geral

O repositório integra atualmente dois domínios principais de dados:

- Dados operacionais da usina fotovoltaica exportados da plataforma de monitoramento;
- Dados meteorológicos adquiridos diretamente da estação MAWS55.

A integração da microrrede inteligente ainda está em investigação e desenvolvimento.

O sistema utiliza um banco de dados SQLite local como camada de integração entre os pipelines de aquisição, as rotinas analíticas e o dashboard Streamlit.

## Contexto da pesquisa

O nome institucional é **Lames Ifes Serra**. No GitHub, o slug da organização é `Lamer-Ifes-Serra`, e o repositório é `Lamer-Ifes-Serra/ProjetoIC`.

O projeto faz parte de uma atividade de Iniciação Científica no IFES Campus Serra, voltada à comunicação e à integração entre:

- A usina fotovoltaica do campus;
- A estação meteorológica MAWS55;
- A microrrede inteligente.

O objetivo de longo prazo é manter uma camada consistente de dados para monitoramento, estudos de interoperabilidade, análise de desempenho, diagnóstico e visualização integrada dos sistemas energéticos.

## Arquitetura do sistema

```text
Estação meteorológica MAWS55
        │
        │ FTP
        ▼
Pipeline de aquisição MAWS55 ─────────────┐
                                          │
Exportações da usina fotovoltaica         │
        │                                 │
        ▼                                 ▼
Pipeline de integração FV ─────────► Banco SQLite
                                          │
                                          ├── Consultas e análises
                                          ├── Performance Ratio
                                          ├── Qualidade dos dados
                                          └── Dashboard Streamlit

Microrrede inteligente
        │
        └── Integração em desenvolvimento
```

A principal separação arquitetural é:

- `pipeline/`: Aquisição, transformação e carga dos dados;
- `app/`: Acesso ao banco, consultas, análises e apresentação;
- `dados/`: Dados operacionais locais e referências;
- `testes/`: Validação automatizada;
- `relatorios/`: Documentação técnica e histórica.

## Fontes de dados

As contagens abaixo representam o snapshot operacional validado em 01/12/2026. A contagem da MAWS55 aumenta com a aquisição agendada; não é um total fixo.

| Fonte | Registros | Aquisição |
|---|---:|---|
| MAWS55 | 123.834 no snapshot de 01/12/2026; quantidade crescente | FTP automático a cada 15 minutos |
| PHB | 71.018 | Relatórios exportados manualmente |
| KSTAR | 106.081 | Relatórios exportados manualmente |
| Microrrede | Sem dados operacionais | Ainda não construída |

### Usina fotovoltaica: PHB e KSTAR

O banco operacional armazena os históricos normalizados dos inversores nas tabelas próprias `phb_leitura` e `kstar_leitura`. A PHB possui 71.018 registros e a KSTAR, 106.081. As duas fontes ainda dependem de relatórios baixados e exportados manualmente; a aquisição automática dos inversores não está operacional.

Limitações de cobertura conhecidas: não há relatórios operacionais detalhados da PHB para 2023; os dados de potência PHB existem somente desde 01/01/2025 e os de energia por intervalo, desde 20/05/2025. A KSTAR tem grandes lacunas em 2023. Medições ausentes permanecem `NULL`, nunca zeros artificiais.

A comunicação direta da PHB por Modbus/RS-485 ainda não foi validada. São necessários a validação da topologia física, o mapa oficial de registradores e testes autorizados somente para leitura.

### Microrrede inteligente

A microrrede do campus ainda não foi construída e não possui dados operacionais. O histórico KSTAR é armazenado como uma fonte separada de inversor e não significa que a microrrede esteja integrada. A arquitetura física, as medições e o método de aquisição ainda precisam ser definidos.

Consulte [`relatorios/investigacao_comunicacao_atividade2.md`](relatorios/investigacao_comunicacao_atividade2.md).

## Banco de dados e migrações

O projeto utiliza SQLite. O banco operacional local é `dados/leituras.db`, ignorado pelo Git.

- Versão operacional: **10**.
- Migrações disponíveis: **001 a 010**, em `app/migracoes/`.
- A próxima migração estrutural deve ser **011 ou posterior**.
- Uma migração já aplicada nunca deve ser editada; novas estruturas entram em uma nova migração.

Principais tabelas e views:

- `leitura_15min`: dados da usina fotovoltaica;
- `meteorologia_15min`: medições MAWS55 e indicadores de qualidade;
- `phb_leitura`: histórico normalizado da PHB;
- `kstar_leitura`: histórico normalizado da KSTAR;
- `historico_alarmes`: eventos persistentes de alarmes;
- `vw_phb_resumo_diario`: resumo diário PHB;
- `vw_kstar_resumo_diario`: resumo diário KSTAR;
- `vw_kstar_15min`: dados KSTAR em resolução de 15 minutos;
- `vw_leitura_completa`: view integrada usada nas análises;
- `ingestao_arquivos`: diário de ingestão e diagnósticos.

Medições ausentes são representadas como `NULL`, não como zeros artificiais.

## Aquisição da MAWS55

A operação via FTP exige um arquivo de configuração.

Crie o arquivo:

```text
config.env
```

a partir de:

```text
config.exemplo.env
```

O arquivo `config.env` nunca deve ser versionado.

Simulação:

```powershell
python pipeline\aquisicao_maws55.py --simular --config "C:\caminho\para\ProjetoIC\config.env"
```

Aquisição real:

```powershell
python pipeline\aquisicao_maws55.py --config "C:\caminho\para\ProjetoIC\config.env"
```

Recuperação histórica ou de períodos com lacunas:

```powershell
python pipeline\aquisicao_maws55.py --periodo AAAAMMDD --config "C:\caminho\para\ProjetoIC\config.env"
```

A execução normal seleciona os oito arquivos mais recentes. Caso a aquisição fique indisponível por mais de aproximadamente duas horas, as datas UTC afetadas devem ser recuperadas explicitamente utilizando `--periodo`.

No ambiente Windows de desenvolvimento, a aquisição é executada automaticamente a cada 15 minutos por meio do Agendador de Tarefas e de um script auxiliar em lote.

O pipeline foi validado para:

- Execuções repetidas sem duplicação;
- Ingestão de novos arquivos;
- Reconexão após falhas temporárias de conexão;
- Recuperação de períodos sem execução;
- Carga histórica;
- Arquivos inválidos;
- Processamento independente por arquivo.

## Qualidade e rastreabilidade

Cada arquivo meteorológico processado é registrado em `ingestao_arquivos`.

São registrados:

- Nome do arquivo;
- Hash SHA-256;
- Status do processamento;
- Quantidade de linhas lidas e gravadas;
- Mensagens de diagnóstico.

Lacunas reais do histórico são mantidas como lacunas. O pipeline não inventa medições para preencher períodos ausentes.

As regras de qualidade são aplicadas somente às variáveis que possuem tratamentos explicitamente definidos. Variáveis sem regras validadas permanecem como dados brutos.

O catálogo atual está implementado em:

```text
app/catalogo_meteorologia.py
```

Consulte [`relatorios/dicionario_meteorologia.md`](relatorios/dicionario_meteorologia.md).

## Dashboard

Inicie o dashboard Streamlit com:

```powershell
streamlit run app/dashboard.py
```

O dashboard inclui as páginas **Meteorologia**, **Histórico PHB**, **Histórico KSTAR** e **Histórico de Alarmes**, além das páginas existentes de visão geral e análise da usina.

O snapshot validado do histórico de alarmes tem 106 eventos: 103 meteorológicos, 2 PHB e 1 KSTAR. A geração é idempotente, mas o agendamento periódico do gerador ainda está pendente.

## Instalação

Instale as dependências:

```bash
python -m pip install -r requirements.txt
```

## Configuração

Copie `config.exemplo.env` para `config.env` e configure localmente o acesso FTP necessário. Nunca versione `config.env` nem registre credenciais na documentação.

Para apontar as consultas de relatórios para outro banco SQLite, defina:

```powershell
$env:PROJETOIC_RELATORIOS_DB_PATH = "C:\caminho\para\leituras.db"
```

Use um caminho adequado ao seu ambiente. Se a variável não for definida, a aplicação utiliza o caminho padrão documentado no código.

## Uso

Pipeline de integração da usina:

```bash
python pipeline/integra_usina_meteorologia.py
```

Carga dos dados processados:

```bash
python pipeline/carrega_banco.py
```

Simulação da aquisição MAWS55:

```bash
python pipeline/aquisicao_maws55.py --simular --config "caminho\para\config.env"
```

Aquisição real da MAWS55:

```bash
python pipeline/aquisicao_maws55.py --config "caminho\para\config.env"
```

Inicialização do dashboard:

```bash
streamlit run app/dashboard.py
```

## Health check operacional

Execute o diagnóstico operacional somente para leitura:

```bash
python -m app.healthcheck --json
```

O health check abre o SQLite com `mode=ro` e `PRAGMA query_only=ON`; não cria banco, executa migrações, grava alarmes nem inicia o dashboard. `PRAGMA quick_check` é executado por padrão e pode ser desativado com `--skip-quick-check`.

Os limites padrão de frescor da MAWS55 são 30 minutos para `AVISO` e 60 minutos para `CRITICO`. Para espaço em disco, os padrões são 20% livres para `AVISO` e 10% para `CRITICO`. Ambos os conjuntos são configuráveis por argumentos da CLI. Timestamps sem fuso no banco são interpretados no fuso local do computador.

A execução natural da tarefa de alarmes permanece `DESCONHECIDO` sem um evento 107 do Agendador correlacionado ao início mais recente; tarefa configurada ou código de saída 0, isoladamente, não comprovam execução natural. O dashboard permanece `DESCONHECIDO` sem endpoint local explicitamente informado por `--dashboard-url`; endpoints externos não são consultados.

Códigos de saída: `0` para `OK`, `1` para `AVISO` ou `DESCONHECIDO`, `2` para `CRITICO`. O estado geral prioriza `CRITICO`, depois `AVISO` e, por fim, `DESCONHECIDO`.

## Backup manual do SQLite

Crie um backup verificado manualmente; o comando exige caminhos explícitos para origem e destino:

```powershell
python -m app.backup_sqlite --source "C:\caminho\para\leituras.db" --dest "C:\dev\backups\leituras.db" --id manual --json
```

`--dest` é um caminho-base `.db` inexistente dentro de um diretório de destino existente. A ferramenta gera um nome final novo com timestamp UTC, identificador opcional e sufixo aleatório; nunca substitui um arquivo existente. A origem é aberta com SQLite `mode=ro` e `PRAGMA query_only=ON`, copiada por `sqlite3.Connection.backup()` e não é modificada pela ferramenta. Um temporário no diretório de destino passa por `PRAGMA quick_check`, tem sua versão de schema registrada e recebe SHA-256 antes da publicação atômica. O SHA-256 identifica o arquivo finalizado; não comprova a integridade lógica do SQLite.

Para este ambiente, `C:\dev\backups` é o destino local proposto. Ele fica na mesma unidade física C: que o banco operacional e não protege contra perda dessa unidade. O banco operacional está sob o caminho OneDrive Desktop; não trate a sincronização de um SQLite ativo como backup consistente.

O uso desta ferramenta é exclusivamente manual. Ela não cria tarefa agendada, não implementa retenção nem exclusão automática, e não restaura ou substitui o banco operacional. Os testes usam somente bancos SQLite temporários. Teste a restauração em diretório temporário isolado antes de depender de qualquer backup; uma cópia externa ou institucional autorizada continua sendo um requisito separado.

## Testes

O projeto utiliza o framework `unittest`, disponibilizado pela biblioteca padrão do Python.

Execute:

```bash
python -m unittest discover -s testes -p "test_*.py" -v
```

A suíte de testes abrange, entre outros aspectos:

- Migrações do banco de dados;
- Consistência do schema;
- Layouts MAWS55 de 52 e 56 valores;
- Tratamento dos dados meteorológicos;
- Comportamento das fontes FTP;
- Configuração;
- Idempotência da ingestão;
- Arquivos inválidos;
- Integração com o banco de dados.

Alguns testes de comparação com arquivos XLSX de referência são ignorados quando esses arquivos locais não estão disponíveis.

## Estrutura do repositório

```text
ProjetoIC/
├── app/
│   ├── alarmes.py
│   ├── banco.py
│   ├── consultas.py
│   ├── catalogo_meteorologia.py
│   ├── dashboard.py
│   ├── performance_ratio.py
│   └── migracoes/
│       ├── 001_base.sql
│       ├── 002_meteorologia_15min.sql
│       ├── 003_meteorologia_valores_legados.sql
│       ├── 004_ingestao_arquivos.sql
│       ├── 005_relatorios_inversores.sql
│       ├── 006_views_relatorios_inversores.sql
│       ├── 007_modo_inferido_kstar.sql
│       ├── 008_historico_alarmes.sql
│       ├── 009_deduplicacao_historico_alarmes.sql
│       └── 010_temperatura_phb.sql
├── pipeline/
│   ├── aquisicao/
│   ├── aquisicao_maws55.py
│   ├── carrega_banco.py
│   ├── carrega_relatorios_inversores.py
│   ├── integra_usina_meteorologia.py
│   └── legado/
├── dados/
│   ├── referencia_meteorologia/
│   ├── brutos/
│   └── processados/
├── testes/
├── relatorios/
│   └── plano_mestre_pos_carga.md
├── config.exemplo.env
├── requirements.txt
├── README.md
└── README.pt-BR.md
```

O banco operacional, as credenciais, as aquisições brutas, os backups e os logs são mantidos fora do versionamento do Git.

## Limitações atuais

- Somente a MAWS55 possui aquisição automática; sua contagem de registros muda com o tempo.
- PHB e KSTAR ainda dependem de relatórios baixados e exportados manualmente.
- Não há relatórios operacionais detalhados da PHB para 2023; a cobertura de potência PHB começa em 01/01/2025 e a de energia por intervalo em 20/05/2025.
- A KSTAR tem grandes lacunas em 2023.
- A microrrede do campus ainda não foi construída e não possui dados operacionais.
- A comunicação PHB por Modbus/RS-485 e a topologia física ainda não foram validadas.
- A metodologia de Performance Ratio (PR) ainda precisa de revisão científica, inclusive quanto à seleção de irradiância e GHI versus irradiância no plano dos módulos.
- Algumas unidades e definições semânticas dos sensores meteorológicos ainda dependem de confirmação documental.

## Segurança

- `config.env` é ignorado pelo Git;
- `dados/leituras.db` é ignorado pelo Git;
- Os logs de aquisição da MAWS55 são ignorados pelo Git;
- Credenciais não devem ser armazenadas no código-fonte ou na documentação;
- O acesso aos equipamentos de produção deve respeitar as autorizações e o princípio do menor privilégio;
- Experimentos de comunicação direta com inversores devem permanecer exclusivamente em modo de leitura até que a topologia de comunicação e as informações do protocolo oficial sejam validadas.

## Roteiro da pesquisa

As prioridades atuais de desenvolvimento incluem:

1. Manter a aquisição contínua da MAWS55;
2. Fortalecer a aquisição PHB e KSTAR após validar suas interfaces de comunicação;
3. Construir e mapear a microrrede do campus;
4. Revisar a metodologia de Performance Ratio e da geração esperada;
5. Agendar a geração idempotente de alarmes;
6. Testar a interoperabilidade entre todas as fontes de dados;
7. Preparar a implantação e um domínio público estável.
