"""App-level tests for the isolated experimental GHI PR dashboard page."""

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT, "app"))

import banco  # noqa: E402
import consultas  # noqa: E402
import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402


TIMESTAMP_INICIAL = datetime(2025, 9, 1, 10, 0)
COLUNAS_GHI = """
    ghi_lppyra02_w_m2 REAL,
    flag_ghi_lppyra02_w_m2 INTEGER,
    ghi_lpnet14_w_m2 REAL,
    flag_ghi_lpnet14_w_m2 INTEGER
"""


class TestDashboardPRExperimental(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tempdir, "dashboard.db")
        self.relatorios_path = os.path.join(self.tempdir, "relatorios.db")
        self.db_original = banco.DB_PATH
        self.env_original = os.environ.get("PROJETOIC_RELATORIOS_DB_PATH")
        banco.DB_PATH = self.db_path
        os.environ["PROJETOIC_RELATORIOS_DB_PATH"] = self.relatorios_path
        self.conn = sqlite3.connect(self.db_path)
        consultas.inicializar_schema(self.conn)
        self.conn.execute("CREATE TABLE historico_anual_inversores (inversor TEXT)")
        self.conn.execute("CREATE TABLE historico_anual_usina (ano INTEGER)")
        self.conn.execute(
            """INSERT INTO leitura_15min
               (timestamp_15min, potencia_fv_kw, INV01, INV02, INV03, INV04,
                ghi_lppyra02_w_m2, ghi_lpnet14_w_m2,
                meteorologia_disponivel, ghi_disponivel)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "2025-09-01 10:00:00",
                10.0,
                2.5,
                2.5,
                2.5,
                2.5,
                200.0,
                200.0,
                1,
                1,
            ),
        )
        self.conn.commit()
        st.cache_data.clear()

    def tearDown(self):
        self.conn.close()
        banco.DB_PATH = self.db_original
        if self.env_original is None:
            os.environ.pop("PROJETOIC_RELATORIOS_DB_PATH", None)
        else:
            os.environ["PROJETOIC_RELATORIOS_DB_PATH"] = self.env_original
        st.cache_data.clear()
        shutil.rmtree(self.tempdir, ignore_errors=True)

    def criar_banco_relatorios(
        self,
        incluir_phb=True,
        incluir_meteorologia=True,
        amostras=True,
        sem_pareamento=False,
        energia_divergente=False,
        intervalos_phb=20,
        datas=("2025-09-01",),
    ):
        conn = sqlite3.connect(self.relatorios_path)
        if incluir_phb:
            conn.execute(
                """CREATE TABLE phb_leitura (
                       ts_local TEXT NOT NULL,
                       energia_intervalo_kwh REAL,
                       qualidade TEXT
                   )"""
            )
        if incluir_meteorologia:
            conn.execute(
                f"""CREATE TABLE meteorologia_15min (
                        timestamp_15min TEXT NOT NULL,
                        {COLUNAS_GHI}
                    )"""
            )

        if amostras and incluir_phb:
            for dia in datas:
                inicio = datetime.fromisoformat(f"{dia} 10:00:00")
                for indice in range(intervalos_phb):
                    timestamp = (
                        inicio + timedelta(minutes=15 * indice)
                    ).strftime("%Y-%m-%d %H:%M:%S")
                    qualidade = (
                        "energia_diverge_da_potencia" if energia_divergente else None
                    )
                    conn.execute(
                        """INSERT INTO phb_leitura
                           (ts_local, energia_intervalo_kwh, qualidade)
                           VALUES (?, ?, ?)""",
                        (timestamp, 1.0, qualidade),
                    )

        if amostras and incluir_meteorologia:
            for dia in datas:
                inicio = datetime.fromisoformat(f"{dia} 10:00:00")
                for indice in range(20):
                    instante = inicio + timedelta(minutes=15 * indice)
                    if sem_pareamento:
                        instante += timedelta(seconds=1)
                    timestamp = instante.strftime("%Y-%m-%d %H:%M:%S")
                    ghi_lppyra02 = 100.0 if indice < 12 else 30.0
                    ghi_lpnet14 = 200.0 if indice < 12 else 60.0
                    conn.execute(
                        """INSERT INTO meteorologia_15min
                           (timestamp_15min, ghi_lppyra02_w_m2,
                            flag_ghi_lppyra02_w_m2, ghi_lpnet14_w_m2,
                            flag_ghi_lpnet14_w_m2)
                           VALUES (?, ?, 0, ?, 0)""",
                        (timestamp, ghi_lppyra02, ghi_lpnet14),
                    )
        conn.commit()
        conn.close()

    def abrir_pagina(self):
        app = AppTest.from_file(
            os.path.join(PROJECT, "app", "dashboard.py"), default_timeout=60
        ).run()
        app.radio[0].set_value("PR Experimental").run()
        return app

    @staticmethod
    def elemento_com_rotulo(elementos, rotulo):
        return next(elemento for elemento in elementos if elemento.label == rotulo)

    def tabela_resultados(self, app):
        return next(
            item.value
            for item in app.dataframe
            if "PR experimental (%)" in item.value.columns
        )

    def test_resultado_exibe_aviso_cards_tabela_flags_e_csv(self):
        self.criar_banco_relatorios()
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertTrue(any("não em irradiância" in item.value for item in app.warning))
        metricas = {item.label: item.value for item in app.metric}
        self.assertIn("PR experimental", metricas)
        self.assertIn("Cobertura observada", metricas)
        tabela = self.tabela_resultados(app)
        self.assertTrue({
            "Método",
            "Sensor",
            "Corte (W/m²)",
            "Potência (kWp)",
            "Cobertura observada (%)",
            "Status",
            "Flags",
        }.issubset(tabela.columns))
        self.assertEqual(tabela.iloc[0]["Método"], "PR_GHI_experimental_v1")
        self.assertEqual(
            tabela.iloc[0]["Status da potência"],
            "hipotese_nao_confirmada",
        )
        self.assertIn("usa_ghi", tabela.iloc[0]["Flags"])
        self.assertIn("potencia_instalada_nao_confirmada", tabela.iloc[0]["Flags"])
        self.assertTrue(any(
            item.label == "Baixar resultados experimentais em CSV"
            for item in app.get("download_button")
        ))
        self.assertTrue(app.get("download_button")[0].proto.url.endswith(".csv"))
        self.assertTrue(any(
            item.label == "Limitações e flags do resultado" for item in app.expander
        ))

    def test_comparacao_calcula_quatro_cenarios_independentes(self):
        self.criar_banco_relatorios()
        app = self.abrir_pagina()
        self.elemento_com_rotulo(
            app.checkbox, "Comparar os dois sensores e os dois cortes"
        ).check().run()

        tabela = self.tabela_resultados(app)
        self.assertFalse(app.exception)
        self.assertEqual(len(tabela), 4)
        self.assertEqual(
            set(tabela["Sensor"]),
            {"LPPYRA02", "LPNET14"},
        )
        self.assertEqual(set(tabela["Corte (W/m²)"]), {20.0, 50.0})

    def test_controles_de_sensor_corte_potencia_e_escala(self):
        self.criar_banco_relatorios()
        app = self.abrir_pagina()
        tabela_inicial = self.tabela_resultados(app)
        pr_inicial = tabela_inicial.iloc[0]["PR experimental (%)"]
        energia_inicial = tabela_inicial.iloc[0]["Energia AC (kWh)"]
        ghi_inicial = tabela_inicial.iloc[0]["GHI (kWh/m²)"]

        self.elemento_com_rotulo(
            app.number_input, "Potência DC instalada utilizada no cálculo (kWp)"
        ).set_value(140.25).run()
        tabela_potencia = self.tabela_resultados(app)
        pr_potencia = tabela_potencia.iloc[0]["PR experimental (%)"]
        self.assertAlmostEqual(
            tabela_potencia.iloc[0]["Energia AC (kWh)"], energia_inicial
        )
        self.assertAlmostEqual(
            tabela_potencia.iloc[0]["GHI (kWh/m²)"], ghi_inicial
        )
        self.assertAlmostEqual(
            (pr_inicial - pr_potencia) / pr_inicial * 100,
            (140.25 - 140.0) / 140.25 * 100,
            places=5,
        )

        self.elemento_com_rotulo(app.selectbox, "Sensor de irradiância").select(
            "LPNET14"
        ).run()
        self.elemento_com_rotulo(app.radio, "Corte de irradiância").set_value(
            50.0
        ).run()
        self.elemento_com_rotulo(
            app.number_input, "Potência DC instalada utilizada no cálculo (kWp)"
        ).set_value(140.25).run()
        self.elemento_com_rotulo(app.radio, "Escala temporal").set_value(
            "Mensal"
        ).run()

        tabela = self.tabela_resultados(app)
        self.assertFalse(app.exception)
        self.assertEqual(tabela.iloc[0]["Sensor"], "LPNET14")
        self.assertEqual(tabela.iloc[0]["Corte (W/m²)"], 50.0)
        self.assertEqual(tabela.iloc[0]["Potência (kWp)"], 140.25)
        self.assertNotEqual(tabela.iloc[0]["PR experimental (%)"], pr_potencia)

        self.elemento_com_rotulo(app.radio, "Escala temporal").set_value(
            "Período completo"
        ).run()
        self.assertFalse(app.exception)

    def test_banco_sem_tabela_phb_mostra_mensagem_informativa(self):
        self.criar_banco_relatorios(
            incluir_phb=False, incluir_meteorologia=True, amostras=False
        )
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertTrue(any(
            "não possui a tabela phb_leitura" in item.value for item in app.info
        ))

    def test_banco_sem_tabela_meteorologia_mostra_mensagem_informativa(self):
        self.criar_banco_relatorios(
            incluir_phb=True, incluir_meteorologia=False, amostras=False
        )
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertTrue(any(
            "não possui a tabela meteorologia_15min" in item.value
            for item in app.info
        ))

    def test_banco_relatorios_ausente_mostra_mensagem_informativa(self):
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertTrue(any(
            "não foi possível abrir o banco selecionado" in item.value
            for item in app.info
        ))

    def test_tabela_phb_vazia_mostra_mensagem_informativa(self):
        self.criar_banco_relatorios(amostras=False)
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertTrue(any(
            "Não há energia PHB carregada" in item.value for item in app.info
        ))

    def test_periodo_sem_pareamento_exato_e_reportado(self):
        self.criar_banco_relatorios(sem_pareamento=True)
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertTrue(any(
            "Não há intervalos PHB e meteorológicos pareados" in item.value
            for item in app.info
        ))
        self.assertEqual(
            self.tabela_resultados(app).iloc[0]["Status"],
            "indisponivel",
        )

    def test_dia_sem_dados_dentro_do_periodo_disponivel_e_reportado(self):
        self.criar_banco_relatorios(datas=("2025-09-01", "2025-09-03"))
        app = self.abrir_pagina()
        app.date_input[0].set_value(date(2025, 9, 2))
        app.date_input[1].set_value(date(2025, 9, 2)).run()

        self.assertFalse(app.exception)
        self.assertTrue(any(
            "Não há intervalos PHB e meteorológicos pareados" in item.value
            for item in app.info
        ))
        self.assertEqual(
            self.tabela_resultados(app).iloc[0]["Status"],
            "indisponivel",
        )

    def test_periodo_com_cobertura_parcial_exibe_status(self):
        self.criar_banco_relatorios(intervalos_phb=17)
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertEqual(self.tabela_resultados(app).iloc[0]["Status"], "parcial")
        self.assertTrue(any("Parcial segundo critérios experimentais" in item.value
                            for item in app.warning))

    def test_cobertura_abaixo_de_80_exibe_indisponibilidade(self):
        self.criar_banco_relatorios(intervalos_phb=15)
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertEqual(
            self.tabela_resultados(app).iloc[0]["Status"],
            "indisponivel",
        )
        self.assertTrue(any(
            "Indisponível para o período" in item.value for item in app.info
        ))

    def test_data_inicial_nao_pode_preceder_20_de_maio_de_2025(self):
        self.criar_banco_relatorios(datas=("2025-05-20",))
        app = self.abrir_pagina()

        self.assertFalse(app.exception)
        self.assertTrue(any(
            "Dados comuns disponíveis: 20/05/2025" in item.value
            for item in app.caption
        ))

    def test_pr_legado_permanece_na_pagina_anterior(self):
        app = AppTest.from_file(
            os.path.join(PROJECT, "app", "dashboard.py"), default_timeout=60
        ).run()
        app.radio[0].set_value("Meteorologia × Geração").run()

        self.assertFalse(app.exception)
        self.assertTrue(any(
            item.value == "Performance Ratio (PR)" for item in app.subheader
        ))
        self.assertTrue(any(item.label == "PR do dia" for item in app.metric))


if __name__ == "__main__":
    unittest.main()
