"""Unit tests for the separate experimental GHI PR module."""

from datetime import datetime, timedelta
import os
import sqlite3
import sys
import unittest

import pandas as pd


PASTA_PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PASTA_PROJETO, "app"))

import pr_experimental  # noqa: E402


DATA = "2025-09-01"
INICIO_DIA = datetime(2025, 9, 1)


def timestamp_slot(indice, dia=INICIO_DIA):
    return (dia + timedelta(minutes=15 * indice)).strftime("%Y-%m-%d %H:%M:%S")


class TestPRGHIExperimental(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.executescript(
            """
            CREATE TABLE phb_leitura (
                ts_local TEXT NOT NULL,
                energia_intervalo_kwh REAL,
                qualidade TEXT
            );
            CREATE TABLE meteorologia_15min (
                timestamp_15min TEXT NOT NULL,
                ghi_lppyra02_w_m2 REAL,
                flag_ghi_lppyra02_w_m2 INTEGER,
                ghi_lpnet14_w_m2 REAL,
                flag_ghi_lpnet14_w_m2 INTEGER
            );
            """
        )

    def tearDown(self):
        self.conn.close()

    def inserir_phb(self, timestamp, energia=1.0, qualidade=None):
        self.conn.execute(
            "INSERT INTO phb_leitura (ts_local, energia_intervalo_kwh, qualidade) "
            "VALUES (?, ?, ?)",
            (timestamp, energia, qualidade),
        )

    def inserir_meteo(
        self,
        timestamp,
        ghi_lppyra02=0.0,
        flag_lppyra02=0,
        ghi_lpnet14=0.0,
        flag_lpnet14=0,
    ):
        self.conn.execute(
            """INSERT INTO meteorologia_15min
               (timestamp_15min, ghi_lppyra02_w_m2, flag_ghi_lppyra02_w_m2,
                ghi_lpnet14_w_m2, flag_ghi_lpnet14_w_m2)
               VALUES (?, ?, ?, ?, ?)""",
            (timestamp, ghi_lppyra02, flag_lppyra02, ghi_lpnet14, flag_lpnet14),
        )

    def linha_diaria(self, sensor="LPPYRA02", corte=20.0, potencia=100.0):
        return pr_experimental.calcular_pr_ghi_diario(
            self.conn, DATA, DATA, sensor, corte, potencia
        ).iloc[0]

    def test_formula_conhecida_e_filtros_de_corte_estrito(self):
        for indice in range(4):
            timestamp = timestamp_slot(indice)
            self.inserir_phb(timestamp, energia=6.25)
            self.inserir_meteo(timestamp, ghi_lppyra02=250, ghi_lpnet14=250)

        linha = self.linha_diaria()
        self.assertAlmostEqual(linha["energia_ac_kwh"], 25.0)
        self.assertAlmostEqual(linha["irradiacao_ghi_kwh_m2"], 0.25)
        self.assertAlmostEqual(linha["geracao_referencia_kwh"], 25.0)
        self.assertAlmostEqual(linha["pr_experimental"], 1.0)
        self.assertAlmostEqual(linha["pr_experimental_pct"], 100.0)
        self.assertEqual(linha["status"], pr_experimental.STATUS_VALIDO)
        self.assertEqual(linha["intervalos_pareados_validos"], 4)

        self.inserir_phb(timestamp_slot(4), energia=1.0)
        self.inserir_meteo(timestamp_slot(4), ghi_lppyra02=20, ghi_lpnet14=20)
        linha = self.linha_diaria()
        self.assertEqual(linha["intervalos_pareados_validos"], 4)
        self.assertNotIn("pr_acima_de_100_pct", linha["flags"])

    def test_pareamento_exato_nao_usa_tolerancia_ou_floor(self):
        self.inserir_phb(timestamp_slot(0), energia=1.0)
        self.inserir_meteo("2025-09-01 00:00:01", ghi_lppyra02=200)
        linha = self.linha_diaria()
        self.assertEqual(linha["intervalos_pareados_validos"], 0)
        self.assertTrue(pd.isna(linha["cobertura_observada_pct"]))
        self.assertTrue(pd.isna(linha["pr_experimental"]))

    def test_pareamento_com_intervalo_de_15_minutos_nao_e_aceito(self):
        self.inserir_phb(timestamp_slot(0), energia=1.0)
        self.inserir_meteo(timestamp_slot(1), ghi_lppyra02=200)
        linha = self.linha_diaria()
        self.assertEqual(linha["intervalos_pareados_validos"], 0)
        self.assertEqual(linha["intervalos_solares_observados"], 1)
        self.assertEqual(linha["cobertura_observada_pct"], 0.0)

    def test_filtros_de_energia_e_etiquetas_separadas_por_ponto_e_virgula(self):
        casos = [
            (0, None, None),
            (1, -0.1, None),
            (2, 1.0, "energia_diverge_da_potencia"),
            (3, 1.0, "outra; energia_diverge_da_potencia ; motivo"),
            (4, 1.0, "prefixo_energia_diverge_da_potencia_suffix"),
            (5, 1.0, None),
        ]
        for indice, energia, qualidade in casos:
            timestamp = timestamp_slot(indice)
            self.inserir_phb(timestamp, energia, qualidade)
            self.inserir_meteo(timestamp, ghi_lppyra02=100)

        linha = self.linha_diaria()
        self.assertEqual(linha["intervalos_phb_validos"], 2)
        self.assertEqual(linha["intervalos_pareados_validos"], 2)
        self.assertEqual(linha["registros_energia_divergente_excluidos"], 2)
        self.assertTrue(linha["energia_divergente_excluida"])
        self.assertIn("energia_divergente_excluida", linha["flags"])

    def test_irradiancia_nula_negativa_ou_com_flag_nao_e_valida(self):
        self.inserir_phb(timestamp_slot(0), energia=1.0)
        self.inserir_meteo(timestamp_slot(0), ghi_lppyra02=None)
        self.inserir_phb(timestamp_slot(1), energia=1.0)
        self.inserir_meteo(timestamp_slot(1), ghi_lppyra02=100, flag_lppyra02=1)
        self.inserir_phb(timestamp_slot(2), energia=1.0)
        self.inserir_meteo(timestamp_slot(2), ghi_lppyra02=-1)
        linha = self.linha_diaria()
        self.assertEqual(linha["intervalos_meteorologicos_validos"], 0)
        self.assertEqual(linha["intervalos_pareados_validos"], 0)

    def test_cobertura_civil_segue_presenca_das_duas_fontes(self):
        for indice in range(96):
            timestamp = timestamp_slot(indice)
            self.inserir_phb(timestamp, energia=0.0)
            self.inserir_meteo(timestamp)

        linha = self.linha_diaria()
        self.assertEqual(linha["cobertura_civil_pct"], 100.0)
        self.assertEqual(linha["intervalos_civis_esperados"], 96)
        self.assertEqual(linha["slots_civis_ausentes"], 0)
        self.assertTrue(pd.isna(linha["cobertura_observada_pct"]))
        self.assertEqual(linha["status"], pr_experimental.STATUS_INDISPONIVEL)

    def test_cobertura_observada_usa_uniao_dos_sensores_da_c4(self):
        for indice in range(3):
            timestamp = timestamp_slot(indice)
            self.inserir_phb(timestamp, energia=1.0)
            self.inserir_meteo(
                timestamp,
                ghi_lppyra02=100 if indice < 2 else 0,
                ghi_lpnet14=100 if indice == 2 else 0,
            )

        linha = self.linha_diaria("LPPYRA02")
        self.assertEqual(linha["intervalos_solares_observados"], 3)
        self.assertEqual(linha["intervalos_pareados_validos"], 2)
        self.assertAlmostEqual(linha["cobertura_observada_pct"], 200.0 / 3.0)

    def test_nao_faz_fallback_entre_sensores(self):
        timestamp = timestamp_slot(0)
        self.inserir_phb(timestamp, energia=1.0)
        self.inserir_meteo(timestamp, ghi_lppyra02=10, ghi_lpnet14=100)

        lppyra = self.linha_diaria("LPPYRA02")
        lpnet = self.linha_diaria("LPNET14")
        self.assertEqual(lppyra["intervalos_solares_observados"], 1)
        self.assertEqual(lppyra["intervalos_pareados_validos"], 0)
        self.assertEqual(lpnet["intervalos_pareados_validos"], 1)

    def test_limites_de_status_95_80_e_abaixo_de_80(self):
        for quantidade_pareada, status_esperado in (
            (19, pr_experimental.STATUS_VALIDO),
            (16, pr_experimental.STATUS_PARCIAL),
            (15, pr_experimental.STATUS_INDISPONIVEL),
        ):
            with self.subTest(quantidade_pareada=quantidade_pareada):
                self.conn.execute("DELETE FROM phb_leitura")
                self.conn.execute("DELETE FROM meteorologia_15min")
                for indice in range(20):
                    timestamp = timestamp_slot(indice)
                    self.inserir_meteo(timestamp, ghi_lppyra02=100)
                    if indice < quantidade_pareada:
                        self.inserir_phb(timestamp, energia=1.0)

                linha = self.linha_diaria()
                self.assertAlmostEqual(
                    linha["cobertura_observada_pct"],
                    quantidade_pareada / 20.0 * 100,
                )
                self.assertEqual(linha["status"], status_esperado)
                if status_esperado == pr_experimental.STATUS_INDISPONIVEL:
                    self.assertTrue(pd.isna(linha["pr_experimental"]))

    def test_sem_intervalos_solares_observados_fica_indisponivel(self):
        linha = self.linha_diaria()
        self.assertTrue(pd.isna(linha["cobertura_observada_pct"]))
        self.assertTrue(linha["sem_intervalos_solares_observados"])
        self.assertEqual(linha["status"], pr_experimental.STATUS_INDISPONIVEL)

    def test_energia_zero_e_valida_e_resulta_em_pr_zero(self):
        timestamp = timestamp_slot(0)
        self.inserir_phb(timestamp, energia=0.0)
        self.inserir_meteo(timestamp, ghi_lppyra02=100)
        linha = self.linha_diaria()
        self.assertEqual(linha["intervalos_phb_validos"], 1)
        self.assertEqual(linha["intervalos_pareados_validos"], 1)
        self.assertEqual(linha["energia_ac_kwh"], 0.0)
        self.assertEqual(linha["pr_experimental"], 0.0)

    def test_data_simples_inclui_dia_completo_e_fim_e_exclusivo_na_saida(self):
        timestamp = timestamp_slot(95)
        self.inserir_phb(timestamp, energia=1.0)
        self.inserir_meteo(timestamp, ghi_lppyra02=100)
        linha = self.linha_diaria()
        self.assertEqual(linha["inicio"], "2025-09-01 00:00:00")
        self.assertEqual(linha["fim"], "2025-09-02 00:00:00")
        self.assertEqual(linha["intervalos_pareados_validos"], 1)

    def test_validacao_de_sensor_periodo_corte_e_potencia(self):
        with self.assertRaises(ValueError):
            self.linha_diaria(sensor="sensor-desconhecido")
        with self.assertRaises(ValueError):
            self.linha_diaria(corte=-1)
        with self.assertRaises(ValueError):
            self.linha_diaria(potencia=0)
        with self.assertRaises(ValueError):
            self.linha_diaria(potencia=-100)
        with self.assertRaises(ValueError):
            pr_experimental.calcular_pr_ghi_diario(
                self.conn, "2025-05-19", DATA, "LPPYRA02"
            )
        with self.assertRaises(ValueError):
            pr_experimental.calcular_pr_ghi_diario(
                self.conn, "2025-09-02", DATA, "LPPYRA02"
            )
        with self.assertRaises(ValueError):
            pr_experimental.calcular_pr_ghi_diario(
                self.conn, "2025-09-01 00:00:00", DATA, "LPPYRA02"
            )

    def test_timestamps_phb_duplicados_sao_excluidos_sem_escolha_arbitraria(self):
        timestamp = timestamp_slot(0)
        self.inserir_phb(timestamp, energia=1.0)
        self.inserir_phb(timestamp, energia=2.0)
        self.inserir_meteo(timestamp, ghi_lppyra02=100)
        linha = self.linha_diaria()
        self.assertEqual(linha["intervalos_phb_validos"], 0)
        self.assertEqual(linha["intervalos_pareados_validos"], 0)
        self.assertEqual(linha["registros_phb_duplicados_excluidos"], 2)
        self.assertTrue(linha["timestamps_duplicados_excluidos"])

    def test_timestamp_meteorologico_duplicado_e_reportado(self):
        timestamp = timestamp_slot(0)
        self.inserir_meteo(timestamp, ghi_lppyra02=100)
        self.inserir_meteo(timestamp, ghi_lppyra02=200)
        with self.assertRaisesRegex(ValueError, "duplicado"):
            self.linha_diaria()

    def test_periodo_agrega_razao_das_somas_e_nao_media_diaria(self):
        for indice in range(4):
            timestamp = timestamp_slot(indice)
            self.inserir_phb(timestamp, energia=5.0)
            self.inserir_meteo(timestamp, ghi_lppyra02=250)

        segundo_dia = datetime(2025, 9, 2)
        timestamp = timestamp_slot(0, segundo_dia)
        self.inserir_phb(timestamp, energia=5.0)
        self.inserir_meteo(timestamp, ghi_lppyra02=200)

        diarios = pr_experimental.calcular_pr_ghi_diario(
            self.conn, DATA, "2025-09-02", "LPPYRA02", 20, 100
        )
        periodo = pr_experimental.calcular_pr_ghi_periodo(
            self.conn, DATA, "2025-09-02", "LPPYRA02", 20, 100
        ).iloc[0]
        self.assertAlmostEqual(diarios.iloc[0]["pr_experimental"], 0.8)
        self.assertAlmostEqual(diarios.iloc[1]["pr_experimental"], 1.0)
        self.assertAlmostEqual(periodo["pr_experimental"], 25.0 / 30.0)
        self.assertAlmostEqual(periodo["pr_experimental_pct"], 83.3333333333)
        self.assertEqual(periodo["dias_validos"], 2)
        self.assertEqual(periodo["dias_parciais"], 0)
        self.assertEqual(periodo["dias_indisponiveis"], 0)

    def test_cobertura_do_periodo_e_ponderada_pelos_slots_observados(self):
        timestamp = timestamp_slot(0)
        self.inserir_phb(timestamp, energia=1.0)
        self.inserir_meteo(timestamp, ghi_lppyra02=100)

        segundo_dia = datetime(2025, 9, 2)
        for indice in range(19):
            self.inserir_meteo(
                timestamp_slot(indice, segundo_dia),
                ghi_lppyra02=100,
            )

        periodo = pr_experimental.calcular_pr_ghi_periodo(
            self.conn, DATA, "2025-09-02", "LPPYRA02", 20, 100
        ).iloc[0]
        self.assertEqual(periodo["intervalos_solares_observados"], 20)
        self.assertEqual(periodo["intervalos_pareados_validos"], 1)
        self.assertEqual(periodo["cobertura_observada_pct"], 5.0)
        self.assertEqual(periodo["status"], pr_experimental.STATUS_INDISPONIVEL)
        self.assertEqual(periodo["dias_validos"], 1)
        self.assertEqual(periodo["dias_indisponiveis"], 1)

    def test_potencia_e_sensor_sao_parametros_e_comparacao_nao_funde_series(self):
        timestamp = timestamp_slot(0)
        self.inserir_phb(timestamp, energia=10.0)
        self.inserir_meteo(timestamp, ghi_lppyra02=200, ghi_lpnet14=100)

        resultado_100 = pr_experimental.calcular_pr_ghi_periodo(
            self.conn, DATA, DATA, "LPPYRA02", 20, 100
        ).iloc[0]
        resultado_140 = pr_experimental.calcular_pr_ghi_periodo(
            self.conn, DATA, DATA, "LPPYRA02", 20, 140
        ).iloc[0]
        resultado_14025 = pr_experimental.calcular_pr_ghi_periodo(
            self.conn, DATA, DATA, "LPPYRA02", 20, 140.25
        ).iloc[0]
        self.assertAlmostEqual(resultado_100["pr_experimental"], 2.0)
        self.assertNotEqual(resultado_140["pr_experimental"], resultado_14025["pr_experimental"])
        self.assertEqual(
            resultado_140["potencia_instalada_status"], "hipotese_nao_confirmada"
        )

        comparacao = pr_experimental.comparar_sensores_pr(
            self.conn, DATA, DATA, 20, 100
        )
        self.assertEqual(set(comparacao["sensor"]), {"LPPYRA02", "LPNET14"})
        self.assertNotEqual(
            comparacao.loc[
                comparacao["sensor"] == "LPPYRA02", "irradiacao_ghi_kwh_m2"
            ].iloc[0],
            comparacao.loc[
                comparacao["sensor"] == "LPNET14", "irradiacao_ghi_kwh_m2"
            ].iloc[0],
        )

    def test_pr_acima_de_100_permanece_visivel_com_flag(self):
        timestamp = timestamp_slot(0)
        self.inserir_phb(timestamp, energia=10.0)
        self.inserir_meteo(timestamp, ghi_lppyra02=100)
        linha = self.linha_diaria(potencia=10)
        self.assertGreater(linha["pr_experimental_pct"], 100.0)
        self.assertTrue(linha["pr_acima_de_100_pct"])
        self.assertIn("pr_acima_de_100_pct", linha["flags"])


if __name__ == "__main__":
    unittest.main()
