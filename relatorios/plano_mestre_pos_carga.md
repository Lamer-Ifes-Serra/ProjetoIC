# Plano Mestre de carga operacional

## Estado operacional confirmado — 01/12/2026

- Banco operacional `dados/leituras.db`: versão 10; migração 010 aplicada; integridade `ok`.
- Backup anterior à migração/carga: `C:\dev\leituras_antes_carga_20261201_143655.db`.
- Meteorologia: 123.834 registros no snapshot consultado; 103 lacunas.
- PHB: 71.018 registros, dos quais 33.552 preservam `temperatura_c`.
- KSTAR: 106.081 registros.
- Histórico de alarmes: 106 registros (103 meteorologia, 2 PHB, 1 KSTAR).
- `AquisicaoMAWS55` reativada; execução manual validada com `LastTaskResult = 0`.
- Fases 7 e 13 ativas no banco operacional.

## Próxima etapa

Fase 8.

## Histórico: diagnóstico pré-carga (30/11/2026)

A quantidade de lacunas meteorológicas é dinâmica porque o banco operacional
continua recebendo dados. No snapshot de 30/11/2026 com 123.817 registros,
`consultas.lacunas_meteorologia()` apresentou 102 lacunas. O gerador produz um
alarme por lacuna retornada pela consulta; portanto, a geração deve registrar a
contagem do snapshot utilizado. As contagens anteriores de 100 e 101 foram
obtidas em snapshots diferentes.

O banco operacional está na versão 9. Na inspeção anterior, as tabelas PHB,
KSTAR e histórico de alarmes estavam vazias.

## Checklist pré-operação registrado em 30/11/2026

- [x] Criado backup consistente via API de backup do SQLite em
  `C:\dev\leituras_antes_carga_20261130_1456.db`.
- [x] Backup validado: `integrity_check: ok`, versão 9, 123.818 linhas em
  `meteorologia_15min` e 123.818 em `ingestao_arquivos`.
- [x] Confirmar a interface do carregador: o script não apresenta CLI; expõe
  `carregar_phb(caminho_csv, conn)` e `carregar_kstar(caminho_csv, conn)`.
- [ ] Localizar `normalizados_2022_2026_v2.zip`. A busca recursiva em
  `C:\Users\katin` não encontrou o arquivo.
- [ ] Extrair os CSVs em `C:\dev\normalizados` e revisar os argumentos de
  carga antes de qualquer escrita no banco operacional.
- [x] ZIP v2 validado por SHA-256
  `5E90210ABC707D6A49B462DD2F27A00EFD085E058BEE7653AC553BC515D8568D`;
  CSVs confirmados com 71.018 linhas PHB e 106.081 KSTAR.
- [ ] Resolver divergência do schema operacional antes de repetir a carga:
  `phb_leitura` não tem a coluna `temperatura_c`, embora a migração 005 e o
  carregador esperem essa coluna. A primeira tentativa falhou antes de inserir
  linhas; PHB, KSTAR e alarmes continuam vazios. O banco passou em
  `PRAGMA integrity_check`.
- [x] `AquisicaoMAWS55` foi reabilitada após a falha; estado `Ready`,
  `Settings.Enabled=True`.
- [ ] Depois de corrigir a divergência de schema, suspender brevemente a tarefa,
  carregar PHB/KSTAR e validar 71.018 e 106.081 linhas, respectivamente.
- [ ] Gerar alarmes para o snapshot usado e validar distribuição, idempotência
  e `PRAGMA integrity_check`.
- [ ] Reativar a aquisição e recuperar qualquer intervalo perdido.

O bloqueio pré-operação foi encerrado em 01/12/2026; o estado final está
registrado acima.
