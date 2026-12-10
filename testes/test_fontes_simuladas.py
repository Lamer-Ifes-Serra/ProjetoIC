import unittest
from datetime import datetime, timedelta, timezone

from app.fontes import (
    ContextoLeitura,
    FonteSimulada,
    QualidadeRegistro,
    RegistroNormalizado,
    TipoRegistro,
)
from app.fontes.base import RegistroInvalido


UTC = timezone.utc
INICIO = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
INGESTAO = datetime(2026, 12, 10, 15, 5, tzinfo=UTC)


def criar_registro(timestamp_utc, **alteracoes):
    dados = {
        "equipamento_id": "fonte-simulada",
        "fonte_sistema": "infraestrutura",
        "tipo_registro": TipoRegistro.MEDICAO,
        "timestamp_utc": timestamp_utc,
        "variavel": "potencia_ativa",
        "valor": 10.0,
        "unidade": "W",
        "qualidade": QualidadeRegistro.VALIDO,
        "origem_transacao": "fixture",
        "ingerido_em_utc": INGESTAO,
    }
    dados.update(alteracoes)
    return RegistroNormalizado(**dados)


def contexto(inicio=INICIO, fim=INICIO + timedelta(hours=1), limite=None):
    return ContextoLeitura(inicio_utc=inicio, fim_utc=fim, limite=limite)


class TestFonteSimulada(unittest.TestCase):
    def test_disponivel_com_identidade_sintetica(self):
        fonte = FonteSimulada(())
        self.assertTrue(fonte.verificar_disponibilidade())
        self.assertTrue(fonte.somente_leitura)
        self.assertEqual(fonte.nome_fonte, "infraestrutura")
        self.assertEqual(fonte.equipamento_id, "fonte-simulada")
        self.assertNotIn(fonte.equipamento_id, {"usina-phb", "kstar-inv01", "maws55"})

    def test_filtra_periodo_com_limites_inclusivos(self):
        antes = criar_registro(INICIO - timedelta(seconds=1))
        no_inicio = criar_registro(INICIO, valor=1.0)
        no_fim = criar_registro(INICIO + timedelta(hours=1), valor=2.0)
        depois = criar_registro(INICIO + timedelta(hours=1, seconds=1))
        resultado = FonteSimulada((depois, no_fim, antes, no_inicio)).ler(contexto())
        self.assertEqual(
            tuple(registro.timestamp_utc for registro in resultado.registros),
            (INICIO, INICIO + timedelta(hours=1)),
        )
        self.assertEqual(resultado.registros_lidos, 2)

    def test_aplica_limite_depois_de_ordenar(self):
        segundo = criar_registro(INICIO + timedelta(minutes=2), valor=2.0)
        primeiro = criar_registro(INICIO + timedelta(minutes=1), valor=1.0)
        terceiro = criar_registro(INICIO + timedelta(minutes=3), valor=3.0)
        resultado = FonteSimulada((terceiro, segundo, primeiro)).ler(
            contexto(fim=INICIO + timedelta(minutes=3), limite=2)
        )
        self.assertEqual(
            tuple(registro.valor for registro in resultado.registros),
            (1.0, 2.0),
        )
        self.assertEqual(resultado.registros_validos, 2)

    def test_resultado_e_registros_marcados_como_sinteticos(self):
        registro = criar_registro(INICIO)
        resultado = FonteSimulada((registro,)).ler(contexto())
        self.assertEqual(resultado.avisos, ("dados_sinteticos",))
        self.assertIs(resultado.metadados["sintetico"], True)
        self.assertIs(resultado.registros[0].metadados["sintetico"], True)

    def test_rejeita_id_ou_origem_de_equipamento_real(self):
        registro_real = criar_registro(
            INICIO,
            equipamento_id="kstar-inv01",
            fonte_sistema="kstar",
        )
        with self.assertRaises(RegistroInvalido):
            FonteSimulada((registro_real,))

    def test_rejeita_registro_marcado_como_real(self):
        registro_real = criar_registro(INICIO, metadados={"sintetico": False})
        with self.assertRaises(RegistroInvalido):
            FonteSimulada((registro_real,))

    def test_periodo_sem_dados_retorna_resultado_vazio(self):
        fonte = FonteSimulada((criar_registro(INICIO),))
        resultado = fonte.ler(
            contexto(
                inicio=INICIO + timedelta(days=1),
                fim=INICIO + timedelta(days=2),
            )
        )
        self.assertEqual(resultado.registros, ())
        self.assertEqual(resultado.registros_lidos, 0)
        self.assertEqual(resultado.registros_validos, 0)

    def test_bordas_do_periodo_sao_incluidas(self):
        inicio = criar_registro(INICIO, valor=1.0)
        fim = criar_registro(INICIO + timedelta(hours=1), valor=2.0)
        resultado = FonteSimulada((fim, inicio)).ler(contexto())
        self.assertEqual(len(resultado.registros), 2)
        self.assertEqual(resultado.registros[0].timestamp_utc, INICIO)

    def test_registros_retornados_tem_ordem_deterministica(self):
        mais_recente = criar_registro(
            INICIO + timedelta(minutes=2),
            variavel="tensao_rede",
        )
        mais_antigo = criar_registro(INICIO + timedelta(minutes=1))
        resultado = FonteSimulada((mais_recente, mais_antigo)).ler(contexto())
        self.assertEqual(
            tuple(
                (registro.timestamp_utc, registro.variavel)
                for registro in resultado.registros
            ),
            (
                (mais_antigo.timestamp_utc, mais_antigo.variavel),
                (mais_recente.timestamp_utc, mais_recente.variavel),
            ),
        )


if __name__ == "__main__":
    unittest.main()
