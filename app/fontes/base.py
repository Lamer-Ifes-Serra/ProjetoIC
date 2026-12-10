from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, NoReturn

from .modelos import (
    RegistroNormalizado,
    _FONTES_SISTEMA_PERMITIDAS,
    _normalizar_metadados,
    _validar_timestamp_utc,
)


class ErroFonte(Exception):
    """Erro-base das fontes de aquisição."""


class FonteIndisponivel(ErroFonte):
    """A fonte física não está disponível."""


class ConfiguracaoFonteInvalida(ErroFonte):
    """A configuração necessária de uma fonte é inválida."""


class ProtocoloNaoImplementado(ErroFonte):
    """O protocolo de aquisição ainda não foi implementado."""


class RegistroInvalido(ErroFonte):
    """Um registro não atende ao contrato normalizado."""


class OperacaoEscritaProibida(ErroFonte):
    """Uma operação de escrita foi solicitada a uma fonte somente de leitura."""


@dataclass(frozen=True)
class ContextoLeitura:
    inicio_utc: datetime
    fim_utc: datetime
    limite: int | None = None

    def __post_init__(self) -> None:
        _validar_timestamp_utc("inicio_utc", self.inicio_utc)
        _validar_timestamp_utc("fim_utc", self.fim_utc)
        if self.inicio_utc > self.fim_utc:
            raise ValueError("inicio_utc deve ser anterior ou igual a fim_utc.")
        if self.limite is not None and (
            isinstance(self.limite, bool)
            or not isinstance(self.limite, int)
            or self.limite <= 0
        ):
            raise ValueError("limite deve ser inteiro positivo quando informado.")


@dataclass(frozen=True)
class ResultadoFonte:
    """Resultado com contagens mutuamente exclusivas por categoria."""

    fonte: str
    equipamento_id: str
    inicio_consulta_utc: datetime
    fim_consulta_utc: datetime
    registros: tuple[RegistroNormalizado, ...]
    registros_lidos: int
    registros_validos: int
    registros_invalidos: int
    registros_duplicados: int
    registros_conflitantes: int
    avisos: tuple[str, ...] = ()
    metadados: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _validar_timestamp_utc("inicio_consulta_utc", self.inicio_consulta_utc)
        _validar_timestamp_utc("fim_consulta_utc", self.fim_consulta_utc)
        if self.inicio_consulta_utc > self.fim_consulta_utc:
            raise ValueError("O período consultado está invertido.")
        if not isinstance(self.fonte, str) or self.fonte not in _FONTES_SISTEMA_PERMITIDAS:
            raise ValueError("fonte não permitida.")
        if not isinstance(self.equipamento_id, str) or not self.equipamento_id.strip():
            raise ValueError("equipamento_id não pode ser vazio.")

        registros = tuple(self.registros)
        if any(not isinstance(registro, RegistroNormalizado) for registro in registros):
            raise TypeError("registros deve conter RegistroNormalizado.")
        object.__setattr__(self, "registros", registros)

        avisos = tuple(self.avisos)
        if any(not isinstance(aviso, str) for aviso in avisos):
            raise TypeError("avisos deve conter somente textos.")
        object.__setattr__(self, "avisos", avisos)

        contagens = (
            self.registros_lidos,
            self.registros_validos,
            self.registros_invalidos,
            self.registros_duplicados,
            self.registros_conflitantes,
        )
        if any(
            isinstance(contagem, bool)
            or not isinstance(contagem, int)
            or contagem < 0
            for contagem in contagens
        ):
            raise ValueError("As contagens devem ser inteiros não negativos.")
        if self.registros_lidos != sum(contagens[1:]):
            raise ValueError(
                "Contagens devem ser exclusivas e somar registros_lidos."
            )
        if self.registros_validos != len(registros):
            raise ValueError("registros_validos deve corresponder a registros.")
        object.__setattr__(self, "metadados", _normalizar_metadados(self.metadados))


@dataclass(frozen=True)
class ResultadoDeduplicacao:
    unicos: tuple[RegistroNormalizado, ...]
    duplicados: tuple[RegistroNormalizado, ...]
    conflitos: tuple[tuple[RegistroNormalizado, RegistroNormalizado], ...]


def _chave_ordenacao(
    registro: RegistroNormalizado,
) -> tuple[datetime, str, str, str, bool, float, str, str, str]:
    valor_ordenavel = 0.0 if registro.valor is None else float(registro.valor)
    return (
        registro.timestamp_utc,
        registro.equipamento_id,
        registro.variavel,
        registro.canal or "",
        registro.valor is None,
        valor_ordenavel,
        registro.unidade or "",
        registro.qualidade.value,
        registro.origem_transacao,
    )


def _assinatura(registro: RegistroNormalizado) -> tuple[Any, str | None, str]:
    return registro.valor, registro.unidade, registro.qualidade.value


def separar_duplicatas(
    registros: Iterable[RegistroNormalizado],
) -> ResultadoDeduplicacao:
    """Separa registros sem escolher vencedores quando uma chave conflita.

    Divergências em valor, unidade ou qualidade são preservadas como conflito.
    """
    entrada = tuple(registros)
    if any(not isinstance(registro, RegistroNormalizado) for registro in entrada):
        raise TypeError("A entrada deve conter somente RegistroNormalizado.")

    grupos: dict[
        tuple[str, datetime, str, str], list[RegistroNormalizado]
    ] = {}
    for registro in sorted(entrada, key=_chave_ordenacao):
        grupos.setdefault(registro.chave_natural, []).append(registro)

    unicos: list[RegistroNormalizado] = []
    duplicados: list[RegistroNormalizado] = []
    conflitos: list[tuple[RegistroNormalizado, RegistroNormalizado]] = []

    for chave in sorted(grupos):
        representantes: list[RegistroNormalizado] = []
        for registro in grupos[chave]:
            assinatura = _assinatura(registro)
            correspondente = next(
                (
                    representante
                    for representante in representantes
                    if _assinatura(representante) == assinatura
                ),
                None,
            )
            if correspondente is not None:
                duplicados.append(registro)
                continue

            conflitos.extend((representante, registro) for representante in representantes)
            representantes.append(registro)

        if len(representantes) == 1:
            unicos.append(representantes[0])

    return ResultadoDeduplicacao(
        unicos=tuple(sorted(unicos, key=_chave_ordenacao)),
        duplicados=tuple(sorted(duplicados, key=_chave_ordenacao)),
        conflitos=tuple(
            sorted(
                conflitos,
                key=lambda par: (_chave_ordenacao(par[0]), _chave_ordenacao(par[1])),
            )
        ),
    )


class FonteDados(ABC):
    nome_fonte: str
    equipamento_id: str
    somente_leitura: bool = True

    @abstractmethod
    def verificar_disponibilidade(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def ler(self, contexto: ContextoLeitura) -> ResultadoFonte:
        raise NotImplementedError

    def escrever(self, *args: Any, **kwargs: Any) -> NoReturn:
        raise OperacaoEscritaProibida(
            "As fontes do ProjetoIC operam somente em modo de leitura."
        )
