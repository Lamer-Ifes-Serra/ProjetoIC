from .base import ContextoLeitura, FonteDados, ProtocoloNaoImplementado, ResultadoFonte


class FonteKSTAR(FonteDados):
    nome_fonte = "kstar"
    equipamento_id = "kstar-inv01"
    somente_leitura = True

    def verificar_disponibilidade(self) -> bool:
        return False

    def ler(self, contexto: ContextoLeitura) -> ResultadoFonte:
        raise ProtocoloNaoImplementado(
            "A aquisição automática KSTAR ainda depende de protocolo "
            "oficial, interface física e autorização."
        )
