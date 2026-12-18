# Validacao de backup e restauracao SQLite — Bloco E.4

**Projeto:** ProjetoIC — IFES Campus Serra
**Data:** 18/12/2026
**Estado:** ferramenta manual implementada e validada com bancos sinteticos; backup e recuperacao operacionais nao homologados.

## 1. Objetivo e escopo

Consolidar a auditoria E.4.1, a politica recomendada E.4.2, a implementacao E.4.3 e os testes de restauracao isolada E.4.4.

O escopo nao incluiu backup ou restauracao do banco operacional, automacao, retencao, exclusao de backups, alteracao de tarefas, migracoes ou substituicao de `dados/leituras.db`. O Plano Mestre permanece a referencia ativa para o estado do projeto.

## 2. Estado inicial — E.4.1

A auditoria identificou 11 arquivos candidatos a backup nos locais examinados. O mais recente tinha data de 01/12/2026. Apenas um backup tinha integridade documentada; nao foi localizada restauracao comprovada nem automacao periodica. Os backups conhecidos estavam na unidade C:.

No levantamento do E.4.2, o banco operacional era `dados/leituras.db`, com schema esperado 10 e tamanho observado de 125.243.392 bytes. Esse tamanho e um snapshot historico, nao uma medicao permanente. O arquivo fica sob o caminho OneDrive Desktop; o estado e a consistencia da sincronizacao nao foram confirmados. `C:\dev\backups` tambem fica na unidade C: e nao protege contra falha fisica dessa unidade.

## 3. Politica minima — E.4.2

As seguintes medidas foram recomendadas para orientar a implementacao manual, mas **nao constituem uma politica operacional definitiva aprovada**:

- Usar `sqlite3.Connection.backup()` para obter um snapshot SQLite consistente.
- Considerar backup diario futuro, mais backups manuais antes de migracoes/cargas autorizadas e sob demanda.
- Considerar retencao de 7 diarios, 4 semanais e 3 mensais; a retencao nao foi aprovada nem implementada.
- Validar com `PRAGMA quick_check` e calcular SHA-256 do arquivo concluido.
- Manter uma copia local em `C:\dev\backups` apenas como destino inicial proposto; selecionar uma segunda copia externa ou institucional autorizada separadamente.
- Testar restauracao somente em ambiente temporario isolado.
- Manter RPO, RTO, destino externo, janela operacional, automacao e monitoramento como pendentes.

## 4. Implementacao — E.4.3

O modulo [`backup_sqlite.py`](../app/backup_sqlite.py) disponibiliza a CLI:

```text
python -m app.backup_sqlite --source <arquivo> --dest <caminho-base.db> [--id <identificador>] [--json]
```

`--dest` e um caminho-base `.db` inexistente em um diretorio existente. O arquivo final recebe timestamp UTC e sufixo unico aleatorio; `--id` e opcional. A ferramenta tambem permite configurar paginas por lote, timeout e intervalo entre tentativas.

Caracteristicas confirmadas no codigo:

- Origem aberta em `mode=ro`, com `PRAGMA query_only=ON` confirmado.
- Snapshot criado por `sqlite3.Connection.backup()`.
- Temporario criado no mesmo diretorio do destino.
- Validacao do backup temporario com `PRAGMA quick_check`, comparacao de `user_version`, tamanho maior que zero e SHA-256 antes da publicacao atomica.
- Protecao contra destino existente, origem igual ao destino e destino dentro do diretorio operacional `dados/`; caminhos canonicos sao resolvidos.
- Falhas nao publicam o temporario como backup final; a limpeza se limita ao temporario da propria execucao.
- Resultados de sucesso ou falha sao apresentados no terminal ou em JSON. **Nao ha log persistente automatico.**
- Codigos de saida: 0 para sucesso, 1 para erro de validacao e 2 para falha de backup ou integridade.

Nao foi executada a CLI contra `dados/leituras.db`. O destino `C:\dev\backups` continua na mesma unidade fisica C: e nao e uma segunda copia externa.

## 5. Testes automatizados — E.4.3

Os testes em [`test_backup_sqlite.py`](../testes/test_backup_sqlite.py) utilizam bancos temporarios e cobrem backup sintetico, preservacao de dados/schema, SHA-256, `quick_check`, origem somente leitura, caminhos invalidos, nao sobrescrita, falhas simuladas, limpeza do temporario, CLI/JSON/codigos de saida e concorrencia com escritor sintetico.

A suite E.4.3 reportou 19 casos, dos quais 17 passaram e 2 testes de symlink foram ignorados por falta de privilegio no Windows (`WinError 1314`).

## 6. Restauracao isolada — E.4.4

Os testes em [`test_restauracao_sqlite.py`](../testes/test_restauracao_sqlite.py) criam um banco sintetico com tabelas, indice, timestamps, valores nulos, diferentes tipos numericos, BLOBs, texto Unicode e `user_version=42`. O backup E.4.3 e copiado para outro diretorio temporario e validado ali; nenhum codigo de restauracao para uso operacional foi implementado.

Os cenarios confirmaram:

- `PRAGMA integrity_check` retorna `ok`.
- Versao, tabelas, indice, contagens e valores permanecem iguais.
- SHA-256 do backup corresponde ao da copia restaurada.
- Uma alteracao sintetica de bytes causa divergencia de hash e rejeicao pelo validador de teste.
- Arquivos vazios, truncados, invalidos e ausentes sao rejeitados.
- Destino existente nao e sobrescrito; destino igual a origem e falha de permissao sao tratados.
- A origem sintetica mantem hash, tamanho, schema e conteudo apos o backup/restauracao.
- Um backup concorrente com escrita sintetica pode ser restaurado como snapshot consistente e integro.

## 7. Resultado conjunto e interpretacao

Na execucao combinada de `test_backup_sqlite.py` e `test_restauracao_sqlite.py`, o runner reportou **26 casos contabilizados, 24 aprovados e 2 ignorados**; a saida foi `OK (skipped=2)`. Os dois casos ignorados sao os testes de symlink do E.4.3. Nao foram repetidos testes adicionais na consolidacao documental.

O resultado comprova criacao e recuperacao de backups **sinteticos em ambiente isolado**. Nao comprova que qualquer backup historico ou operacional seja integro/restauravel, nem homologa a recuperacao do banco de producao.

## 8. Limitacoes e riscos

1. Nenhum backup real de `dados/leituras.db` foi executado e nenhuma restauracao operacional foi realizada.
2. Os dois cenarios de symlink nao foram executados no Windows atual; a resolucao canonica existe no codigo, mas esses casos especificos nao foram comprovados nesse ambiente.
3. Nao existe log persistente automatico; o resultado permanece na saida de terminal/JSON, salvo se o operador o registrar por outro meio.
4. Nao ha agendamento periodico nem retencao implementada; nao ha exclusao automatica.
5. Nao foi confirmada segunda copia externa ou institucional. C: permanece um unico dominio de falha para banco e backups locais conhecidos.
6. O banco operacional esta sob OneDrive Desktop; sincronizacao de SQLite ativo nao foi demonstrada como backup consistente.
7. RPO, RTO, janela operacional e politica de retencao final continuam pendentes de aprovacao.
8. A ferramenta nao foi testada contra o volume, concorrencia ou duracao do banco operacional.

## 9. Criterios para homologacao futura

- Aprovar politica definitiva, RPO/RTO, retencao e destino externo/institucional.
- Executar um backup operacional controlado somente com autorizacao especifica e confirmar registro, integridade e hash sem interromper indevidamente a MAWS55.
- Testar a restauracao desse backup em ambiente isolado; nunca substituir diretamente `dados/leituras.db` durante a validacao.
- Definir como manter registro persistente de sucesso/falha e como alertar sobre falhas antes de criar agendamento.
- Validar os cenarios de symlink em Windows com ambiente que permita cria-los.
- Somente depois avaliar automacao e limpeza, com protecao para conservar o ultimo backup validado e registrar qualquer exclusao aprovada.

## 10. Estado do Bloco E.4

E.4.1 concluiu o inventario documental; E.4.2 recomendou uma politica minima ainda pendente de aprovacao definitiva; E.4.3 implementou backup manual; E.4.4 validou restauracao sintetica isolada; E.4.5 consolida os resultados.

**Conclusao:** implementacao e validacao isolada concluidas. A Fase 12 continua parcial; backup operacional, restauracao operacional, copia externa, RPO/RTO, retencao, automacao e monitoramento ainda nao estao homologados.
