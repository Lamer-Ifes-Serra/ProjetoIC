import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.fontes import (
    ContextoLeitura,
    FonteArquivoKSTAR,
    FonteArquivoPHB,
    QualidadeRegistro,
    RegistroNormalizado,
    TipoRegistro,
)
from app.fontes.persistencia import (
    ConflitoPersistencia,
    FalhaTransacao,
    LotePersistenciaInvalido,
    PersistenciaSinteticaProibida,
    RepositorioRegistrosSQLite,
    ResultadoPersistencia,
    SchemaPersistenciaInvalido,
    registro_de_linha_sqlite,
    registro_para_dict,
    registro_para_json,
)


UTC = timezone.utc
INICIO = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
FIM = INICIO + timedelta(days=2)
INGESTAO = datetime(2026, 12, 10, 15, 5, tzinfo=UTC)


def criar_registro(**alteracoes):
    dados = {
        "equipamento_id": "usina-phb",
        "fonte_sistema": "phb",
        "tipo_registro": TipoRegistro.MEDICAO,
        "timestamp_utc": INICIO,
        "timestamp_local": INICIO.astimezone(timezone(timedelta(hours=-3))),
        "variavel": "potencia_ativa",
        "valor": 10.0,
        "unidade": "W",
        "qualidade": QualidadeRegistro.VALIDO,
        "qualidade_detalhe": ("origem_csv",),
        "origem_transacao": "arquivo-phb-a",
        "ingerido_em_utc": INGESTAO,
        "arquivo_origem": "normalizado_phb.csv",
        "linha_origem": 2,
        "protocolo": "CSV",
        "adaptador_versao": "1",
        "schema_versao": 1,
        "metadados": {
            "coluna_origem": "potencia_w",
            "fonte_csv_normalizado": True,
        },
    }
    dados.update(alteracoes)
    return RegistroNormalizado(**dados)


def criar_repositorio(clock=None):
    conn = sqlite3.connect(":memory:")
    repositorio = RepositorioRegistrosSQLite(
        conn,
        clock=clock or (lambda: INGESTAO),
    )
    repositorio.preparar_schema()
    return conn, repositorio


def persistir(repositorio, registros, **alteracoes):
    argumentos = {
        "fonte_sistema": "phb",
        "equipamento_id": "usina-phb",
        "inicio_consulta_utc": INICIO,
        "fim_consulta_utc": FIM,
        "execucao_id": "execucao-teste",
    }
    argumentos.update(alteracoes)
    return repositorio.persistir(registros, **argumentos)


class TestSerializacaoRegistros(unittest.TestCase):
    def test_json_e_deterministico_e_preserva_utc_e_metadados(self):
        registro = criar_registro()

        primeiro = registro_para_json(registro)
        segundo = registro_para_json(registro)
        dados = registro_para_dict(registro)

        self.assertEqual(primeiro, segundo)
        self.assertIn('"timestamp_utc":"2026-12-10T15:00:00+00:00"', primeiro)
        self.assertEqual(
            json.loads(primeiro)["metadados"],
            {
                "coluna_origem": "potencia_w",
                "fonte_csv_normalizado": True,
            },
        )
        self.assertEqual(dados["qualidade_detalhe"], ["origem_csv"])

    def test_registro_sqlite_reconstroi_canal_nulo_e_campos(self):
        conn, repositorio = criar_repositorio()
        self.addCleanup(repositorio.fechar)
        original = criar_registro(canal=None)
        persistir(repositorio, (original,))
        conn.row_factory = sqlite3.Row
        linha = conn.execute("SELECT * FROM registros_normalizados").fetchone()

        recuperado = registro_de_linha_sqlite(linha)

        self.assertIsNone(recuperado.canal)
        self.assertEqual(recuperado.timestamp_utc, original.timestamp_utc)
        self.assertEqual(recuperado.timestamp_local, original.timestamp_local)
        self.assertEqual(recuperado.metadados, original.metadados)

    def test_json_rejeita_registro_nao_serializavel(self):
        with self.assertRaises(TypeError):
            registro_para_json(object())


class TestRepositorioRegistrosSQLite(unittest.TestCase):
    def setUp(self):
        self.conn, self.repositorio = criar_repositorio()
        self.addCleanup(self.repositorio.fechar)

    def test_schema_idempotente_com_indices_e_tabelas(self):
        self.repositorio.preparar_schema()
        tabelas = {
            linha[0]
            for linha in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

        self.assertTrue(
            {
                "registros_normalizados",
                "conflitos_registros_normalizados",
                "execucoes_ingestao",
            }.issubset(tabelas)
        )
        self.assertTrue(
            self.conn.execute(
                "PRAGMA index_list('registros_normalizados')"
            ).fetchall()
        )

    def test_conexao_explicita_e_schema_obrigatorio(self):
        with self.assertRaises(TypeError):
            RepositorioRegistrosSQLite(":memory:")
        outro = RepositorioRegistrosSQLite(sqlite3.connect(":memory:"))
        with self.assertRaises(SchemaPersistenciaInvalido):
            outro.contar()
        outro.fechar()

    def test_nao_assume_controle_de_transacao_aberta_pelo_chamador(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE controle_chamador (valor INTEGER)")
        conn.execute("INSERT INTO controle_chamador VALUES (1)")
        repositorio = RepositorioRegistrosSQLite(conn)
        self.addCleanup(repositorio.fechar)

        with self.assertRaises(FalhaTransacao):
            repositorio.preparar_schema()

        self.assertTrue(conn.in_transaction)
        self.assertEqual(conn.execute("SELECT valor FROM controle_chamador").fetchone()[0], 1)

    def test_schema_incompativel_e_rejeitado(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE registros_normalizados (id INTEGER PRIMARY KEY)")
        repositorio = RepositorioRegistrosSQLite(conn)
        self.addCleanup(repositorio.fechar)

        with self.assertRaises(SchemaPersistenciaInvalido):
            repositorio.preparar_schema()
        self.assertFalse(repositorio._schema_preparado)

    def test_lote_vazio_registra_execucao_concluida(self):
        resultado = persistir(self.repositorio, ())
        execucao = self.conn.execute(
            "SELECT status, registros_recebidos, registros_inseridos "
            "FROM execucoes_ingestao WHERE execucao_id = ?",
            (resultado.execucao_id,),
        ).fetchone()

        self.assertEqual(resultado.registros_recebidos, 0)
        self.assertEqual(resultado.transacao_confirmada, True)
        self.assertEqual(execucao, ("concluida", 0, 0))

    def test_insere_varios_registros_e_busca_por_chave(self):
        primeiro = criar_registro()
        segundo = criar_registro(
            timestamp_utc=INICIO + timedelta(minutes=15),
            variavel="energia_intervalo",
            valor=0.25,
            unidade="kWh",
            canal="fase_1",
        )

        resultado = persistir(self.repositorio, (primeiro, segundo))

        self.assertEqual(resultado.registros_inseridos, 2)
        self.assertEqual(self.repositorio.contar(), 2)
        self.assertEqual(
            self.repositorio.buscar_por_chave(primeiro.chave_natural),
            primeiro,
        )
        self.assertEqual(
            self.repositorio.buscar_por_chave(
                ("usina-phb", INICIO, "inexistente", None)
            ),
            None,
        )

    def test_canal_nulo_e_vazio_compartilham_chave_natural(self):
        persistir(self.repositorio, (criar_registro(canal=None),))
        repetido = criar_registro(canal="")

        resultado = persistir(
            self.repositorio,
            (repetido,),
            execucao_id="segunda-execucao",
        )

        canal_salvo = self.conn.execute(
            "SELECT canal FROM registros_normalizados"
        ).fetchone()[0]
        self.assertEqual(canal_salvo, "")
        self.assertEqual(resultado.registros_duplicados, 1)

    def test_canais_diferentes_sao_chaves_distintas(self):
        resultado = persistir(
            self.repositorio,
            (
                criar_registro(canal="pv1"),
                criar_registro(canal="pv2"),
            ),
        )

        self.assertEqual(resultado.registros_inseridos, 2)
        self.assertEqual(self.repositorio.contar(), 2)

    def test_duplicata_ignora_diferencas_de_proveniencia(self):
        original = criar_registro()
        persistir(self.repositorio, (original,))
        repetido = replace(
            original,
            origem_transacao="arquivo-phb-b",
            arquivo_origem="segunda_leitura.csv",
            linha_origem=99,
            ingerido_em_utc=INGESTAO + timedelta(hours=1),
            adaptador_versao="2",
            metadados={"coluna_origem": "outra_coluna"},
        )

        resultado = persistir(
            self.repositorio,
            (repetido,),
            execucao_id="duplicata-proveniencia",
        )

        self.assertEqual(resultado.registros_duplicados, 1)
        self.assertEqual(resultado.registros_conflitantes, 0)
        self.assertEqual(self.repositorio.contar(), 1)

    def test_duplicatas_identicas_no_mesmo_lote_sao_contadas(self):
        original = criar_registro(origem_transacao="arquivo-a")
        repetido = replace(
            original,
            origem_transacao="arquivo-b",
            arquivo_origem="segunda_leitura.csv",
            linha_origem=20,
        )

        resultado = persistir(self.repositorio, (repetido, original))

        self.assertEqual(resultado.registros_inseridos, 1)
        self.assertEqual(resultado.registros_duplicados, 1)
        self.assertEqual(resultado.registros_conflitantes, 0)
        self.assertEqual(self.repositorio.contar(), 1)

    def test_metadados_diferentes_nao_criam_conflito(self):
        original = criar_registro()
        persistir(self.repositorio, (original,))
        repetido = replace(
            original,
            metadados={"coluna_origem": "pv1_w"},
        )

        resultado = persistir(
            self.repositorio,
            (repetido,),
            execucao_id="metadados-alterados",
        )

        self.assertEqual(resultado.registros_duplicados, 1)
        self.assertEqual(resultado.registros_conflitantes, 0)

    def test_cada_campo_semantico_diferente_e_conflito(self):
        alteracoes = (
            {"valor": 11.0},
            {"unidade": "kW"},
            {"qualidade": QualidadeRegistro.CORRIGIDO},
            {"qualidade_detalhe": ("corrigido",)},
            {"valor_original": "11"},
            {"unidade_original": "kW"},
            {"escala_aplicada": 0.001},
            {"deslocamento_aplicado": 1.0},
        )
        for indice, diferenca in enumerate(alteracoes):
            with self.subTest(diferenca=diferenca):
                timestamp = INICIO + timedelta(minutes=indice)
                original = criar_registro(timestamp_utc=timestamp)
                recebido = replace(original, **diferenca)
                resultado = persistir(
                    self.repositorio,
                    (original,),
                    execucao_id=f"base-{indice}",
                )
                self.assertEqual(resultado.registros_inseridos, 1)
                conflito = persistir(
                    self.repositorio,
                    (recebido,),
                    execucao_id=f"conflito-{indice}",
                )
                self.assertEqual(conflito.registros_conflitantes, 1)
                self.assertEqual(conflito.conflitos_registrados, 1)

    def test_conflito_no_mesmo_lote_nao_escolhe_vencedor_por_ordem(self):
        primeiro = criar_registro(origem_transacao="a", valor=10.0)
        segundo = criar_registro(origem_transacao="b", valor=20.0)
        terceiro = criar_registro(origem_transacao="c", valor=30.0)

        resultado_a = persistir(
            self.repositorio,
            (primeiro, segundo, terceiro),
            execucao_id="conflito-ab",
        )
        self.assertEqual(self.repositorio.contar(), 0)
        conflitos_a = self.repositorio.buscar_conflitos(status=None)

        _, repositorio_b = criar_repositorio()
        self.addCleanup(repositorio_b.fechar)
        resultado_b = persistir(
            repositorio_b,
            (terceiro, segundo, primeiro),
            execucao_id="conflito-ba",
        )
        conflitos_b = repositorio_b.buscar_conflitos(status=None)

        self.assertEqual(resultado_a.registros_inseridos, 0)
        self.assertEqual(resultado_a.registros_conflitantes, 3)
        self.assertEqual(resultado_a.conflitos_registrados, 2)
        self.assertEqual(resultado_b.registros_inseridos, 0)
        self.assertEqual(resultado_b.registros_conflitantes, 3)
        self.assertEqual(resultado_b.conflitos_registrados, 2)
        self.assertEqual(
            tuple(
                (
                    conflito["registro_existente_json"],
                    conflito["registro_recebido_json"],
                )
                for conflito in conflitos_a
            ),
            tuple(
                (
                    conflito["registro_existente_json"],
                    conflito["registro_recebido_json"],
                )
                for conflito in conflitos_b
            ),
        )

    def test_conflito_padrao_registra_pendente_sem_substituir(self):
        original = criar_registro()
        persistir(self.repositorio, (original,))
        recebido = replace(
            original,
            valor=99.0,
            origem_transacao="outra-origem",
        )

        resultado = persistir(
            self.repositorio,
            (recebido,),
            execucao_id="conflito-padrao",
        )

        conflito = self.repositorio.buscar_conflitos()
        atual = self.repositorio.buscar_por_chave(original.chave_natural)
        self.assertEqual(resultado.registros_conflitantes, 1)
        self.assertEqual(atual.valor, original.valor)
        self.assertEqual(len(conflito), 1)
        self.assertEqual(conflito[0]["status"], "pendente")
        self.assertEqual(
            json.loads(conflito[0]["registro_recebido_json"])["valor"],
            99.0,
        )

    def test_modo_estrito_reverte_lote_e_registra_execucao_revertida(self):
        original = criar_registro(timestamp_utc=INICIO + timedelta(minutes=10))
        persistir(self.repositorio, (original,), execucao_id="baseline")
        registro_novo = criar_registro(
            timestamp_utc=INICIO + timedelta(minutes=1),
            variavel="energia_intervalo",
            valor=0.2,
            unidade="kWh",
        )
        recebido_conflitante = replace(original, valor=22.0)

        with self.assertRaises(ConflitoPersistencia):
            persistir(
                self.repositorio,
                (registro_novo, recebido_conflitante),
                execucao_id="lote-estrito",
                falhar_em_conflito=True,
            )

        self.assertEqual(self.repositorio.contar(), 1)
        self.assertEqual(self.repositorio.buscar_conflitos(), ())
        execucao = self.conn.execute(
            "SELECT status, registros_inseridos FROM execucoes_ingestao "
            "WHERE execucao_id = 'lote-estrito'"
        ).fetchone()
        self.assertEqual(execucao, ("revertida", 1))

    def test_lotes_mistos_e_dados_fora_do_periodo_sao_rejeitados(self):
        kstar = criar_registro(
            equipamento_id="kstar-inv01",
            fonte_sistema="kstar",
            timestamp_utc=INICIO + timedelta(minutes=1),
        )
        fora_periodo = criar_registro(timestamp_utc=FIM + timedelta(seconds=1))
        for lote in (
            (criar_registro(), kstar),
            (fora_periodo,),
        ):
            with self.subTest(lote=lote):
                with self.assertRaises(LotePersistenciaInvalido):
                    persistir(
                        self.repositorio,
                        lote,
                        execucao_id=f"rejeitado-{len(lote)}",
                    )
        self.assertEqual(self.repositorio.contar(), 0)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM execucoes_ingestao").fetchone()[0],
            0,
        )

    def test_fonte_equipamento_e_timestamps_declarados_sao_validados(self):
        with self.assertRaises(LotePersistenciaInvalido):
            persistir(
                self.repositorio,
                (criar_registro(),),
                fonte_sistema="kstar",
                execucao_id="fonte-incorreta",
            )
        with self.assertRaises(LotePersistenciaInvalido):
            persistir(
                self.repositorio,
                (criar_registro(),),
                equipamento_id="phb-inv01",
                execucao_id="equipamento-incorreto",
            )
        with self.assertRaises(LotePersistenciaInvalido):
            persistir(
                self.repositorio,
                (criar_registro(),),
                inicio_consulta_utc=INICIO + timedelta(seconds=1),
                execucao_id="timestamp-incorreto",
            )
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM execucoes_ingestao").fetchone()[0], 0)

    def test_sinteticos_bloqueados_por_padrao_e_permitidos_explicitamente(self):
        sintetico = criar_registro(
            equipamento_id="fonte-simulada",
            fonte_sistema="infraestrutura",
            metadados={"sintetico": True},
        )
        argumentos = {
            "fonte_sistema": "infraestrutura",
            "equipamento_id": "fonte-simulada",
        }

        with self.assertRaises(PersistenciaSinteticaProibida):
            persistir(
                self.repositorio,
                (sintetico,),
                execucao_id="sintetico-bloqueado",
                **argumentos,
            )
        permitido = persistir(
            self.repositorio,
            (sintetico,),
            execucao_id="sintetico-permitido",
            permitir_sinteticos=True,
            **argumentos,
        )

        self.assertEqual(permitido.registros_inseridos, 1)

    def test_lote_nao_pode_misturar_dados_sinteticos_e_reais(self):
        real = criar_registro(
            equipamento_id="fonte-simulada",
            fonte_sistema="infraestrutura",
        )
        sintetico = replace(real, timestamp_utc=INICIO + timedelta(minutes=1),
                            metadados={"sintetico": True})

        with self.assertRaises(LotePersistenciaInvalido):
            persistir(
                self.repositorio,
                (real, sintetico),
                fonte_sistema="infraestrutura",
                equipamento_id="fonte-simulada",
                permitir_sinteticos=True,
            )

    def test_execucao_registra_contagens_e_status_concluido(self):
        registros = (criar_registro(), criar_registro(timestamp_utc=INICIO + timedelta(minutes=1)))
        resultado = persistir(self.repositorio, registros, execucao_id="auditoria")
        linha = self.conn.execute(
            "SELECT fonte_sistema, equipamento_id, status, registros_recebidos, "
            "registros_inseridos, registros_duplicados, registros_conflitantes, "
            "registros_invalidos, finalizado_em_utc "
            "FROM execucoes_ingestao WHERE execucao_id = 'auditoria'"
        ).fetchone()

        self.assertEqual(
            linha,
            ("phb", "usina-phb", "concluida", 2, 2, 0, 0, 0, INGESTAO.isoformat()),
        )
        self.assertEqual(resultado.registros_recebidos, 2)
        self.assertEqual(
            resultado.registros_recebidos,
            resultado.registros_inseridos
            + resultado.registros_duplicados
            + resultado.registros_conflitantes
            + resultado.registros_invalidos,
        )

    def test_erro_sqlite_reverte_lote_e_audita_falha(self):
        base = criar_registro()
        persistir(self.repositorio, (base,), execucao_id="base")
        self.conn.execute(
            """
            CREATE TRIGGER falha_insercao
            BEFORE INSERT ON registros_normalizados
            WHEN NEW.variavel = 'erro_injetado'
            BEGIN
                SELECT RAISE(ABORT, 'falha de teste');
            END
            """
        )
        primeiro = criar_registro(
            timestamp_utc=INICIO + timedelta(minutes=1),
            variavel="nova_medicao",
        )
        falha = criar_registro(
            timestamp_utc=INICIO + timedelta(minutes=2),
            variavel="erro_injetado",
        )

        with self.assertRaises(FalhaTransacao):
            persistir(
                self.repositorio,
                (primeiro, falha),
                execucao_id="falha-trigger",
            )

        self.assertEqual(self.repositorio.contar(), 1)
        status = self.conn.execute(
            "SELECT status FROM execucoes_ingestao WHERE execucao_id = 'falha-trigger'"
        ).fetchone()[0]
        self.assertEqual(status, "falhou")

    def test_lote_de_mil_registros_usa_uma_transacao(self):
        registros = tuple(
            criar_registro(
                timestamp_utc=INICIO + timedelta(minutes=indice),
                valor=float(indice),
            )
            for indice in range(1000)
        )
        comandos = []
        self.conn.set_trace_callback(comandos.append)

        resultado = persistir(
            self.repositorio,
            registros,
            fim_consulta_utc=INICIO + timedelta(minutes=1000),
            execucao_id="lote-mil",
        )
        self.conn.set_trace_callback(None)

        self.assertEqual(resultado.registros_inseridos, 1000)
        self.assertEqual(self.repositorio.contar(), 1000)
        self.assertEqual(sum(comando.upper() == "BEGIN IMMEDIATE" for comando in comandos), 1)
        self.assertEqual(sum(comando.upper() == "COMMIT" for comando in comandos), 1)

    def test_importar_modulo_nao_abre_sqlite(self):
        raiz = Path(__file__).resolve().parents[1]
        codigo = (
            "import sqlite3\n"
            "def proibido(*args, **kwargs):\n"
            "    raise AssertionError('sqlite3.connect não deveria ser chamado')\n"
            "sqlite3.connect = proibido\n"
            "import app.fontes.persistencia\n"
        )
        subprocess.run(
            [sys.executable, "-c", codigo],
            cwd=raiz,
            check=True,
            capture_output=True,
            text=True,
        )


class TestIntegracaoAdaptadoresPersistencia(unittest.TestCase):
    def setUp(self):
        self.conn, self.repositorio = criar_repositorio()
        self.addCleanup(self.repositorio.fechar)
        self.diretorio = tempfile.TemporaryDirectory()
        self.addCleanup(self.diretorio.cleanup)
        self.raiz = Path(self.diretorio.name)
        self.contexto = ContextoLeitura(INICIO, FIM)

    def escrever_csv(self, nome, colunas, linha):
        caminho = self.raiz / nome
        with caminho.open("w", encoding="utf-8-sig", newline="") as arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=colunas)
            escritor.writeheader()
            escritor.writerow(linha)
        return caminho

    def persistir_resultado(self, resultado, execucao_id):
        return self.repositorio.persistir(
            resultado.registros,
            fonte_sistema=resultado.fonte,
            equipamento_id=resultado.equipamento_id,
            inicio_consulta_utc=resultado.inicio_consulta_utc,
            fim_consulta_utc=resultado.fim_consulta_utc,
            execucao_id=execucao_id,
        )

    def test_phb_adapter_idempotente_e_conflito_na_persistencia(self):
        colunas = (
            "ts_local", "ts_utc", "modo_texto", "inversores_ativos",
            "inversores_total", "i_ac_1_a", "i_ac_2_a", "i_ac_3_a",
            "potencia_w", "energia_intervalo_kwh", "temperatura_c",
            "qualidade", "arquivo",
        )
        linha = {coluna: "" for coluna in colunas}
        linha.update(
            {
                "ts_local": INICIO.astimezone(timezone(timedelta(hours=-3))).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "ts_utc": INICIO.strftime("%Y-%m-%d %H:%M:%S"),
                "potencia_w": "10.0",
                "qualidade": "ok",
                "arquivo": "amostra_phb.csv",
            }
        )
        caminho = self.escrever_csv("phb.csv", colunas, linha)
        resultado_fonte = FonteArquivoPHB(caminho).ler(self.contexto)

        primeira = self.persistir_resultado(resultado_fonte, "phb-1")
        segunda = self.persistir_resultado(resultado_fonte, "phb-2")
        alterado = replace(resultado_fonte.registros[0], valor=11.0)
        terceira = self.repositorio.persistir(
            (alterado,),
            fonte_sistema="phb",
            equipamento_id="usina-phb",
            inicio_consulta_utc=INICIO,
            fim_consulta_utc=FIM,
            execucao_id="phb-3",
        )

        self.assertEqual(primeira.registros_inseridos, 1)
        self.assertEqual(segunda.registros_duplicados, 1)
        self.assertEqual(terceira.registros_conflitantes, 1)
        self.assertEqual(self.repositorio.contar(), 1)

    def test_kstar_adapter_idempotente_em_execucoes_separadas(self):
        colunas = (
            "ts_local", "ts_utc", "modo", "modo_original", "modo_inferido",
            "pv1_v", "pv2_v", "pv3_v", "pv1_a", "pv2_a", "pv3_a",
            "pv1_w", "pv2_w", "pv3_w", "potencia_w", "energia_total_kwh",
            "energia_intervalo_kwh", "temp_radiador_c", "hora_corrigida",
            "qualidade", "arquivo",
        )
        linha = {coluna: "" for coluna in colunas}
        linha.update(
            {
                "ts_local": INICIO.astimezone(timezone(timedelta(hours=-3))).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "ts_utc": INICIO.strftime("%Y-%m-%d %H:%M:%S"),
                "potencia_w": "20.0",
                "qualidade": "ok",
                "arquivo": "amostra_kstar.csv",
            }
        )
        caminho = self.escrever_csv("kstar.csv", colunas, linha)
        resultado_fonte = FonteArquivoKSTAR(caminho).ler(self.contexto)

        primeira = self.persistir_resultado(resultado_fonte, "kstar-1")
        segunda = self.persistir_resultado(resultado_fonte, "kstar-2")
        execucoes = self.conn.execute(
            "SELECT fonte_sistema, status FROM execucoes_ingestao ORDER BY id"
        ).fetchall()

        self.assertEqual(primeira.registros_inseridos, 1)
        self.assertEqual(segunda.registros_duplicados, 1)
        self.assertEqual(execucoes, [("kstar", "concluida"), ("kstar", "concluida")])
        self.assertEqual(self.repositorio.contar(), 1)


if __name__ == "__main__":
    unittest.main()
