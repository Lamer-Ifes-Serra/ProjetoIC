from dataclasses import replace
from typing import Iterable

from .base import (
    ContextoLeitura,
    FonteDados,
    RegistroInvalido,
    ResultadoFonte,
)
from .modelos import RegistroNormalizado


class FonteSimulada(FonteDados):
    nome_fonte = "infraestrutura"
    equipamento_id = "fonte-simulada"
    somente_leitura = True

    def __init__(self, registros: Iterable[RegistroNormalizado]) -> None:
        registros_validados = tuple(registros)
        if any(not isinstance(registro, RegistroNormalizado) for registro in registros_validados):
            raise TypeError("registros deve conter somente RegistroNormalizado.")
        for registro in registros_validados:
            if (
                registro.equipamento_id != self.equipamento_id
                or registro.fonte_sistema != self.nome_fonte
            ):
                raise RegistroInvalido(
                    "A fonte simulada aceita somente registros de infraestrutura "
                    "com equipamento_id fonte-simulada."
                )
            if registro.metadados.get("sintetico") is False:
                raise RegistroInvalido("Um registro simulado não pode ser marcado como real.")
        self._registros = tuple(
            replace(
                registro,
                metadados={**registro.metadados, "sintetico": True},
            )
            for registro in registros_validados
        )

    def verificar_disponibilidade(self) -> bool:
        return True

    def ler(self, contexto: ContextoLeitura) -> ResultadoFonte:
        selecionados = sorted(
            (
                registro
                for registro in self._registros
                if contexto.inicio_utc
                <= registro.timestamp_utc
                <= contexto.fim_utc
            ),
            key=lambda registro: (
                registro.timestamp_utc,
                registro.equipamento_id,
                registro.variavel,
                registro.canal or "",
            ),
        )
        if contexto.limite is not None:
            selecionados = selecionados[: contexto.limite]

        quantidade = len(selecionados)
        return ResultadoFonte(
            fonte=self.nome_fonte,
            equipamento_id=self.equipamento_id,
            inicio_consulta_utc=contexto.inicio_utc,
            fim_consulta_utc=contexto.fim_utc,
            registros=tuple(selecionados),
            registros_lidos=quantidade,
            registros_validos=quantidade,
            registros_invalidos=0,
            registros_duplicados=0,
            registros_conflitantes=0,
            avisos=("dados_sinteticos",),
            metadados={"sintetico": True},
        )
