import csv
import hashlib
import math
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .base import (
    ConfiguracaoFonteInvalida,
    ContextoLeitura,
    FonteDados,
    FonteIndisponivel,
    RegistroInvalido,
    ResultadoFonte,
    separar_duplicatas,
)
from .modelos import QualidadeRegistro, RegistroNormalizado, TipoRegistro


_PHB_COLUNAS_OBRIGATORIAS = (
    "ts_utc",
    "ts_local",
    "potencia_w",
    "energia_intervalo_kwh",
    "i_ac_1_a",
    "i_ac_2_a",
    "i_ac_3_a",
    "temperatura_c",
    "inversores_ativos",
    "inversores_total",
    "modo_texto",
    "qualidade",
    "arquivo",
)
_KSTAR_COLUNAS_OBRIGATORIAS = (
    "ts_utc",
    "ts_local",
    "potencia_w",
    "energia_total_kwh",
    "energia_intervalo_kwh",
    "pv1_w",
    "pv2_w",
    "pv3_w",
    "pv1_v",
    "pv2_v",
    "pv3_v",
    "pv1_a",
    "pv2_a",
    "pv3_a",
    "temp_radiador_c",
    "modo",
    "modo_original",
    "modo_inferido",
    "hora_corrigida",
    "qualidade",
    "arquivo",
)
_FORMATO_TIMESTAMP = "%Y-%m-%d %H:%M:%S"
_FUSO_LOCAL_IFES = timezone(timedelta(hours=-3))
_ETIQUETAS_QUALIDADE_CONHECIDAS = frozenset(
    {
        "energia_diverge_da_potencia",
        "hora_corrigida_+3h",
        "modo_inferido",
    }
)
_SEPARADOR_ETIQUETAS = re.compile(r"[;,|]")
_MAX_AVISOS_DETALHADOS = 100


def _texto_opcional(valor: Any) -> str | None:
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto or None


def _erro_campo(arquivo: str, numero_linha: int, coluna: str, detalhe: str) -> RegistroInvalido:
    return RegistroInvalido(
        f"{arquivo}: linha {numero_linha}, coluna {coluna}: {detalhe}."
    )


def _real_opcional(
    valor: Any,
    coluna: str,
    numero_linha: int,
    arquivo: str,
) -> float | None:
    texto = _texto_opcional(valor)
    if texto is None:
        return None
    try:
        numero = float(texto)
    except (ValueError, OverflowError) as erro:
        raise _erro_campo(arquivo, numero_linha, coluna, "valor numérico inválido") from erro
    if not math.isfinite(numero):
        raise _erro_campo(arquivo, numero_linha, coluna, "valor numérico não finito")
    return numero


def _inteiro_opcional(
    valor: Any,
    coluna: str,
    numero_linha: int,
    arquivo: str,
) -> int | None:
    texto = _texto_opcional(valor)
    if texto is None:
        return None
    try:
        return int(texto)
    except (ValueError, OverflowError) as erro:
        raise _erro_campo(arquivo, numero_linha, coluna, "valor inteiro inválido") from erro


def _flag_opcional(
    valor: Any,
    coluna: str,
    numero_linha: int,
    arquivo: str,
) -> bool | None:
    texto = _texto_opcional(valor)
    if texto is None:
        return None
    normalizado = texto.casefold()
    if normalizado in ("true", "1"):
        return True
    if normalizado in ("false", "0"):
        return False
    raise _erro_campo(arquivo, numero_linha, coluna, "flag inválida")


def _timestamp_utc(
    valor: Any,
    coluna: str,
    numero_linha: int,
    arquivo: str,
) -> datetime:
    texto = _texto_opcional(valor)
    if texto is None:
        raise _erro_campo(arquivo, numero_linha, coluna, "timestamp obrigatório vazio")
    try:
        instante = datetime.strptime(texto, _FORMATO_TIMESTAMP)
    except ValueError as erro:
        raise _erro_campo(arquivo, numero_linha, coluna, "timestamp inválido") from erro
    return instante.replace(tzinfo=timezone.utc)


def _timestamp_local(
    valor: Any,
    coluna: str,
    numero_linha: int,
    arquivo: str,
) -> datetime:
    texto = _texto_opcional(valor)
    if texto is None:
        raise _erro_campo(arquivo, numero_linha, coluna, "timestamp local obrigatório vazio")
    try:
        instante = datetime.strptime(texto, _FORMATO_TIMESTAMP)
    except ValueError as erro:
        raise _erro_campo(arquivo, numero_linha, coluna, "timestamp local inválido") from erro
    return instante.replace(tzinfo=_FUSO_LOCAL_IFES)


def _etiquetas_qualidade(valor: Any) -> tuple[str, ...]:
    texto = _texto_opcional(valor)
    if texto is None:
        return ()

    etiquetas: list[str] = []
    for parte in _SEPARADOR_ETIQUETAS.split(texto):
        etiqueta = parte.strip()
        if not etiqueta or etiqueta.casefold() == "ok":
            continue
        normalizada = etiqueta.casefold()
        etiquetas.append(
            normalizada
            if normalizada in _ETIQUETAS_QUALIDADE_CONHECIDAS
            else etiqueta
        )
    return tuple(dict.fromkeys(etiquetas))


def _deve_omitir_zero_historico_inversores_ativos(
    row: Mapping[str, Any],
    quantidade: int,
) -> bool:
    timestamp = _texto_opcional(row.get("ts_utc"))
    if (
        timestamp is None
        or quantidade != 0
        or _texto_opcional(row.get("potencia_w")) is not None
        or _texto_opcional(row.get("energia_intervalo_kwh")) is not None
    ):
        return False
    try:
        ano = datetime.strptime(timestamp, _FORMATO_TIMESTAMP).year
    except ValueError:
        return False
    return ano < 2025


def _timestamp_local_incoerente(
    timestamp_utc: datetime,
    timestamp_local: datetime,
) -> bool:
    utc_parede = timestamp_utc.replace(tzinfo=None)
    local_parede = timestamp_local.replace(tzinfo=None)
    return utc_parede - local_parede != timedelta(hours=3)


def _validar_cabecalho(
    reader: csv.DictReader,
    caminho: Path,
    colunas_obrigatorias: tuple[str, ...],
) -> tuple[str, ...]:
    cabecalho = reader.fieldnames
    if not cabecalho:
        raise RegistroInvalido(f"{caminho.name}: CSV vazio ou sem cabeçalho.")
    if any(not coluna.strip() for coluna in cabecalho):
        raise RegistroInvalido(f"{caminho.name}: cabeçalho contém coluna vazia.")
    if len(cabecalho) != len(set(cabecalho)):
        raise RegistroInvalido(f"{caminho.name}: cabeçalho contém colunas duplicadas.")

    faltando = sorted(set(colunas_obrigatorias) - set(cabecalho))
    if faltando:
        raise ConfiguracaoFonteInvalida(
            f"{caminho.name}: colunas obrigatórias ausentes: {', '.join(faltando)}."
        )
    return tuple(sorted(set(cabecalho) - set(colunas_obrigatorias)))


@contextmanager
def _abrir_csv(
    caminho: Path,
    colunas_obrigatorias: tuple[str, ...],
) -> Iterator[tuple[csv.DictReader, tuple[str, ...]]]:
    try:
        arquivo = caminho.open("r", encoding="utf-8-sig", newline="")
    except OSError as erro:
        raise FonteIndisponivel(f"{caminho.name}: arquivo indisponível para leitura.") from erro

    with arquivo:
        reader = csv.DictReader(arquivo)
        colunas_extras = _validar_cabecalho(reader, caminho, colunas_obrigatorias)
        yield reader, colunas_extras


class _Avisos:
    def __init__(self) -> None:
        self._avisos: list[str] = []
        self._vistos: set[str] = set()
        self._omitidos = 0

    def adicionar(self, aviso: str) -> None:
        if aviso in self._vistos:
            return
        if len(self._avisos) < _MAX_AVISOS_DETALHADOS:
            self._vistos.add(aviso)
            self._avisos.append(aviso)
        else:
            self._omitidos += 1

    def como_tupla(self) -> tuple[str, ...]:
        if self._omitidos:
            return (*self._avisos, f"avisos_omitidos:{self._omitidos}")
        return tuple(self._avisos)


class _AcumuladorLinha:
    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho
        self.registros: list[RegistroNormalizado] = []
        self.registros_invalidos = 0
        self.avisos = _Avisos()

    def opcional(
        self,
        parser: Callable[[Any, str, int, str], Any],
        row: Mapping[str, Any],
        coluna: str,
        numero_linha: int,
    ) -> Any:
        try:
            return parser(row.get(coluna), coluna, numero_linha, self.caminho.name)
        except RegistroInvalido as erro:
            self.registros_invalidos += 1
            self.avisos.adicionar(str(erro))
            return None


def _metadados_coluna(coluna: str, extras: Mapping[str, Any] | None = None) -> dict[str, Any]:
    metadados: dict[str, Any] = {
        "coluna_origem": coluna,
        "fonte_csv_normalizado": True,
    }
    if extras:
        metadados.update(extras)
    return metadados


def _criar_registro(
    *,
    equipamento_id: str,
    fonte_sistema: str,
    timestamp_utc: datetime,
    timestamp_local: datetime,
    variavel: str,
    valor: float | int | None,
    unidade: str | None,
    qualidade: QualidadeRegistro,
    qualidade_detalhe: tuple[str, ...],
    origem_transacao: str,
    arquivo_origem: str,
    linha_origem: int,
    coluna_origem: str,
    valor_original: str | None,
    canal: str | None = None,
    tipo_registro: TipoRegistro = TipoRegistro.MEDICAO,
    metadados_extras: Mapping[str, Any] | None = None,
) -> RegistroNormalizado:
    return RegistroNormalizado(
        equipamento_id=equipamento_id,
        fonte_sistema=fonte_sistema,
        tipo_registro=tipo_registro,
        timestamp_utc=timestamp_utc,
        variavel=variavel,
        valor=valor,
        unidade=unidade,
        qualidade=qualidade,
        origem_transacao=origem_transacao,
        ingerido_em_utc=datetime.now(timezone.utc),
        canal=canal,
        timestamp_local=timestamp_local,
        valor_original=valor_original,
        qualidade_detalhe=qualidade_detalhe,
        arquivo_origem=arquivo_origem,
        linha_origem=linha_origem,
        protocolo="CSV",
        adaptador_versao="1",
        schema_versao=1,
        metadados=_metadados_coluna(coluna_origem, metadados_extras),
    )


def _qualidade_phb(etiquetas: tuple[str, ...]) -> QualidadeRegistro:
    if any(
        etiqueta not in _ETIQUETAS_QUALIDADE_CONHECIDAS
        for etiqueta in etiquetas
    ):
        return QualidadeRegistro.NAO_CONFIRMADO
    if "energia_diverge_da_potencia" in etiquetas:
        return QualidadeRegistro.NAO_CONFIRMADO
    return QualidadeRegistro.VALIDO


def _iterar_registros_phb(
    row: Mapping[str, Any],
    numero_linha: int,
    timestamp_utc: datetime,
    timestamp_local: datetime,
    arquivo_nome: str,
    local_incoerente: bool,
    acumulador: _AcumuladorLinha,
) -> Iterator[RegistroNormalizado]:
    origem = _texto_opcional(row.get("arquivo")) or arquivo_nome
    etiquetas = _etiquetas_qualidade(row.get("qualidade"))
    desconhecidas = tuple(
        etiqueta
        for etiqueta in etiquetas
        if etiqueta not in _ETIQUETAS_QUALIDADE_CONHECIDAS
    )
    if desconhecidas:
        acumulador.avisos.adicionar(
            f"qualidade_nao_reconhecida:{numero_linha}:qualidade"
        )

    detalhes = list(etiquetas)
    if local_incoerente:
        detalhes.append("timestamp_local_incoerente")
        acumulador.avisos.adicionar(
            f"timestamp_local_incoerente:{numero_linha}"
        )
    qualidade = _qualidade_phb(etiquetas)

    def emitir_real(
        coluna: str,
        variavel: str,
        unidade: str,
        canal: str | None = None,
    ) -> Iterator[RegistroNormalizado]:
        texto = _texto_opcional(row.get(coluna))
        if texto is None:
            return
        valor = acumulador.opcional(_real_opcional, row, coluna, numero_linha)
        if valor is not None:
            yield _criar_registro(
                equipamento_id="usina-phb",
                fonte_sistema="phb",
                timestamp_utc=timestamp_utc,
                timestamp_local=timestamp_local,
                variavel=variavel,
                valor=valor,
                unidade=unidade,
                qualidade=qualidade,
                qualidade_detalhe=tuple(dict.fromkeys(detalhes)),
                origem_transacao=origem,
                arquivo_origem=origem,
                linha_origem=numero_linha,
                coluna_origem=coluna,
                valor_original=texto,
                canal=canal,
            )

    def emitir_inteiro(
        coluna: str,
        variavel: str,
    ) -> Iterator[RegistroNormalizado]:
        texto = _texto_opcional(row.get(coluna))
        if texto is None:
            return
        valor = acumulador.opcional(_inteiro_opcional, row, coluna, numero_linha)
        if valor is not None:
            yield _criar_registro(
                equipamento_id="usina-phb",
                fonte_sistema="phb",
                timestamp_utc=timestamp_utc,
                timestamp_local=timestamp_local,
                variavel=variavel,
                valor=valor,
                unidade="1",
                qualidade=qualidade,
                qualidade_detalhe=tuple(dict.fromkeys(detalhes)),
                origem_transacao=origem,
                arquivo_origem=origem,
                linha_origem=numero_linha,
                coluna_origem=coluna,
                valor_original=texto,
            )

    yield from emitir_real("potencia_w", "potencia_ativa", "W")
    yield from emitir_real("energia_intervalo_kwh", "energia_intervalo", "kWh")
    for coluna, canal in (
        ("i_ac_1_a", "fase_1"),
        ("i_ac_2_a", "fase_2"),
        ("i_ac_3_a", "fase_3"),
    ):
        yield from emitir_real(coluna, "corrente_ac", "A", canal)
    yield from emitir_real(
        "temperatura_c",
        "temperatura_inversor_agregada",
        "°C",
    )

    ativos_raw = _texto_opcional(row.get("inversores_ativos"))
    ativos = None
    if ativos_raw is not None:
        ativos = acumulador.opcional(
            _inteiro_opcional,
            row,
            "inversores_ativos",
            numero_linha,
        )
    if ativos is not None and not _deve_omitir_zero_historico_inversores_ativos(
        row, ativos
    ):
        yield _criar_registro(
            equipamento_id="usina-phb",
            fonte_sistema="phb",
            timestamp_utc=timestamp_utc,
            timestamp_local=timestamp_local,
            variavel="inversores_ativos",
            valor=ativos,
            unidade="1",
            qualidade=qualidade,
            qualidade_detalhe=tuple(dict.fromkeys(detalhes)),
            origem_transacao=origem,
            arquivo_origem=origem,
            linha_origem=numero_linha,
            coluna_origem="inversores_ativos",
            valor_original=ativos_raw,
        )
    yield from emitir_inteiro("inversores_total", "inversores_total")

    modo_texto = _texto_opcional(row.get("modo_texto"))
    if modo_texto is not None:
        acumulador.avisos.adicionar("modo_sem_semantica_oficial")
        detalhes_estado = tuple(
            dict.fromkeys((*detalhes, "modo_sem_semantica_oficial"))
        )
        yield _criar_registro(
            equipamento_id="usina-phb",
            fonte_sistema="phb",
            timestamp_utc=timestamp_utc,
            timestamp_local=timestamp_local,
            variavel="estado_operacao",
            valor=None,
            unidade=None,
            qualidade=QualidadeRegistro.NAO_CONFIRMADO,
            qualidade_detalhe=detalhes_estado,
            origem_transacao=origem,
            arquivo_origem=origem,
            linha_origem=numero_linha,
            coluna_origem="modo_texto",
            valor_original=modo_texto,
            tipo_registro=TipoRegistro.ESTADO,
        )


def _qualidade_kstar_medicao(
    corrigido: bool,
    etiquetas_desconhecidas: tuple[str, ...],
) -> QualidadeRegistro:
    if corrigido:
        return QualidadeRegistro.CORRIGIDO
    if etiquetas_desconhecidas:
        return QualidadeRegistro.NAO_CONFIRMADO
    return QualidadeRegistro.VALIDO


def _iterar_registros_kstar(
    row: Mapping[str, Any],
    numero_linha: int,
    timestamp_utc: datetime,
    timestamp_local: datetime,
    arquivo_nome: str,
    local_incoerente: bool,
    acumulador: _AcumuladorLinha,
) -> Iterator[RegistroNormalizado]:
    origem = _texto_opcional(row.get("arquivo")) or arquivo_nome
    etiquetas = list(_etiquetas_qualidade(row.get("qualidade")))
    desconhecidas = tuple(
        etiqueta
        for etiqueta in etiquetas
        if etiqueta not in _ETIQUETAS_QUALIDADE_CONHECIDAS
    )
    if desconhecidas:
        acumulador.avisos.adicionar(
            f"qualidade_nao_reconhecida:{numero_linha}:qualidade"
        )

    modo_inferido_raw = _texto_opcional(row.get("modo_inferido"))
    modo_inferido = None
    modo_inferido_invalido = False
    if modo_inferido_raw is not None:
        modo_inferido = acumulador.opcional(
            _flag_opcional,
            row,
            "modo_inferido",
            numero_linha,
        )
        modo_inferido_invalido = modo_inferido is None

    hora_corrigida_raw = _texto_opcional(row.get("hora_corrigida"))
    hora_corrigida = None
    hora_corrigida_invalida = False
    if hora_corrigida_raw is not None:
        hora_corrigida = acumulador.opcional(
            _flag_opcional,
            row,
            "hora_corrigida",
            numero_linha,
        )
        hora_corrigida_invalida = hora_corrigida is None

    modo_inferido = modo_inferido is True or "modo_inferido" in etiquetas
    corrigido = hora_corrigida is True or "hora_corrigida_+3h" in etiquetas
    if modo_inferido and "modo_inferido" not in etiquetas:
        etiquetas.append("modo_inferido")
    if corrigido and "hora_corrigida_+3h" not in etiquetas:
        etiquetas.append("hora_corrigida_+3h")

    detalhes = list(etiquetas)
    if modo_inferido_invalido:
        detalhes.append(f"campo_invalido:{numero_linha}:modo_inferido")
    if hora_corrigida_invalida:
        detalhes.append(f"campo_invalido:{numero_linha}:hora_corrigida")
    if local_incoerente:
        detalhes.append("timestamp_local_incoerente")
        acumulador.avisos.adicionar(
            f"timestamp_local_incoerente:{numero_linha}"
        )
    detalhes = list(dict.fromkeys(detalhes))

    qualidade_medicao = _qualidade_kstar_medicao(corrigido, desconhecidas)
    mapeamento = (
        ("potencia_w", "potencia_ativa", "W", None),
        ("energia_intervalo_kwh", "energia_intervalo", "kWh", None),
        ("energia_total_kwh", "energia_acumulada", "kWh", None),
        ("pv1_v", "tensao_pv", "V", "pv1"),
        ("pv2_v", "tensao_pv", "V", "pv2"),
        ("pv3_v", "tensao_pv", "V", "pv3"),
        ("pv1_a", "corrente_pv", "A", "pv1"),
        ("pv2_a", "corrente_pv", "A", "pv2"),
        ("pv3_a", "corrente_pv", "A", "pv3"),
        ("pv1_w", "potencia_pv", "W", "pv1"),
        ("pv2_w", "potencia_pv", "W", "pv2"),
        ("pv3_w", "potencia_pv", "W", "pv3"),
        ("temp_radiador_c", "temperatura_inversor", "°C", None),
    )
    for coluna, variavel, unidade, canal in mapeamento:
        texto = _texto_opcional(row.get(coluna))
        if texto is None:
            continue
        valor = acumulador.opcional(_real_opcional, row, coluna, numero_linha)
        if valor is None:
            continue
        yield _criar_registro(
            equipamento_id="kstar-inv01",
            fonte_sistema="kstar",
            timestamp_utc=timestamp_utc,
            timestamp_local=timestamp_local,
            variavel=variavel,
            valor=valor,
            unidade=unidade,
            qualidade=qualidade_medicao,
            qualidade_detalhe=tuple(detalhes),
            origem_transacao=origem,
            arquivo_origem=origem,
            linha_origem=numero_linha,
            coluna_origem=coluna,
            valor_original=texto,
            canal=canal,
        )

    modo_original = _texto_opcional(row.get("modo_original"))
    if modo_original is not None:
        modo = _texto_opcional(row.get("modo"))
        if modo is not None:
            acumulador.avisos.adicionar("modo_sem_semantica_oficial")
        if modo_inferido:
            qualidade_estado = QualidadeRegistro.INFERIDO
        elif corrigido:
            qualidade_estado = QualidadeRegistro.CORRIGIDO
        elif desconhecidas or modo_inferido_invalido or hora_corrigida_invalida:
            qualidade_estado = QualidadeRegistro.NAO_CONFIRMADO
        else:
            qualidade_estado = QualidadeRegistro.VALIDO
        metadados_estado = {"estado_normalizado": modo} if modo is not None else None
        yield _criar_registro(
            equipamento_id="kstar-inv01",
            fonte_sistema="kstar",
            timestamp_utc=timestamp_utc,
            timestamp_local=timestamp_local,
            variavel="estado_operacao",
            valor=None,
            unidade=None,
            qualidade=qualidade_estado,
            qualidade_detalhe=tuple(detalhes),
            origem_transacao=origem,
            arquivo_origem=origem,
            linha_origem=numero_linha,
            coluna_origem="modo_original",
            valor_original=modo_original,
            tipo_registro=TipoRegistro.ESTADO,
            metadados_extras=metadados_estado,
        )


_ConversorLinha = Callable[
    [
        Mapping[str, Any],
        int,
        datetime,
        datetime,
        str,
        bool,
        _AcumuladorLinha,
    ],
    Iterator[RegistroNormalizado],
]


def _calcular_hash(caminho: Path) -> str:
    sha256 = hashlib.sha256()
    try:
        with caminho.open("rb") as arquivo:
            for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
                sha256.update(bloco)
    except OSError as erro:
        raise FonteIndisponivel(
            f"{caminho.name}: arquivo indisponível para leitura."
        ) from erro
    return sha256.hexdigest()


def _arquivo_disponivel(caminho: Path) -> bool:
    try:
        if not caminho.is_file():
            return False
        with caminho.open("r", encoding="utf-8-sig", newline="") as arquivo:
            arquivo.read(0)
    except OSError:
        return False
    return True


def _validar_configuracao(
    caminho_csv: str | Path,
    calcular_hash: bool,
) -> tuple[Path, bool]:
    if isinstance(caminho_csv, str) and not caminho_csv.strip():
        raise ValueError("caminho_csv não pode ser vazio.")
    try:
        caminho = Path(caminho_csv)
    except TypeError as erro:
        raise TypeError("caminho_csv deve ser str ou PathLike.") from erro
    if not isinstance(calcular_hash, bool):
        raise TypeError("calcular_hash deve ser booleano.")
    return caminho, calcular_hash


def _resultado_arquivo(
    *,
    caminho: Path,
    fonte: str,
    equipamento_id: str,
    contexto: ContextoLeitura,
    acumulador: _AcumuladorLinha,
    calcular_hash: bool,
) -> ResultadoFonte:
    deduplicacao = separar_duplicatas(acumulador.registros)
    for primeiro, segundo in deduplicacao.conflitos:
        chave = primeiro.chave_natural
        acumulador.avisos.adicionar(
            "conflito:"
            + "|".join(
                (
                    chave[0],
                    chave[1].strftime(_FORMATO_TIMESTAMP),
                    chave[2],
                    chave[3],
                )
            )
        )

    unicos = deduplicacao.unicos
    duplicados = deduplicacao.duplicados
    conflitos = len(acumulador.registros) - len(unicos) - len(duplicados)
    try:
        metadados: dict[str, Any] = {
            "arquivo_nome": caminho.name,
            "arquivo_tamanho_bytes": caminho.stat().st_size,
        }
    except OSError as erro:
        raise FonteIndisponivel(
            f"{caminho.name}: arquivo indisponível para leitura."
        ) from erro
    if calcular_hash:
        metadados["arquivo_sha256"] = _calcular_hash(caminho)

    registros_lidos = (
        len(acumulador.registros) + acumulador.registros_invalidos
    )
    return ResultadoFonte(
        fonte=fonte,
        equipamento_id=equipamento_id,
        inicio_consulta_utc=contexto.inicio_utc,
        fim_consulta_utc=contexto.fim_utc,
        registros=unicos,
        registros_lidos=registros_lidos,
        registros_validos=len(unicos),
        registros_invalidos=acumulador.registros_invalidos,
        registros_duplicados=len(duplicados),
        registros_conflitantes=conflitos,
        avisos=acumulador.avisos.como_tupla(),
        metadados=metadados,
    )


def _ler_arquivo_csv(
    *,
    caminho: Path,
    fonte: str,
    equipamento_id: str,
    contexto: ContextoLeitura,
    colunas_obrigatorias: tuple[str, ...],
    conversor: _ConversorLinha,
    calcular_hash: bool,
) -> ResultadoFonte:
    if not isinstance(contexto, ContextoLeitura):
        raise TypeError("contexto deve ser ContextoLeitura.")
    if not _arquivo_disponivel(caminho):
        raise FonteIndisponivel(f"{caminho.name}: arquivo indisponível para leitura.")

    acumulador = _AcumuladorLinha(caminho)
    acumulador.avisos.adicionar("dados_csv_normalizado")
    linhas_csv = 0
    limite_atingido = False
    reader: csv.DictReader | None = None

    try:
        with _abrir_csv(caminho, colunas_obrigatorias) as (reader_aberto, extras):
            reader = reader_aberto
            if extras:
                acumulador.avisos.adicionar(
                    "colunas_extras:" + ",".join(extras)
                )
            for row in reader:
                numero_linha = reader.line_num
                linhas_csv += 1
                if None in row:
                    raise RegistroInvalido(
                        f"{caminho.name}: linha {numero_linha}, coluna extra: "
                        "quantidade de campos incompatível com o cabeçalho."
                    )

                timestamp_utc = _timestamp_utc(
                    row.get("ts_utc"), "ts_utc", numero_linha, caminho.name
                )
                timestamp_local = _timestamp_local(
                    row.get("ts_local"), "ts_local", numero_linha, caminho.name
                )
                if not (
                    contexto.inicio_utc
                    <= timestamp_utc
                    <= contexto.fim_utc
                ):
                    continue

                local_incoerente = _timestamp_local_incoerente(
                    timestamp_utc, timestamp_local
                )
                for registro in conversor(
                    row,
                    numero_linha,
                    timestamp_utc,
                    timestamp_local,
                    caminho.name,
                    local_incoerente,
                    acumulador,
                ):
                    acumulador.registros.append(registro)
                    if (
                        contexto.limite is not None
                        and len(acumulador.registros) >= contexto.limite
                    ):
                        limite_atingido = True
                        break
                if limite_atingido:
                    break
    except UnicodeDecodeError as erro:
        numero_linha = 1 if reader is None else reader.line_num
        raise RegistroInvalido(
            f"{caminho.name}: linha {numero_linha}, coluna CSV: codificação inválida."
        ) from erro
    except csv.Error as erro:
        numero_linha = 1 if reader is None else reader.line_num
        raise RegistroInvalido(
            f"{caminho.name}: linha {numero_linha}, coluna CSV: arquivo malformado."
        ) from erro

    if limite_atingido:
        acumulador.avisos.adicionar(f"limite_atingido:{contexto.limite}")
    if linhas_csv == 0:
        raise RegistroInvalido(f"{caminho.name}: CSV sem registros.")

    return _resultado_arquivo(
        caminho=caminho,
        fonte=fonte,
        equipamento_id=equipamento_id,
        contexto=contexto,
        acumulador=acumulador,
        calcular_hash=calcular_hash,
    )


class FonteArquivoPHB(FonteDados):
    nome_fonte = "phb"
    equipamento_id = "usina-phb"
    somente_leitura = True

    def __init__(
        self,
        caminho_csv: str | Path,
        calcular_hash: bool = False,
    ) -> None:
        self.caminho_csv, self.calcular_hash = _validar_configuracao(
            caminho_csv, calcular_hash
        )

    def verificar_disponibilidade(self) -> bool:
        return _arquivo_disponivel(self.caminho_csv)

    def ler(self, contexto: ContextoLeitura) -> ResultadoFonte:
        return _ler_arquivo_csv(
            caminho=self.caminho_csv,
            fonte=self.nome_fonte,
            equipamento_id=self.equipamento_id,
            contexto=contexto,
            colunas_obrigatorias=_PHB_COLUNAS_OBRIGATORIAS,
            conversor=_iterar_registros_phb,
            calcular_hash=self.calcular_hash,
        )


class FonteArquivoKSTAR(FonteDados):
    nome_fonte = "kstar"
    equipamento_id = "kstar-inv01"
    somente_leitura = True

    def __init__(
        self,
        caminho_csv: str | Path,
        calcular_hash: bool = False,
    ) -> None:
        self.caminho_csv, self.calcular_hash = _validar_configuracao(
            caminho_csv, calcular_hash
        )

    def verificar_disponibilidade(self) -> bool:
        return _arquivo_disponivel(self.caminho_csv)

    def ler(self, contexto: ContextoLeitura) -> ResultadoFonte:
        return _ler_arquivo_csv(
            caminho=self.caminho_csv,
            fonte=self.nome_fonte,
            equipamento_id=self.equipamento_id,
            contexto=contexto,
            colunas_obrigatorias=_KSTAR_COLUNAS_OBRIGATORIAS,
            conversor=_iterar_registros_kstar,
            calcular_hash=self.calcular_hash,
        )
