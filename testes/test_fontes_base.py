import os
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

from app.fontes import (
    ContextoLeitura,
    FonteKSTAR,
    FonteMicrorrede,
    FontePHB,
    FonteSimulada,
    OperacaoEscritaProibida,
    ProtocoloNaoImplementado,
    QualidadeRegistro,
    RegistroNormalizado,
    TipoRegistro,
)
from app.fontes.base import (
    FonteIndisponivel,
    ResultadoFonte,
    separar_duplicatas,
)
from app.fontes.base import RegistroInvalido


UTC = timezone.utc
INICIO = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
INGESTAO = datetime(2026, 12, 10, 15, 5, tzinfo=UTC)


def criar_registro(**alteracoes):
    dados = {
        "equipamento_id": "fonte-simulada",
        "fonte_sistema": "infraestrutura",
        "tipo_registro": TipoRegistro.MEDICAO,
        "timestamp_utc": INICIO,
        "variavel": "potencia_ativa",
        "valor": 10.0,
        "unidade": "W",
        "qualidade": QualidadeRegistro.VALIDO,
        "origem_transacao": "fixture-a",
        "ingerido_em_utc": INGESTAO,
    }
    dados.update(alteracoes)
    return RegistroNormalizado(**dados)


def criar_contexto(**alteracoes):
    dados = {"inicio_utc": INICIO, "fim_utc": INICIO + timedelta(hours=1)}
    dados.update(alteracoes)
    return ContextoLeitura(**dados)


def criar_resultado(**alteracoes):
    dados = {
        "fonte": "infraestrutura",
        "equipamento_id": "fonte-simulada",
        "inicio_consulta_utc": INICIO,
        "fim_consulta_utc": INICIO + timedelta(hours=1),
        "registros": (),
        "registros_lidos": 0,
        "registros_validos": 0,
        "registros_invalidos": 0,
        "registros_duplicados": 0,
        "registros_conflitantes": 0,
    }
    dados.update(alteracoes)
    return ResultadoFonte(**dados)


class TestRegistroNormalizado(unittest.TestCase):
    def test_registro_valido(self):
        registro = criar_registro()
        self.assertEqual(registro.equipamento_id, "fonte-simulada")
        self.assertEqual(registro.valor, 10.0)

    def test_equipamento_id_invalido(self):
        for equipamento_id in ("PHB-INV01", "phb inv01", "-phb", "phb-"):
            with self.subTest(equipamento_id=equipamento_id):
                with self.assertRaises(ValueError):
                    criar_registro(equipamento_id=equipamento_id)

    def test_variavel_invalida(self):
        for variavel in ("Potencia", "potencia-w", "1energia", "energia_"):
            with self.subTest(variavel=variavel):
                with self.assertRaises(ValueError):
                    criar_registro(variavel=variavel)

    def test_fonte_invalida(self):
        with self.assertRaises(ValueError):
            criar_registro(fonte_sistema="fonte-desconhecida")

    def test_timestamp_sem_timezone(self):
        with self.assertRaises(ValueError):
            criar_registro(timestamp_utc=datetime(2026, 12, 10, 15, 0))

    def test_timestamp_com_offset_nao_utc(self):
        local = datetime(2026, 12, 10, 12, 0, tzinfo=timezone(timedelta(hours=-3)))
        with self.assertRaises(ValueError):
            criar_registro(timestamp_utc=local)

    def test_timestamp_de_ingestao_sem_timezone(self):
        with self.assertRaises(ValueError):
            criar_registro(ingerido_em_utc=datetime(2026, 12, 10, 15, 5))

    def test_timestamp_local_pode_ter_offset_local(self):
        local = datetime(2026, 12, 10, 12, 0, tzinfo=timezone(timedelta(hours=-3)))
        self.assertEqual(criar_registro(timestamp_local=local).timestamp_local, local)

    def test_medicao_numerica_exige_unidade(self):
        with self.assertRaises(ValueError):
            criar_registro(unidade=None)

    def test_valor_nao_numerico_e_rejeitado(self):
        with self.assertRaises(TypeError):
            criar_registro(valor="10")

    def test_granularidade_zero(self):
        with self.assertRaises(ValueError):
            criar_registro(granularidade_segundos=0)

    def test_linha_origem_zero(self):
        with self.assertRaises(ValueError):
            criar_registro(linha_origem=0)

    def test_schema_versao_zero(self):
        with self.assertRaises(ValueError):
            criar_registro(schema_versao=0)

    def test_escala_zero(self):
        with self.assertRaises(ValueError):
            criar_registro(escala_aplicada=0)

    def test_chave_natural_com_canal(self):
        registro = criar_registro(canal="pv1")
        self.assertEqual(
            registro.chave_natural,
            ("fonte-simulada", INICIO, "potencia_ativa", "pv1"),
        )

    def test_chave_natural_sem_canal(self):
        registro = criar_registro(canal=None)
        self.assertEqual(
            registro.chave_natural,
            ("fonte-simulada", INICIO, "potencia_ativa", ""),
        )

    def test_qualidade_detalhe_e_metadados_sao_imutaveis(self):
        registro = criar_registro(
            qualidade_detalhe=["dados_sinteticos"],
            metadados={"sintetico": True},
        )
        self.assertEqual(registro.qualidade_detalhe, ("dados_sinteticos",))
        with self.assertRaises(FrozenInstanceError):
            registro.qualidade_detalhe = ()
        with self.assertRaises(TypeError):
            registro.metadados["sintetico"] = False

    def test_metadados_rejeitam_chaves_nao_controladas(self):
        with self.assertRaises(ValueError):
            criar_registro(metadados={"campo_extra": "conteudo"})

    def test_metadados_csv_controlados_sao_aceitos(self):
        metadados = {
            "coluna_origem": "pv1_w",
            "fonte_csv_normalizado": True,
            "estado_normalizado": "NORMAL",
            "arquivo_nome": "normalizado.csv",
            "arquivo_tamanho_bytes": 100,
            "arquivo_sha256": "abc123",
        }
        registro = criar_registro(metadados=metadados)
        self.assertEqual(registro.metadados["coluna_origem"], "pv1_w")
        self.assertEqual(registro.metadados["estado_normalizado"], "NORMAL")

    def test_metadados_exigem_mapeamento(self):
        with self.assertRaises(TypeError):
            criar_registro(metadados=[("sintetico", True)])


class TestContextoLeitura(unittest.TestCase):
    def test_contexto_valido(self):
        contexto = criar_contexto(limite=10)
        self.assertEqual(contexto.limite, 10)

    def test_inicio_apos_fim(self):
        with self.assertRaises(ValueError):
            criar_contexto(fim_utc=INICIO - timedelta(seconds=1))

    def test_limite_zero(self):
        with self.assertRaises(ValueError):
            criar_contexto(limite=0)

    def test_contexto_exige_utc(self):
        local = datetime(2026, 12, 10, 12, 0, tzinfo=timezone(timedelta(hours=-3)))
        with self.assertRaises(ValueError):
            criar_contexto(inicio_utc=local)


class TestResultadoFonte(unittest.TestCase):
    def test_contagens_consistentes(self):
        registro = criar_registro()
        resultado = criar_resultado(
            registros=(registro,),
            registros_lidos=1,
            registros_validos=1,
        )
        self.assertEqual(resultado.registros, (registro,))

    def test_contagens_usa_categorias_exclusivas(self):
        registro = criar_registro()
        resultado = criar_resultado(
            registros=(registro,),
            registros_lidos=4,
            registros_validos=1,
            registros_invalidos=1,
            registros_duplicados=1,
            registros_conflitantes=1,
        )
        self.assertEqual(resultado.registros_lidos, 4)

    def test_contagens_inconsistentes(self):
        with self.assertRaises(ValueError):
            criar_resultado(registros_lidos=1, registros_invalidos=1, registros_validos=1)

    def test_quantidade_de_registros_deve_corresponder_a_validos(self):
        with self.assertRaises(ValueError):
            criar_resultado(registros_lidos=1, registros_validos=1)

    def test_periodo_consultado_exige_utc_e_ordem_valida(self):
        with self.assertRaises(ValueError):
            criar_resultado(fim_consulta_utc=INICIO - timedelta(seconds=1))


class TestFontesIndisponiveis(unittest.TestCase):
    def setUp(self):
        self.contexto = criar_contexto()

    def test_phb_indisponivel_e_somente_leitura(self):
        fonte = FontePHB()
        self.assertFalse(fonte.verificar_disponibilidade())
        self.assertTrue(fonte.somente_leitura)
        with self.assertRaisesRegex(ProtocoloNaoImplementado, "PHB"):
            fonte.ler(self.contexto)
        with self.assertRaises(OperacaoEscritaProibida):
            fonte.escrever()

    def test_kstar_indisponivel_sem_reutilizar_fonte_phb(self):
        fonte = FonteKSTAR()
        self.assertFalse(fonte.verificar_disponibilidade())
        self.assertTrue(fonte.somente_leitura)
        self.assertNotIsInstance(fonte, FontePHB)
        with self.assertRaisesRegex(ProtocoloNaoImplementado, "KSTAR"):
            fonte.ler(self.contexto)
        with self.assertRaises(OperacaoEscritaProibida):
            fonte.escrever()

    def test_microrrede_nao_construida(self):
        fonte = FonteMicrorrede()
        self.assertFalse(fonte.verificar_disponibilidade())
        with self.assertRaisesRegex(FonteIndisponivel, "não foi construída"):
            fonte.ler(self.contexto)

    def test_fonte_simulada_tambem_bloqueia_escrita(self):
        fonte = FonteSimulada(())
        with self.assertRaises(OperacaoEscritaProibida):
            fonte.escrever()


class TestSepararDuplicatas(unittest.TestCase):
    def test_registros_diferentes_sao_ordenados(self):
        mais_recente = criar_registro(timestamp_utc=INICIO + timedelta(minutes=5))
        mais_antigo = criar_registro(timestamp_utc=INICIO)
        resultado = separar_duplicatas((mais_recente, mais_antigo))
        self.assertEqual(resultado.unicos, (mais_antigo, mais_recente))
        self.assertEqual(resultado.duplicados, ())
        self.assertEqual(resultado.conflitos, ())

    def test_ordena_por_canal_apos_timestamp_e_identidade(self):
        pv2 = criar_registro(canal="pv2")
        pv1 = criar_registro(canal="pv1")
        resultado = separar_duplicatas((pv2, pv1))
        self.assertEqual(
            tuple(registro.canal for registro in resultado.unicos),
            ("pv1", "pv2"),
        )

    def test_duplicata_identica_ignora_origem_diferente(self):
        primeira = criar_registro(origem_transacao="arquivo-a")
        segunda = criar_registro(origem_transacao="arquivo-b")
        resultado = separar_duplicatas((segunda, primeira))
        self.assertEqual(len(resultado.unicos), 1)
        self.assertEqual(len(resultado.duplicados), 1)
        self.assertEqual(resultado.conflitos, ())

    def test_valores_diferentes_sao_conflito_sem_vencedor(self):
        primeiro = criar_registro(valor=10.0)
        segundo = criar_registro(valor=11.0)
        resultado = separar_duplicatas((primeiro, segundo))
        self.assertEqual(resultado.unicos, ())
        self.assertEqual(resultado.duplicados, ())
        self.assertEqual(resultado.conflitos, ((primeiro, segundo),))

    def test_unidades_diferentes_sao_conflito(self):
        primeiro = criar_registro(unidade="W")
        segundo = criar_registro(unidade="kW")
        resultado = separar_duplicatas((primeiro, segundo))
        self.assertEqual(len(resultado.conflitos), 1)
        self.assertEqual(resultado.unicos, ())

    def test_qualidades_diferentes_sao_preservadas_como_conflito(self):
        primeiro = criar_registro(qualidade=QualidadeRegistro.VALIDO)
        segundo = criar_registro(qualidade=QualidadeRegistro.CORRIGIDO)
        resultado = separar_duplicatas((primeiro, segundo))
        self.assertEqual(len(resultado.conflitos), 1)

    def test_canais_diferentes_sao_registros_distintos(self):
        pv1 = criar_registro(canal="pv1")
        pv2 = criar_registro(canal="pv2")
        resultado = separar_duplicatas((pv2, pv1))
        self.assertEqual(resultado.unicos, (pv1, pv2))
        self.assertEqual(resultado.conflitos, ())

    def test_conflito_nao_depende_da_ordem_de_entrada(self):
        primeiro = criar_registro(valor=10.0, origem_transacao="a")
        segundo = criar_registro(valor=11.0, origem_transacao="b")
        esperado = separar_duplicatas((primeiro, segundo))
        invertido = separar_duplicatas((segundo, primeiro))
        self.assertEqual(esperado, invertido)

    def test_entrada_vazia(self):
        self.assertEqual(separar_duplicatas(()).unicos, ())
        self.assertEqual(separar_duplicatas(()).duplicados, ())
        self.assertEqual(separar_duplicatas(()).conflitos, ())

    def test_entrada_de_tipo_invalido(self):
        with self.assertRaises(TypeError):
            separar_duplicatas((object(),))


class TestImportacaoSemBanco(unittest.TestCase):
    def test_importar_app_fontes_nao_abre_sqlite(self):
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        codigo = (
            "import sqlite3\n"
            "def bloquear_conexao(*args, **kwargs):\n"
            "    raise AssertionError('conexao SQLite inesperada')\n"
            "sqlite3.connect = bloquear_conexao\n"
            "from datetime import datetime, timezone\n"
            "from app.fontes import ContextoLeitura, FonteSimulada, "
            "QualidadeRegistro, RegistroNormalizado, TipoRegistro\n"
            "instante = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)\n"
            "registro = RegistroNormalizado(\n"
            "    equipamento_id='fonte-simulada', fonte_sistema='infraestrutura',\n"
            "    tipo_registro=TipoRegistro.MEDICAO, timestamp_utc=instante,\n"
            "    variavel='potencia_ativa', valor=1.0, unidade='W',\n"
            "    qualidade=QualidadeRegistro.VALIDO, origem_transacao='teste',\n"
            "    ingerido_em_utc=instante,\n"
            ")\n"
            "fonte = FonteSimulada((registro,))\n"
            "resultado = fonte.ler(ContextoLeitura(instante, instante))\n"
            "assert len(resultado.registros) == 1\n"
        )
        subprocess.run(
            [sys.executable, "-c", codigo],
            cwd=raiz,
            check=True,
            capture_output=True,
            text=True,
        )


if __name__ == "__main__":
    unittest.main()
