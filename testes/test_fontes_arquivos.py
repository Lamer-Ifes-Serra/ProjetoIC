import csv
import hashlib
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.fontes import (
    ContextoLeitura,
    FonteArquivoKSTAR,
    FonteArquivoPHB,
    QualidadeRegistro,
    TipoRegistro,
)
from app.fontes.base import (
    ConfiguracaoFonteInvalida,
    FonteIndisponivel,
    RegistroInvalido,
)


UTC = timezone.utc
INICIO = datetime(2025, 9, 1, 3, 0, tzinfo=UTC)
FIM = INICIO + timedelta(hours=1)
TS_UTC = INICIO.strftime("%Y-%m-%d %H:%M:%S")
TS_LOCAL = "2025-09-01 00:00:00"
PHB_COLUNAS = (
    "ts_local",
    "ts_utc",
    "modo_texto",
    "inversores_ativos",
    "inversores_total",
    "i_ac_1_a",
    "i_ac_2_a",
    "i_ac_3_a",
    "potencia_w",
    "energia_intervalo_kwh",
    "temperatura_c",
    "qualidade",
    "arquivo",
)
KSTAR_COLUNAS = (
    "ts_local",
    "ts_utc",
    "modo",
    "modo_original",
    "modo_inferido",
    "pv1_v",
    "pv2_v",
    "pv3_v",
    "pv1_a",
    "pv2_a",
    "pv3_a",
    "pv1_w",
    "pv2_w",
    "pv3_w",
    "potencia_w",
    "energia_total_kwh",
    "energia_intervalo_kwh",
    "temp_radiador_c",
    "hora_corrigida",
    "qualidade",
    "arquivo",
)


def linha_phb(**alteracoes):
    linha = {
        "ts_local": TS_LOCAL,
        "ts_utc": TS_UTC,
        "modo_texto": "",
        "inversores_ativos": "2",
        "inversores_total": "4",
        "i_ac_1_a": "1.0",
        "i_ac_2_a": "2.0",
        "i_ac_3_a": "3.0",
        "potencia_w": "100.0",
        "energia_intervalo_kwh": "0.1",
        "temperatura_c": "20.0",
        "qualidade": "ok",
        "arquivo": "relatorio_phb.csv",
    }
    linha.update(alteracoes)
    return linha


def linha_kstar(**alteracoes):
    linha = {
        "ts_local": TS_LOCAL,
        "ts_utc": TS_UTC,
        "modo": "NORMAL",
        "modo_original": "Run",
        "modo_inferido": "True",
        "pv1_v": "400.0",
        "pv2_v": "401.0",
        "pv3_v": "402.0",
        "pv1_a": "1.0",
        "pv2_a": "2.0",
        "pv3_a": "3.0",
        "pv1_w": "400.0",
        "pv2_w": "802.0",
        "pv3_w": "1206.0",
        "potencia_w": "2408.0",
        "energia_total_kwh": "100.0",
        "energia_intervalo_kwh": "0.5",
        "temp_radiador_c": "35.0",
        "hora_corrigida": "False",
        "qualidade": "ok",
        "arquivo": "relatorio_kstar.csv",
    }
    linha.update(alteracoes)
    return linha


class TestFontesArquivo(unittest.TestCase):
    def setUp(self):
        self.diretorio = tempfile.TemporaryDirectory()
        self.addCleanup(self.diretorio.cleanup)
        self.raiz = Path(self.diretorio.name)
        self.contexto = ContextoLeitura(INICIO, FIM)

    def escrever_csv(self, nome, colunas, linhas):
        caminho = self.raiz / nome
        with caminho.open("w", encoding="utf-8-sig", newline="") as arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=colunas)
            escritor.writeheader()
            escritor.writerows(linhas)
        return caminho

    def test_phb_mapeia_dados_agregados_preserva_proveniencia_e_nao_altera_csv(self):
        caminho = self.escrever_csv(
            "phb.csv",
            PHB_COLUNAS,
            [linha_phb()],
        )
        bytes_originais = caminho.read_bytes()
        esperado_hash = hashlib.sha256(bytes_originais).hexdigest()

        fonte = FonteArquivoPHB(caminho, calcular_hash=True)
        resultado = fonte.ler(self.contexto)

        self.assertTrue(fonte.verificar_disponibilidade())
        self.assertTrue(fonte.somente_leitura)
        self.assertEqual(resultado.equipamento_id, "usina-phb")
        self.assertEqual(resultado.registros_lidos, 8)
        self.assertEqual(resultado.registros_validos, 8)
        self.assertEqual(resultado.registros_invalidos, 0)
        self.assertEqual(resultado.metadados["arquivo_sha256"], esperado_hash)
        self.assertEqual(caminho.read_bytes(), bytes_originais)

        potencia = next(
            registro
            for registro in resultado.registros
            if registro.variavel == "potencia_ativa"
        )
        self.assertEqual(potencia.valor, 100.0)
        self.assertEqual(potencia.unidade, "W")
        self.assertEqual(potencia.equipamento_id, "usina-phb")
        self.assertEqual(potencia.metadados["coluna_origem"], "potencia_w")
        self.assertEqual(potencia.linha_origem, 2)
        self.assertTrue(all(registro.protocolo == "CSV" for registro in resultado.registros))

    def test_phb_nao_associa_medidas_agregadas_a_inversores_individuais(self):
        caminho = self.escrever_csv("phb.csv", PHB_COLUNAS, [linha_phb()])

        resultado = FonteArquivoPHB(caminho).ler(self.contexto)

        self.assertEqual(
            {registro.equipamento_id for registro in resultado.registros},
            {"usina-phb"},
        )

    def test_phb_omite_zero_historico_sem_potencia_ou_energia(self):
        caminho = self.escrever_csv(
            "phb.csv",
            PHB_COLUNAS,
            [
                linha_phb(
                    ts_utc="2024-12-31 21:00:00",
                    ts_local="2024-12-31 18:00:00",
                    inversores_ativos="0",
                    potencia_w="",
                    energia_intervalo_kwh="",
                    i_ac_1_a="",
                    i_ac_2_a="",
                    i_ac_3_a="",
                    temperatura_c="",
                )
            ],
        )
        contexto = ContextoLeitura(
            datetime(2024, 12, 31, 21, 0, tzinfo=UTC),
            datetime(2024, 12, 31, 21, 0, tzinfo=UTC),
        )

        resultado = FonteArquivoPHB(caminho).ler(contexto)

        self.assertEqual(
            tuple(registro.variavel for registro in resultado.registros),
            ("inversores_total",),
        )
        self.assertEqual(resultado.registros_lidos, 1)

    def test_phb_conta_inversores_ativos_invalido_apenas_uma_vez(self):
        caminho = self.escrever_csv(
            "phb.csv",
            PHB_COLUNAS,
            [
                linha_phb(
                    inversores_ativos="desconhecido",
                    inversores_total="",
                    i_ac_1_a="",
                    i_ac_2_a="",
                    i_ac_3_a="",
                    potencia_w="",
                    energia_intervalo_kwh="",
                    temperatura_c="",
                )
            ],
        )

        resultado = FonteArquivoPHB(caminho).ler(self.contexto)

        self.assertEqual(resultado.registros_invalidos, 1)
        self.assertEqual(resultado.registros_lidos, 1)
        self.assertEqual(resultado.registros, ())

    def test_valores_numericos_nao_finitos_sao_invalidos(self):
        caminho = self.escrever_csv(
            "phb.csv",
            PHB_COLUNAS,
            [
                linha_phb(
                    potencia_w="NaN",
                    energia_intervalo_kwh="",
                    inversores_ativos="",
                    inversores_total="",
                    i_ac_1_a="",
                    i_ac_2_a="",
                    i_ac_3_a="",
                    temperatura_c="",
                )
            ],
        )

        resultado = FonteArquivoPHB(caminho).ler(self.contexto)

        self.assertEqual(resultado.registros_invalidos, 1)
        self.assertEqual(resultado.registros_lidos, 1)
        self.assertEqual(resultado.registros, ())

    def test_limite_de_registros_e_sinalizado_no_resultado(self):
        caminho = self.escrever_csv(
            "phb.csv",
            PHB_COLUNAS,
            [linha_phb(), linha_phb(ts_utc="2025-09-01 03:15:00")],
        )
        contexto = ContextoLeitura(INICIO, FIM, limite=1)

        resultado = FonteArquivoPHB(caminho).ler(contexto)

        self.assertEqual(len(resultado.registros), 1)
        self.assertIn("limite_atingido:1", resultado.avisos)

    def test_deduplicacao_preserva_contagens_de_conflitos(self):
        caminho = self.escrever_csv(
            "phb.csv",
            PHB_COLUNAS,
            [linha_phb(), linha_phb(potencia_w="101.0")],
        )

        resultado = FonteArquivoPHB(caminho).ler(self.contexto)

        self.assertEqual(resultado.registros_validos, 7)
        self.assertEqual(resultado.registros_duplicados, 7)
        self.assertEqual(resultado.registros_conflitantes, 2)
        self.assertEqual(resultado.registros_lidos, 16)
        self.assertFalse(any(registro.variavel == "potencia_ativa" for registro in resultado.registros))
        self.assertTrue(any(aviso.startswith("conflito:") for aviso in resultado.avisos))

    def test_kstar_converte_canais_e_estado_inferido(self):
        caminho = self.escrever_csv(
            "kstar.csv",
            KSTAR_COLUNAS,
            [linha_kstar()],
        )

        resultado = FonteArquivoKSTAR(caminho).ler(self.contexto)

        self.assertEqual(resultado.equipamento_id, "kstar-inv01")
        self.assertEqual(resultado.registros_lidos, 14)
        self.assertEqual(resultado.registros_validos, 14)
        medida_pv1 = next(
            registro
            for registro in resultado.registros
            if registro.variavel == "potencia_pv" and registro.canal == "pv1"
        )
        self.assertEqual(medida_pv1.valor, 400.0)
        estado = next(
            registro
            for registro in resultado.registros
            if registro.tipo_registro is TipoRegistro.ESTADO
        )
        self.assertIsNone(estado.valor)
        self.assertEqual(estado.qualidade, QualidadeRegistro.INFERIDO)
        self.assertEqual(estado.metadados["estado_normalizado"], "NORMAL")
        self.assertTrue(medida_pv1.metadados["fonte_csv_normalizado"])

    def test_periodo_inclusivo_filtra_fora_do_intervalo(self):
        caminho = self.escrever_csv(
            "phb.csv",
            PHB_COLUNAS,
            [
                linha_phb(ts_utc="2025-09-01 02:59:59"),
                linha_phb(ts_utc=TS_UTC),
                linha_phb(ts_utc="2025-09-01 04:00:01"),
            ],
        )

        resultado = FonteArquivoPHB(caminho).ler(self.contexto)

        self.assertTrue(resultado.registros)
        self.assertEqual({registro.timestamp_utc for registro in resultado.registros}, {INICIO})

    def test_cabecalho_incompleto_e_rejeitado(self):
        caminho = self.escrever_csv("phb.csv", ("ts_utc", "ts_local"), [])

        with self.assertRaises(ConfiguracaoFonteInvalida):
            FonteArquivoPHB(caminho).ler(self.contexto)

    def test_arquivo_indisponivel_e_reportado(self):
        caminho = self.raiz / "ausente.csv"
        fonte = FonteArquivoKSTAR(caminho)

        self.assertFalse(fonte.verificar_disponibilidade())
        with self.assertRaises(FonteIndisponivel):
            fonte.ler(self.contexto)

    def test_timestamp_invalido_e_reportado(self):
        caminho = self.escrever_csv(
            "phb.csv",
            PHB_COLUNAS,
            [linha_phb(ts_utc="data-invalida")],
        )

        with self.assertRaisesRegex(RegistroInvalido, "ts_utc"):
            FonteArquivoPHB(caminho).ler(self.contexto)


if __name__ == "__main__":
    unittest.main()
