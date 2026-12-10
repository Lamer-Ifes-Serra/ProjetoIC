import json
import re
import sqlite3
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .base import ContextoLeitura
from .modelos import QualidadeRegistro, RegistroNormalizado, TipoRegistro


_FONTES_PERMITIDAS = frozenset(
    {"maws55", "phb", "kstar", "microrrede", "infraestrutura"}
)
_PADRAO_EQUIPAMENTO_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_STATUS_CONFLITO = frozenset({"pendente", "revisado", "descartado", "resolvido"})
_COLUNAS_REGISTRO = (
    "id",
    "equipamento_id",
    "fonte_sistema",
    "tipo_registro",
    "timestamp_utc",
    "timestamp_local",
    "variavel",
    "canal",
    "valor",
    "unidade",
    "qualidade",
    "qualidade_detalhe",
    "granularidade_segundos",
    "valor_original",
    "unidade_original",
    "escala_aplicada",
    "deslocamento_aplicado",
    "origem_transacao",
    "arquivo_origem",
    "linha_origem",
    "protocolo",
    "endereco_origem",
    "sequencia_origem",
    "adaptador_versao",
    "schema_versao",
    "metadados_json",
    "ingerido_em_utc",
    "criado_em_utc",
)
_SQL_CRIAR_REGISTROS = """
CREATE TABLE IF NOT EXISTS registros_normalizados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipamento_id TEXT NOT NULL,
    fonte_sistema TEXT NOT NULL,
    tipo_registro TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    timestamp_local TEXT,
    variavel TEXT NOT NULL,
    canal TEXT NOT NULL DEFAULT '',
    valor REAL,
    unidade TEXT,
    qualidade TEXT NOT NULL,
    qualidade_detalhe TEXT NOT NULL,
    granularidade_segundos INTEGER,
    valor_original TEXT,
    unidade_original TEXT,
    escala_aplicada REAL,
    deslocamento_aplicado REAL,
    origem_transacao TEXT NOT NULL,
    arquivo_origem TEXT,
    linha_origem INTEGER,
    protocolo TEXT,
    endereco_origem TEXT,
    sequencia_origem TEXT,
    adaptador_versao TEXT NOT NULL,
    schema_versao INTEGER NOT NULL,
    metadados_json TEXT NOT NULL,
    ingerido_em_utc TEXT NOT NULL,
    criado_em_utc TEXT NOT NULL,
    UNIQUE (equipamento_id, timestamp_utc, variavel, canal)
)
"""
_SQL_CRIAR_CONFLITOS = """
CREATE TABLE IF NOT EXISTS conflitos_registros_normalizados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipamento_id TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    variavel TEXT NOT NULL,
    canal TEXT NOT NULL DEFAULT '',
    registro_existente_json TEXT NOT NULL,
    registro_recebido_json TEXT NOT NULL,
    origem_transacao TEXT NOT NULL,
    detectado_em_utc TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendente'
        CHECK (status IN ('pendente', 'revisado', 'descartado', 'resolvido'))
)
"""
_SQL_CRIAR_EXECUCOES = """
CREATE TABLE IF NOT EXISTS execucoes_ingestao (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    execucao_id TEXT NOT NULL UNIQUE,
    fonte_sistema TEXT NOT NULL,
    equipamento_id TEXT NOT NULL,
    inicio_consulta_utc TEXT NOT NULL,
    fim_consulta_utc TEXT NOT NULL,
    iniciado_em_utc TEXT NOT NULL,
    finalizado_em_utc TEXT,
    status TEXT NOT NULL
        CHECK (status IN ('iniciada', 'concluida', 'falhou', 'revertida')),
    registros_recebidos INTEGER NOT NULL DEFAULT 0,
    registros_inseridos INTEGER NOT NULL DEFAULT 0,
    registros_duplicados INTEGER NOT NULL DEFAULT 0,
    registros_conflitantes INTEGER NOT NULL DEFAULT 0,
    registros_invalidos INTEGER NOT NULL DEFAULT 0,
    mensagem TEXT
)
"""
_SQL_INSERIR_REGISTRO = """
INSERT INTO registros_normalizados (
    equipamento_id, fonte_sistema, tipo_registro, timestamp_utc,
    timestamp_local, variavel, canal, valor, unidade, qualidade,
    qualidade_detalhe, granularidade_segundos, valor_original,
    unidade_original, escala_aplicada, deslocamento_aplicado,
    origem_transacao, arquivo_origem, linha_origem, protocolo,
    endereco_origem, sequencia_origem, adaptador_versao, schema_versao,
    metadados_json, ingerido_em_utc, criado_em_utc
) VALUES (
    :equipamento_id, :fonte_sistema, :tipo_registro, :timestamp_utc,
    :timestamp_local, :variavel, :canal, :valor, :unidade, :qualidade,
    :qualidade_detalhe, :granularidade_segundos, :valor_original,
    :unidade_original, :escala_aplicada, :deslocamento_aplicado,
    :origem_transacao, :arquivo_origem, :linha_origem, :protocolo,
    :endereco_origem, :sequencia_origem, :adaptador_versao, :schema_versao,
    :metadados_json, :ingerido_em_utc, :criado_em_utc
)
"""
_SQL_INSERIR_EXECUCAO = """
INSERT INTO execucoes_ingestao (
    execucao_id, fonte_sistema, equipamento_id, inicio_consulta_utc,
    fim_consulta_utc, iniciado_em_utc, finalizado_em_utc, status,
    registros_recebidos, registros_inseridos, registros_duplicados,
    registros_conflitantes, registros_invalidos, mensagem
) VALUES (
    :execucao_id, :fonte_sistema, :equipamento_id, :inicio_consulta_utc,
    :fim_consulta_utc, :iniciado_em_utc, :finalizado_em_utc, :status,
    :registros_recebidos, :registros_inseridos, :registros_duplicados,
    :registros_conflitantes, :registros_invalidos, :mensagem
)
"""
_SQL_ATUALIZAR_EXECUCAO = """
UPDATE execucoes_ingestao
SET finalizado_em_utc = :finalizado_em_utc,
    status = :status,
    registros_recebidos = :registros_recebidos,
    registros_inseridos = :registros_inseridos,
    registros_duplicados = :registros_duplicados,
    registros_conflitantes = :registros_conflitantes,
    registros_invalidos = :registros_invalidos,
    mensagem = :mensagem
WHERE execucao_id = :execucao_id
"""


class ErroPersistencia(Exception):
    """Erro-base da persistência de registros normalizados."""


class PersistenciaInvalida(ErroPersistencia):
    """A solicitação de persistência não atende ao contrato."""


class SchemaPersistenciaInvalido(ErroPersistencia):
    """O banco não contém o schema temporário esperado."""


class LotePersistenciaInvalido(PersistenciaInvalida):
    """Um lote contém dados incompatíveis com a execução declarada."""


class PersistenciaSinteticaProibida(LotePersistenciaInvalido):
    """O lote contém dados sintéticos sem autorização explícita."""


class ConflitoPersistencia(ErroPersistencia):
    """Um conflito foi encontrado no modo estrito."""


class FalhaTransacao(ErroPersistencia):
    """A transação SQLite não pôde ser concluída."""


@dataclass(frozen=True)
class ResultadoPersistencia:
    execucao_id: str
    registros_recebidos: int
    registros_inseridos: int
    registros_duplicados: int
    registros_conflitantes: int
    registros_invalidos: int
    conflitos_registrados: int
    transacao_confirmada: bool
    avisos: tuple[str, ...]
    inicio_utc: datetime
    fim_utc: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.execucao_id, str) or not self.execucao_id.strip():
            raise ValueError("execucao_id não pode ser vazio.")
        contagens = (
            self.registros_recebidos,
            self.registros_inseridos,
            self.registros_duplicados,
            self.registros_conflitantes,
            self.registros_invalidos,
            self.conflitos_registrados,
        )
        if any(
            isinstance(contagem, bool)
            or not isinstance(contagem, int)
            or contagem < 0
            for contagem in contagens
        ):
            raise ValueError("As contagens devem ser inteiros não negativos.")
        if self.registros_recebidos != sum(contagens[1:5]):
            raise ValueError(
                "As categorias devem ser exclusivas e somar registros_recebidos."
            )
        if not isinstance(self.transacao_confirmada, bool):
            raise TypeError("transacao_confirmada deve ser booleano.")
        avisos = tuple(self.avisos)
        if any(not isinstance(aviso, str) for aviso in avisos):
            raise TypeError("avisos deve conter somente textos.")
        object.__setattr__(self, "avisos", avisos)
        _validar_utc("inicio_utc", self.inicio_utc)
        _validar_utc("fim_utc", self.fim_utc)
        if self.inicio_utc > self.fim_utc:
            raise ValueError("inicio_utc deve ser anterior ou igual a fim_utc.")


def _validar_utc(nome: str, valor: datetime) -> None:
    if not isinstance(valor, datetime):
        raise TypeError(f"{nome} deve ser datetime.")
    if valor.tzinfo is None or valor.utcoffset() is None:
        raise ValueError(f"{nome} deve incluir timezone UTC.")
    if valor.utcoffset().total_seconds() != 0:
        raise ValueError(f"{nome} deve ter offset UTC.")


def _timestamp_iso(valor: datetime | None) -> str | None:
    if valor is None:
        return None
    if not isinstance(valor, datetime) or valor.tzinfo is None or valor.utcoffset() is None:
        raise ValueError("Timestamp persistido deve incluir timezone.")
    return valor.isoformat()


def registro_para_dict(registro: RegistroNormalizado) -> dict[str, Any]:
    if not isinstance(registro, RegistroNormalizado):
        raise TypeError("registro deve ser RegistroNormalizado.")
    return {
        "equipamento_id": registro.equipamento_id,
        "fonte_sistema": registro.fonte_sistema,
        "tipo_registro": registro.tipo_registro.value,
        "timestamp_utc": _timestamp_iso(registro.timestamp_utc),
        "timestamp_local": _timestamp_iso(registro.timestamp_local),
        "variavel": registro.variavel,
        "canal": registro.canal,
        "valor": registro.valor,
        "unidade": registro.unidade,
        "qualidade": registro.qualidade.value,
        "qualidade_detalhe": list(registro.qualidade_detalhe),
        "granularidade_segundos": registro.granularidade_segundos,
        "valor_original": registro.valor_original,
        "unidade_original": registro.unidade_original,
        "escala_aplicada": registro.escala_aplicada,
        "deslocamento_aplicado": registro.deslocamento_aplicado,
        "origem_transacao": registro.origem_transacao,
        "arquivo_origem": registro.arquivo_origem,
        "linha_origem": registro.linha_origem,
        "protocolo": registro.protocolo,
        "endereco_origem": registro.endereco_origem,
        "sequencia_origem": registro.sequencia_origem,
        "adaptador_versao": registro.adaptador_versao,
        "schema_versao": registro.schema_versao,
        "metadados": dict(registro.metadados),
        "ingerido_em_utc": _timestamp_iso(registro.ingerido_em_utc),
    }


def registro_para_json(registro: RegistroNormalizado) -> str:
    return json.dumps(
        registro_para_dict(registro),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _mapping_linha_sqlite(linha: Any) -> dict[str, Any]:
    if isinstance(linha, Mapping):
        return dict(linha)
    if not isinstance(linha, sqlite3.Row):
        raise TypeError("linha deve ser sqlite3.Row ou mapeamento.")
    return {chave: linha[chave] for chave in linha.keys()}


def registro_de_linha_sqlite(linha: Any) -> RegistroNormalizado:
    dados = _mapping_linha_sqlite(linha)
    try:
        detalhes = json.loads(dados["qualidade_detalhe"])
        metadados = json.loads(dados["metadados_json"])
        if not isinstance(detalhes, list) or not isinstance(metadados, dict):
            raise ValueError("JSON de qualidade ou metadados possui formato inválido.")
        return RegistroNormalizado(
            equipamento_id=dados["equipamento_id"],
            fonte_sistema=dados["fonte_sistema"],
            tipo_registro=TipoRegistro(dados["tipo_registro"]),
            timestamp_utc=datetime.fromisoformat(dados["timestamp_utc"]),
            timestamp_local=(
                None
                if dados["timestamp_local"] is None
                else datetime.fromisoformat(dados["timestamp_local"])
            ),
            variavel=dados["variavel"],
            canal=dados["canal"] or None,
            valor=dados["valor"],
            unidade=dados["unidade"],
            qualidade=QualidadeRegistro(dados["qualidade"]),
            qualidade_detalhe=tuple(detalhes),
            granularidade_segundos=dados["granularidade_segundos"],
            valor_original=dados["valor_original"],
            unidade_original=dados["unidade_original"],
            escala_aplicada=dados["escala_aplicada"],
            deslocamento_aplicado=dados["deslocamento_aplicado"],
            origem_transacao=dados["origem_transacao"],
            arquivo_origem=dados["arquivo_origem"],
            linha_origem=dados["linha_origem"],
            protocolo=dados["protocolo"],
            endereco_origem=dados["endereco_origem"],
            sequencia_origem=dados["sequencia_origem"],
            adaptador_versao=dados["adaptador_versao"],
            schema_versao=dados["schema_versao"],
            metadados=metadados,
            ingerido_em_utc=datetime.fromisoformat(dados["ingerido_em_utc"]),
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as erro:
        raise SchemaPersistenciaInvalido(
            "A linha SQLite não pode ser reconstruída como RegistroNormalizado."
        ) from erro


def _linha_para_dict(cursor: sqlite3.Cursor, linha: tuple[Any, ...]) -> dict[str, Any]:
    if cursor.description is None:
        raise SchemaPersistenciaInvalido("A consulta SQLite não retornou colunas.")
    return {
        descricao[0]: valor
        for descricao, valor in zip(cursor.description, linha, strict=True)
    }


def _registro_para_sqlite(
    registro: RegistroNormalizado,
    criado_em_utc: datetime,
) -> dict[str, Any]:
    dados = registro_para_dict(registro)
    return {
        "equipamento_id": dados["equipamento_id"],
        "fonte_sistema": dados["fonte_sistema"],
        "tipo_registro": dados["tipo_registro"],
        "timestamp_utc": dados["timestamp_utc"],
        "timestamp_local": dados["timestamp_local"],
        "variavel": dados["variavel"],
        "canal": dados["canal"] or "",
        "valor": dados["valor"],
        "unidade": dados["unidade"],
        "qualidade": dados["qualidade"],
        "qualidade_detalhe": json.dumps(
            dados["qualidade_detalhe"],
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ),
        "granularidade_segundos": dados["granularidade_segundos"],
        "valor_original": dados["valor_original"],
        "unidade_original": dados["unidade_original"],
        "escala_aplicada": dados["escala_aplicada"],
        "deslocamento_aplicado": dados["deslocamento_aplicado"],
        "origem_transacao": dados["origem_transacao"],
        "arquivo_origem": dados["arquivo_origem"],
        "linha_origem": dados["linha_origem"],
        "protocolo": dados["protocolo"],
        "endereco_origem": dados["endereco_origem"],
        "sequencia_origem": dados["sequencia_origem"],
        "adaptador_versao": dados["adaptador_versao"],
        "schema_versao": dados["schema_versao"],
        "metadados_json": json.dumps(
            dados["metadados"],
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ),
        "ingerido_em_utc": dados["ingerido_em_utc"],
        "criado_em_utc": _timestamp_iso(criado_em_utc),
    }


def _assinatura_semantica(registro: RegistroNormalizado) -> tuple[Any, ...]:
    return (
        registro.valor,
        registro.unidade,
        registro.qualidade,
        registro.qualidade_detalhe,
        registro.valor_original,
        registro.unidade_original,
        registro.escala_aplicada,
        registro.deslocamento_aplicado,
    )


def _validar_execucao(
    registros: Iterable[RegistroNormalizado],
    *,
    fonte_sistema: str,
    equipamento_id: str,
    inicio_consulta_utc: datetime,
    fim_consulta_utc: datetime,
    permitir_sinteticos: bool,
) -> tuple[RegistroNormalizado, ...]:
    if not isinstance(fonte_sistema, str) or fonte_sistema not in _FONTES_PERMITIDAS:
        raise LotePersistenciaInvalido("fonte_sistema não permitida.")
    if (
        not isinstance(equipamento_id, str)
        or not _PADRAO_EQUIPAMENTO_ID.fullmatch(equipamento_id)
    ):
        raise LotePersistenciaInvalido("equipamento_id inválido.")
    if not isinstance(permitir_sinteticos, bool):
        raise TypeError("permitir_sinteticos deve ser booleano.")
    try:
        contexto = ContextoLeitura(inicio_consulta_utc, fim_consulta_utc)
        lote = tuple(registros)
    except (TypeError, ValueError) as erro:
        raise LotePersistenciaInvalido(
            "Período ou coleção de registros inválida."
        ) from erro

    if any(not isinstance(registro, RegistroNormalizado) for registro in lote):
        raise LotePersistenciaInvalido(
            "O lote deve conter somente RegistroNormalizado."
        )
    sinteticos = tuple(
        registro.metadados.get("sintetico") is True
        for registro in lote
    )
    if any(sinteticos) and not all(sinteticos):
        raise LotePersistenciaInvalido(
            "Um lote não pode misturar registros sintéticos e reais."
        )
    if any(sinteticos) and not permitir_sinteticos:
        raise PersistenciaSinteticaProibida(
            "Registros sintéticos exigem permitir_sinteticos=True."
        )

    for registro in lote:
        if (
            registro.fonte_sistema != fonte_sistema
            or registro.equipamento_id != equipamento_id
        ):
            raise LotePersistenciaInvalido(
                "Todos os registros devem pertencer à fonte e ao equipamento declarados."
            )
        if not (
            contexto.inicio_utc
            <= registro.timestamp_utc
            <= contexto.fim_utc
        ):
            raise LotePersistenciaInvalido(
                "O lote contém timestamp fora do período consultado."
            )
        try:
            registro_para_json(registro)
        except (TypeError, ValueError) as erro:
            raise LotePersistenciaInvalido(
                "Um registro não pode ser serializado em JSON determinístico."
            ) from erro
    return lote


class RepositorioRegistros(ABC):
    @abstractmethod
    def preparar_schema(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def persistir(
        self,
        registros: Iterable[RegistroNormalizado],
        *,
        fonte_sistema: str,
        equipamento_id: str,
        inicio_consulta_utc: datetime,
        fim_consulta_utc: datetime,
        execucao_id: str | None = None,
        permitir_sinteticos: bool = False,
        falhar_em_conflito: bool = False,
    ) -> ResultadoPersistencia:
        raise NotImplementedError

    @abstractmethod
    def buscar_por_chave(
        self,
        chave_natural: tuple[str, datetime, str, str | None],
    ) -> RegistroNormalizado | None:
        raise NotImplementedError

    @abstractmethod
    def contar(self) -> int:
        raise NotImplementedError

    @abstractmethod
    def fechar(self) -> None:
        raise NotImplementedError


class RepositorioRegistrosSQLite(RepositorioRegistros):
    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(conn, sqlite3.Connection):
            raise TypeError("conn deve ser sqlite3.Connection.")
        if clock is not None and not callable(clock):
            raise TypeError("clock deve ser chamável.")
        self._conn = conn
        self._clock = (
            clock if clock is not None else lambda: datetime.now(timezone.utc)
        )
        self._schema_preparado = False

    def preparar_schema(self) -> None:
        self._iniciar_transacao()
        try:
            comandos = (
                _SQL_CRIAR_REGISTROS,
                _SQL_CRIAR_CONFLITOS,
                _SQL_CRIAR_EXECUCOES,
                """
                CREATE INDEX IF NOT EXISTS idx_registros_normalizados_timestamp
                ON registros_normalizados(timestamp_utc)
                """,
                """
                CREATE INDEX IF NOT EXISTS idx_registros_normalizados_equipamento
                ON registros_normalizados(equipamento_id)
                """,
                """
                CREATE INDEX IF NOT EXISTS idx_registros_normalizados_variavel
                ON registros_normalizados(variavel)
                """,
                """
                CREATE INDEX IF NOT EXISTS idx_conflitos_registros_status
                ON conflitos_registros_normalizados(status)
                """,
                """
                CREATE INDEX IF NOT EXISTS idx_execucoes_ingestao_inicio
                ON execucoes_ingestao(iniciado_em_utc)
                """,
            )
            for comando in comandos:
                self._conn.execute(comando)
            self._validar_schema()
            self._conn.commit()
        except sqlite3.Error as erro:
            self._rollback(erro)
            raise SchemaPersistenciaInvalido(
                "Não foi possível preparar o schema temporário."
            ) from erro
        except Exception as erro:
            self._rollback(erro)
            raise
        self._schema_preparado = True

    def persistir(
        self,
        registros: Iterable[RegistroNormalizado],
        *,
        fonte_sistema: str,
        equipamento_id: str,
        inicio_consulta_utc: datetime,
        fim_consulta_utc: datetime,
        execucao_id: str | None = None,
        permitir_sinteticos: bool = False,
        falhar_em_conflito: bool = False,
    ) -> ResultadoPersistencia:
        self._exigir_schema()
        if not isinstance(falhar_em_conflito, bool):
            raise TypeError("falhar_em_conflito deve ser booleano.")
        lote = _validar_execucao(
            registros,
            fonte_sistema=fonte_sistema,
            equipamento_id=equipamento_id,
            inicio_consulta_utc=inicio_consulta_utc,
            fim_consulta_utc=fim_consulta_utc,
            permitir_sinteticos=permitir_sinteticos,
        )
        if execucao_id is None:
            execucao_id = str(uuid.uuid4())
        elif not isinstance(execucao_id, str) or not execucao_id.strip():
            raise ValueError("execucao_id deve ser texto não vazio.")

        inicio = self._agora_utc()
        grupos = self._agrupar_lote(lote)
        self._iniciar_transacao()
        inseridos = 0
        duplicados = 0
        conflitantes = 0
        conflitos_registrados = 0
        try:
            self._conn.execute(
                _SQL_INSERIR_EXECUCAO,
                self._dados_execucao(
                    execucao_id=execucao_id,
                    fonte_sistema=fonte_sistema,
                    equipamento_id=equipamento_id,
                    inicio_consulta_utc=inicio_consulta_utc,
                    fim_consulta_utc=fim_consulta_utc,
                    iniciado_em_utc=inicio,
                    status="iniciada",
                    registros_recebidos=len(lote),
                    registros_inseridos=0,
                    registros_duplicados=0,
                    registros_conflitantes=0,
                    registros_invalidos=0,
                    mensagem=None,
                ),
            )
            for chave in sorted(grupos):
                variantes = grupos[chave]
                existente = self._buscar_linha_por_chave(chave)
                if existente is None:
                    if len(variantes) == 1:
                        registro, repeticoes = variantes[0]
                        self._conn.execute(
                            _SQL_INSERIR_REGISTRO,
                            _registro_para_sqlite(registro, self._agora_utc()),
                        )
                        inseridos += 1
                        duplicados += repeticoes
                        continue

                    conflitantes += len(variantes)
                    duplicados += sum(repeticoes for _, repeticoes in variantes)
                    referencia = variantes[0][0]
                    for recebido, _ in variantes[1:]:
                        self._registrar_conflito(referencia, recebido)
                        conflitos_registrados += 1
                    if falhar_em_conflito:
                        raise ConflitoPersistencia(
                            "Conflito detectado; o lote inteiro será revertido."
                        )
                    continue

                registro_existente = registro_de_linha_sqlite(existente)
                for registro, repeticoes in variantes:
                    if _assinatura_semantica(
                        registro_existente
                    ) == _assinatura_semantica(registro):
                        duplicados += 1 + repeticoes
                        continue

                    conflitantes += 1
                    duplicados += repeticoes
                    self._registrar_conflito(registro_existente, registro)
                    conflitos_registrados += 1
                    if falhar_em_conflito:
                        raise ConflitoPersistencia(
                            "Conflito detectado; o lote inteiro será revertido."
                        )

            fim = self._agora_utc()
            contagens = {
                "registros_recebidos": len(lote),
                "registros_inseridos": inseridos,
                "registros_duplicados": duplicados,
                "registros_conflitantes": conflitantes,
                "registros_invalidos": 0,
            }
            atualizacao = self._conn.execute(
                _SQL_ATUALIZAR_EXECUCAO,
                {
                    "execucao_id": execucao_id,
                    "finalizado_em_utc": _timestamp_iso(fim),
                    "status": "concluida",
                    "mensagem": None,
                    **contagens,
                },
            )
            if atualizacao.rowcount != 1:
                raise FalhaTransacao(
                    "A execucao de ingestao nao foi finalizada no banco."
                )
            self._conn.commit()
        except ConflitoPersistencia as erro:
            self._rollback(erro)
            self._registrar_falha_segura(
                erro,
                execucao_id=execucao_id,
                fonte_sistema=fonte_sistema,
                equipamento_id=equipamento_id,
                inicio_consulta_utc=inicio_consulta_utc,
                fim_consulta_utc=fim_consulta_utc,
                iniciado_em_utc=inicio,
                status="revertida",
                registros_recebidos=len(lote),
                registros_inseridos=inseridos,
                registros_duplicados=duplicados,
                registros_conflitantes=conflitantes,
                mensagem=str(erro),
            )
            raise
        except Exception as erro:
            self._rollback(erro)
            self._registrar_falha_segura(
                erro,
                execucao_id=execucao_id,
                fonte_sistema=fonte_sistema,
                equipamento_id=equipamento_id,
                inicio_consulta_utc=inicio_consulta_utc,
                fim_consulta_utc=fim_consulta_utc,
                iniciado_em_utc=inicio,
                status="falhou",
                registros_recebidos=len(lote),
                registros_inseridos=inseridos,
                registros_duplicados=duplicados,
                registros_conflitantes=conflitantes,
                mensagem=str(erro),
            )
            if isinstance(erro, ErroPersistencia):
                raise
            raise FalhaTransacao("A transação do lote falhou e foi revertida.") from erro

        return ResultadoPersistencia(
            execucao_id=execucao_id,
            registros_recebidos=len(lote),
            registros_inseridos=inseridos,
            registros_duplicados=duplicados,
            registros_conflitantes=conflitantes,
            registros_invalidos=0,
            conflitos_registrados=conflitos_registrados,
            transacao_confirmada=True,
            avisos=(
                (f"conflitos_registrados:{conflitos_registrados}",)
                if conflitos_registrados
                else ()
            ),
            inicio_utc=inicio,
            fim_utc=fim,
        )

    def buscar_por_chave(
        self,
        chave_natural: tuple[str, datetime, str, str | None],
    ) -> RegistroNormalizado | None:
        self._exigir_schema()
        if not isinstance(chave_natural, tuple) or len(chave_natural) != 4:
            raise TypeError("chave_natural deve ser uma tupla de quatro campos.")
        equipamento_id, timestamp_utc, variavel, canal = chave_natural
        _validar_utc("timestamp_utc", timestamp_utc)
        if not isinstance(equipamento_id, str) or not isinstance(variavel, str):
            raise TypeError("A chave natural deve conter equipamento e variável em texto.")
        if canal is not None and not isinstance(canal, str):
            raise TypeError("canal deve ser texto ou None.")
        linha = self._buscar_linha_por_chave(chave_natural)
        return None if linha is None else registro_de_linha_sqlite(linha)

    def buscar_conflitos(
        self,
        status: str | None = "pendente",
    ) -> tuple[dict[str, Any], ...]:
        self._exigir_schema()
        if status is not None and (
            not isinstance(status, str) or status not in _STATUS_CONFLITO
        ):
            raise ValueError("status de conflito inválido.")
        if status is None:
            cursor = self._conn.execute(
                """
                SELECT id, equipamento_id, timestamp_utc, variavel, canal,
                       registro_existente_json, registro_recebido_json,
                       origem_transacao, detectado_em_utc, status
                FROM conflitos_registros_normalizados
                ORDER BY id
                """
            )
        else:
            cursor = self._conn.execute(
                """
                SELECT id, equipamento_id, timestamp_utc, variavel, canal,
                       registro_existente_json, registro_recebido_json,
                       origem_transacao, detectado_em_utc, status
                FROM conflitos_registros_normalizados
                WHERE status = ?
                ORDER BY id
                """,
                (status,),
            )
        return tuple(_linha_para_dict(cursor, linha) for linha in cursor.fetchall())

    def contar(self) -> int:
        self._exigir_schema()
        try:
            return self._conn.execute(
                "SELECT COUNT(*) FROM registros_normalizados"
            ).fetchone()[0]
        except sqlite3.Error as erro:
            raise SchemaPersistenciaInvalido(
                "Não foi possível contar os registros normalizados."
            ) from erro

    def fechar(self) -> None:
        self._conn.close()
        self._schema_preparado = False

    def _exigir_schema(self) -> None:
        if not self._schema_preparado:
            raise SchemaPersistenciaInvalido(
                "Execute preparar_schema antes de usar o repositório."
            )

    def _agora_utc(self) -> datetime:
        try:
            agora = self._clock()
            _validar_utc("clock()", agora)
            return agora
        except (TypeError, ValueError) as erro:
            raise PersistenciaInvalida(
                "clock() deve retornar datetime com offset UTC."
            ) from erro

    def _iniciar_transacao(self) -> None:
        if self._conn.in_transaction:
            raise FalhaTransacao(
                "A conexão já possui uma transação ativa; ela não será alterada."
            )
        try:
            self._conn.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as erro:
            raise FalhaTransacao("Não foi possível iniciar a transação SQLite.") from erro

    def _rollback(self, erro_original: Exception) -> None:
        try:
            if self._conn.in_transaction:
                self._conn.rollback()
        except sqlite3.Error as erro_rollback:
            erro_original.add_note(
                f"Falha adicional durante rollback: {erro_rollback}"
            )

    def _validar_schema(self) -> None:
        colunas_esperadas = {
            "registros_normalizados": set(_COLUNAS_REGISTRO),
            "conflitos_registros_normalizados": {
                "id",
                "equipamento_id",
                "timestamp_utc",
                "variavel",
                "canal",
                "registro_existente_json",
                "registro_recebido_json",
                "origem_transacao",
                "detectado_em_utc",
                "status",
            },
            "execucoes_ingestao": {
                "id",
                "execucao_id",
                "fonte_sistema",
                "equipamento_id",
                "inicio_consulta_utc",
                "fim_consulta_utc",
                "iniciado_em_utc",
                "finalizado_em_utc",
                "status",
                "registros_recebidos",
                "registros_inseridos",
                "registros_duplicados",
                "registros_conflitantes",
                "registros_invalidos",
                "mensagem",
            },
        }
        try:
            for tabela, esperadas in colunas_esperadas.items():
                encontradas = {
                    linha[1]
                    for linha in self._conn.execute(
                        f'PRAGMA table_info("{tabela}")'
                    ).fetchall()
                }
                if not esperadas.issubset(encontradas):
                    raise SchemaPersistenciaInvalido(
                        f"A tabela {tabela} não possui todas as colunas esperadas."
                    )
            if not self._possui_chave_unica_natural():
                raise SchemaPersistenciaInvalido(
                    "A tabela de registros não possui a chave natural única."
                )
        except sqlite3.Error as erro:
            raise SchemaPersistenciaInvalido(
                "Não foi possível validar o schema SQLite."
            ) from erro

    def _possui_chave_unica_natural(self) -> bool:
        indices = self._conn.execute(
            "PRAGMA index_list('registros_normalizados')"
        ).fetchall()
        for indice in indices:
            nome, unico = indice[1], indice[2]
            if not unico:
                continue
            campos = self._conn.execute(
                f'PRAGMA index_info("{nome}")'
            ).fetchall()
            if tuple(campo[2] for campo in campos) == (
                "equipamento_id",
                "timestamp_utc",
                "variavel",
                "canal",
            ):
                return True
        return False

    def _buscar_linha_por_chave(
        self,
        chave_natural: tuple[str, datetime, str, str | None],
    ) -> dict[str, Any] | None:
        equipamento_id, timestamp_utc, variavel, canal = chave_natural
        cursor = self._conn.execute(
            """
            SELECT *
            FROM registros_normalizados
            WHERE equipamento_id = ?
              AND timestamp_utc = ?
              AND variavel = ?
              AND canal = ?
            """,
            (
                equipamento_id,
                _timestamp_iso(timestamp_utc),
                variavel,
                canal or "",
            ),
        )
        linha = cursor.fetchone()
        return None if linha is None else _linha_para_dict(cursor, linha)

    @staticmethod
    def _agrupar_lote(
        registros: tuple[RegistroNormalizado, ...],
    ) -> dict[
        tuple[str, datetime, str, str],
        tuple[tuple[RegistroNormalizado, int], ...],
    ]:
        grupos: dict[
            tuple[str, datetime, str, str],
            dict[tuple[Any, ...], list[RegistroNormalizado]],
        ] = {}
        for registro in registros:
            grupos.setdefault(registro.chave_natural, {}).setdefault(
                _assinatura_semantica(registro), []
            ).append(registro)

        agrupados = {}
        for chave, assinaturas in grupos.items():
            variantes = []
            for registros_da_assinatura in assinaturas.values():
                representante = min(
                    registros_da_assinatura,
                    key=registro_para_json,
                )
                variantes.append(
                    (representante, len(registros_da_assinatura) - 1)
                )
            agrupados[chave] = tuple(
                sorted(variantes, key=lambda par: registro_para_json(par[0]))
            )
        return agrupados

    def _registrar_conflito(
        self,
        existente: RegistroNormalizado,
        recebido: RegistroNormalizado,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO conflitos_registros_normalizados (
                equipamento_id, timestamp_utc, variavel, canal,
                registro_existente_json, registro_recebido_json,
                origem_transacao, detectado_em_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                recebido.equipamento_id,
                _timestamp_iso(recebido.timestamp_utc),
                recebido.variavel,
                recebido.canal or "",
                registro_para_json(existente),
                registro_para_json(recebido),
                recebido.origem_transacao,
                _timestamp_iso(self._agora_utc()),
            ),
        )

    def _dados_execucao(
        self,
        *,
        execucao_id: str,
        fonte_sistema: str,
        equipamento_id: str,
        inicio_consulta_utc: datetime,
        fim_consulta_utc: datetime,
        iniciado_em_utc: datetime,
        status: str,
        registros_recebidos: int,
        registros_inseridos: int,
        registros_duplicados: int,
        registros_conflitantes: int,
        registros_invalidos: int,
        mensagem: str | None,
        finalizado_em_utc: datetime | None = None,
    ) -> dict[str, Any]:
        return {
            "execucao_id": execucao_id,
            "fonte_sistema": fonte_sistema,
            "equipamento_id": equipamento_id,
            "inicio_consulta_utc": _timestamp_iso(inicio_consulta_utc),
            "fim_consulta_utc": _timestamp_iso(fim_consulta_utc),
            "iniciado_em_utc": _timestamp_iso(iniciado_em_utc),
            "finalizado_em_utc": _timestamp_iso(finalizado_em_utc),
            "status": status,
            "registros_recebidos": registros_recebidos,
            "registros_inseridos": registros_inseridos,
            "registros_duplicados": registros_duplicados,
            "registros_conflitantes": registros_conflitantes,
            "registros_invalidos": registros_invalidos,
            "mensagem": mensagem,
        }

    def _registrar_falha_segura(
        self,
        erro_original: Exception,
        *,
        execucao_id: str,
        fonte_sistema: str,
        equipamento_id: str,
        inicio_consulta_utc: datetime,
        fim_consulta_utc: datetime,
        iniciado_em_utc: datetime,
        status: str,
        registros_recebidos: int,
        registros_inseridos: int,
        registros_duplicados: int,
        registros_conflitantes: int,
        mensagem: str,
    ) -> None:
        try:
            finalizado = self._agora_utc()
            self._iniciar_transacao()
            self._conn.execute(
                _SQL_INSERIR_EXECUCAO,
                self._dados_execucao(
                    execucao_id=execucao_id,
                    fonte_sistema=fonte_sistema,
                    equipamento_id=equipamento_id,
                    inicio_consulta_utc=inicio_consulta_utc,
                    fim_consulta_utc=fim_consulta_utc,
                    iniciado_em_utc=iniciado_em_utc,
                    finalizado_em_utc=finalizado,
                    status=status,
                    registros_recebidos=registros_recebidos,
                    registros_inseridos=registros_inseridos,
                    registros_duplicados=registros_duplicados,
                    registros_conflitantes=registros_conflitantes,
                    registros_invalidos=0,
                    mensagem=mensagem,
                ),
            )
            self._conn.commit()
        except Exception as erro_auditoria:
            self._rollback(erro_auditoria)
            erro_original.add_note(
                f"Não foi possível registrar a execução {status}: {erro_auditoria}"
            )
