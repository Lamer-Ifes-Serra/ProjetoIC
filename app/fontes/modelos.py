import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from types import MappingProxyType
from typing import Any


_FONTES_SISTEMA_PERMITIDAS = frozenset(
    {"maws55", "phb", "kstar", "microrrede", "infraestrutura"}
)
_PADRAO_EQUIPAMENTO_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_PADRAO_VARIAVEL = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_TIPOS_METADADOS_CONTROLADOS = {
    "sintetico": bool,
    "coluna_origem": str,
    "fonte_csv_normalizado": bool,
    "estado_normalizado": str,
    "arquivo_sha256": str,
    "arquivo_nome": str,
    "arquivo_tamanho_bytes": int,
}


class TipoRegistro(str, Enum):
    MEDICAO = "medicao"
    ESTADO = "estado"
    EVENTO = "evento"
    ALARME = "alarme"


class QualidadeRegistro(str, Enum):
    VALIDO = "valido"
    CORRIGIDO = "corrigido"
    INFERIDO = "inferido"
    PARCIAL = "parcial"
    DUPLICADO = "duplicado"
    CONFLITANTE = "conflitante"
    INVALIDO = "invalido"
    AUSENTE = "ausente"
    NAO_CONFIRMADO = "nao_confirmado"


def _validar_timestamp_utc(nome: str, valor: datetime) -> None:
    if not isinstance(valor, datetime):
        raise TypeError(f"{nome} deve ser datetime.")
    if valor.tzinfo is None or valor.utcoffset() is None:
        raise ValueError(f"{nome} deve incluir timezone UTC.")
    if valor.utcoffset() != timedelta(0):
        raise ValueError(f"{nome} deve ter offset UTC.")


def _normalizar_metadados(metadados: Mapping[str, Any]) -> Mapping[str, Any]:
    if not isinstance(metadados, Mapping):
        raise TypeError("metadados deve ser um mapeamento.")

    copia = dict(metadados)
    chaves_invalidas = set(copia) - _TIPOS_METADADOS_CONTROLADOS.keys()
    if chaves_invalidas:
        raise ValueError("metadados contém chaves não controladas.")
    for chave, valor in copia.items():
        tipo_esperado = _TIPOS_METADADOS_CONTROLADOS[chave]
        if not isinstance(valor, tipo_esperado) or (
            tipo_esperado is int and isinstance(valor, bool)
        ):
            raise TypeError(f"metadados.{chave} tem tipo inválido.")
        if tipo_esperado is str and not valor.strip():
            raise ValueError(f"metadados.{chave} não pode ser vazio.")
        if chave == "arquivo_tamanho_bytes" and valor < 0:
            raise ValueError("metadados.arquivo_tamanho_bytes não pode ser negativo.")

    return MappingProxyType(copia)


@dataclass(frozen=True)
class RegistroNormalizado:
    equipamento_id: str
    fonte_sistema: str
    tipo_registro: TipoRegistro
    timestamp_utc: datetime
    variavel: str
    valor: float | None
    unidade: str | None
    qualidade: QualidadeRegistro
    origem_transacao: str
    ingerido_em_utc: datetime
    canal: str | None = None
    timestamp_local: datetime | None = None
    granularidade_segundos: int | None = None
    valor_original: str | None = None
    unidade_original: str | None = None
    escala_aplicada: float | None = None
    deslocamento_aplicado: float | None = None
    qualidade_detalhe: tuple[str, ...] = ()
    arquivo_origem: str | None = None
    linha_origem: int | None = None
    protocolo: str | None = None
    endereco_origem: str | None = None
    sequencia_origem: str | None = None
    adaptador_versao: str = "1"
    schema_versao: int = 1
    metadados: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.equipamento_id, str) or not _PADRAO_EQUIPAMENTO_ID.fullmatch(
            self.equipamento_id
        ):
            raise ValueError("equipamento_id deve ser um slug ASCII minúsculo válido.")
        if (
            not isinstance(self.fonte_sistema, str)
            or self.fonte_sistema not in _FONTES_SISTEMA_PERMITIDAS
        ):
            raise ValueError("fonte_sistema não permitida.")
        if not isinstance(self.tipo_registro, TipoRegistro):
            raise TypeError("tipo_registro deve ser TipoRegistro.")
        _validar_timestamp_utc("timestamp_utc", self.timestamp_utc)
        if not isinstance(self.variavel, str) or not _PADRAO_VARIAVEL.fullmatch(self.variavel):
            raise ValueError("variavel deve usar ASCII minúsculo e sublinhados.")
        if not isinstance(self.qualidade, QualidadeRegistro):
            raise TypeError("qualidade deve ser QualidadeRegistro.")
        if not isinstance(self.origem_transacao, str) or not self.origem_transacao.strip():
            raise ValueError("origem_transacao não pode ser vazia.")
        _validar_timestamp_utc("ingerido_em_utc", self.ingerido_em_utc)
        if self.canal is not None and not isinstance(self.canal, str):
            raise TypeError("canal deve ser texto ou nulo.")

        if self.valor is not None and (
            isinstance(self.valor, bool) or not isinstance(self.valor, (int, float))
        ):
            raise TypeError("valor deve ser numérico ou nulo.")
        if (
            self.tipo_registro is TipoRegistro.MEDICAO
            and self.valor is not None
            and (not isinstance(self.unidade, str) or not self.unidade.strip())
        ):
            raise ValueError("medição numérica exige unidade.")
        if self.unidade is not None and (
            not isinstance(self.unidade, str) or not self.unidade.strip()
        ):
            raise ValueError("unidade deve ser texto não vazio ou nula.")

        if self.timestamp_local is not None:
            if (
                not isinstance(self.timestamp_local, datetime)
                or self.timestamp_local.tzinfo is None
                or self.timestamp_local.utcoffset() is None
            ):
                raise ValueError("timestamp_local deve incluir timezone.")
        if self.granularidade_segundos is not None and (
            isinstance(self.granularidade_segundos, bool)
            or not isinstance(self.granularidade_segundos, int)
            or self.granularidade_segundos <= 0
        ):
            raise ValueError("granularidade_segundos deve ser inteiro positivo.")
        if self.linha_origem is not None and (
            isinstance(self.linha_origem, bool)
            or not isinstance(self.linha_origem, int)
            or self.linha_origem <= 0
        ):
            raise ValueError("linha_origem deve ser inteiro positivo.")
        if (
            isinstance(self.schema_versao, bool)
            or not isinstance(self.schema_versao, int)
            or self.schema_versao <= 0
        ):
            raise ValueError("schema_versao deve ser positivo.")
        if self.escala_aplicada is not None and (
            isinstance(self.escala_aplicada, bool)
            or not isinstance(self.escala_aplicada, (int, float))
            or self.escala_aplicada == 0
        ):
            raise ValueError("escala_aplicada deve ser numérica e diferente de zero.")
        if self.deslocamento_aplicado is not None and (
            isinstance(self.deslocamento_aplicado, bool)
            or not isinstance(self.deslocamento_aplicado, (int, float))
        ):
            raise TypeError("deslocamento_aplicado deve ser numérico ou nulo.")

        if isinstance(self.qualidade_detalhe, str):
            raise TypeError("qualidade_detalhe deve ser uma sequência de textos.")
        try:
            detalhes = tuple(self.qualidade_detalhe)
        except TypeError as erro:
            raise TypeError("qualidade_detalhe deve ser uma sequência de textos.") from erro
        if any(not isinstance(detalhe, str) for detalhe in detalhes):
            raise TypeError("qualidade_detalhe deve conter somente textos.")
        object.__setattr__(self, "qualidade_detalhe", detalhes)
        object.__setattr__(self, "metadados", _normalizar_metadados(self.metadados))

    @property
    def chave_natural(self) -> tuple[str, datetime, str, str]:
        return (
            self.equipamento_id,
            self.timestamp_utc,
            self.variavel,
            self.canal or "",
        )
