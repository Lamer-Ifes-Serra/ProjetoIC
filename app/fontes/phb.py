from .base import ContextoLeitura, FonteDados, ProtocoloNaoImplementado, ResultadoFonte


class FontePHB(FonteDados):
    nome_fonte = "phb"
    equipamento_id = "usina-phb"
    somente_leitura = True

    def verificar_disponibilidade(self) -> bool:
        return False

    def ler(self, contexto: ContextoLeitura) -> ResultadoFonte:
        raise ProtocoloNaoImplementado(
            "A aquisição automática PHB ainda depende de mapa oficial, "
            "topologia RS-485, conversor e autorização de leitura."
        )
