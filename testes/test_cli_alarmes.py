"""Tests for the alarm-generation command line interface."""

import io
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from app import alarmes


class TestCliAlarmes(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tempdir.name, "alarmes.db")

    def tearDown(self):
        self.tempdir.cleanup()

    def criar_banco_vazio(self):
        with open(self.db_path, "wb"):
            pass

    def criar_fontes_com_candidatos(self):
        self.criar_banco_vazio()
        conn = sqlite3.connect(self.db_path)
        alarmes.consultas.inicializar_schema(conn)
        conn.executemany(
            "INSERT INTO meteorologia_15min (timestamp_15min) VALUES (?)",
            [("2025-01-01 08:00:00",), ("2025-01-01 08:30:00",)],
        )
        conn.execute(
            """INSERT INTO phb_leitura
               (ts_utc, ts_local, potencia_w, energia_intervalo_kwh, qualidade, arquivo)
               VALUES (?, ?, ?, ?, ?, ?)""",
            ("2025-06-29 08:45:00", "2025-06-29 05:45:00", 100, 0.1,
             "energia_diverge_da_potencia", "phb.xlsx"),
        )
        conn.execute(
            """INSERT INTO kstar_leitura (ts_utc, ts_local, hora_corrigida, qualidade)
               VALUES (?, ?, ?, ?)""",
            ("2025-08-01 08:00:00", "2025-08-01 05:00:00", 1, "hora_corrigida_+3h"),
        )
        conn.commit()
        conn.close()

    def executar_cli(self):
        saida = io.StringIO()
        erro = io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erro):
            codigo = alarmes.main(["--banco", self.db_path])
        return codigo, saida.getvalue(), erro.getvalue()

    def test_banco_valido_vazio_inicializa_schema_e_tem_sucesso(self):
        self.criar_banco_vazio()
        codigo, saida, erro = self.executar_cli()

        self.assertEqual(codigo, 0)
        self.assertEqual(erro, "")
        self.assertEqual(saida.splitlines(), [
            "Meteorologia: candidatos=0 inseridos=0 ignorados=0",
            "PHB: candidatos=0 inseridos=0 ignorados=0",
            "KSTAR: candidatos=0 inseridos=0 ignorados=0",
            "Total: candidatos=0 inseridos=0 ignorados=0",
        ])
        conn = sqlite3.connect(self.db_path)
        self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 10)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM historico_alarmes").fetchone()[0], 0
        )
        conn.close()

    def test_cli_imprime_resumo_e_grava_somente_em_historico_alarmes(self):
        self.criar_fontes_com_candidatos()
        conn = sqlite3.connect(self.db_path)
        antes = {
            tabela: conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
            for tabela in ("meteorologia_15min", "phb_leitura", "kstar_leitura")
        }
        conn.close()

        codigo, saida, erro = self.executar_cli()

        self.assertEqual(codigo, 0)
        self.assertEqual(erro, "")
        self.assertEqual(saida.splitlines(), [
            "Meteorologia: candidatos=1 inseridos=1 ignorados=0",
            "PHB: candidatos=1 inseridos=1 ignorados=0",
            "KSTAR: candidatos=1 inseridos=1 ignorados=0",
            "Total: candidatos=3 inseridos=3 ignorados=0",
        ])
        conn = sqlite3.connect(self.db_path)
        depois = {
            tabela: conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
            for tabela in antes
        }
        self.assertEqual(depois, antes)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM historico_alarmes").fetchone()[0], 3
        )
        conn.close()

    def test_alarmes_existentes_e_execucoes_repetidas_sao_idempotentes(self):
        self.criar_fontes_com_candidatos()
        conn = sqlite3.connect(self.db_path)
        self.assertEqual(
            alarmes.gerar_alarmes(conn),
            {"meteorologia": 1, "phb": 1, "kstar": 1, "total": 3},
        )
        conn.close()

        primeira = self.executar_cli()
        segunda = self.executar_cli()
        esperado = [
            "Meteorologia: candidatos=1 inseridos=0 ignorados=1",
            "PHB: candidatos=1 inseridos=0 ignorados=1",
            "KSTAR: candidatos=1 inseridos=0 ignorados=1",
            "Total: candidatos=3 inseridos=0 ignorados=3",
        ]
        for codigo, saida, erro in (primeira, segunda):
            self.assertEqual(codigo, 0)
            self.assertEqual(erro, "")
            self.assertEqual(saida.splitlines(), esperado)
        conn = sqlite3.connect(self.db_path)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM historico_alarmes").fetchone()[0], 3
        )
        conn.close()

    def test_caminho_inexistente_retorna_erro_sem_criar_arquivo(self):
        erro = io.StringIO()
        with redirect_stderr(erro):
            codigo = alarmes.main(["--banco", self.db_path])

        self.assertEqual(codigo, 1)
        self.assertIn("não existe", erro.getvalue())
        self.assertFalse(os.path.exists(self.db_path))

    def test_argumento_banco_e_obrigatorio(self):
        erro = io.StringIO()
        with redirect_stderr(erro), self.assertRaises(SystemExit) as contexto:
            alarmes.main([])
        self.assertEqual(contexto.exception.code, 2)
        self.assertIn("--banco", erro.getvalue())

    def test_help_retorna_codigo_zero(self):
        saida = io.StringIO()
        with redirect_stdout(saida), self.assertRaises(SystemExit) as contexto:
            alarmes.main(["--help"])
        self.assertEqual(contexto.exception.code, 0)
        self.assertIn("--banco BANCO", saida.getvalue())


if __name__ == "__main__":
    unittest.main()