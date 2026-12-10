from .base import ContextoLeitura, FonteDados, FonteIndisponivel, ResultadoFonte


class FonteMicrorrede(FonteDados):
    nome_fonte = "microrrede"
    equipamento_id = "microrrede"
    somente_leitura = True

    def verificar_disponibilidade(self) -> bool:
        return False

    def ler(self, contexto: ContextoLeitura) -> ResultadoFonte:
        raise FonteIndisponivel("A microrrede ainda não foi construída.")
