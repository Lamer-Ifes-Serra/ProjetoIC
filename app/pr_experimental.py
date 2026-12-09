"""Experimental GHI-based PR calculations, separate from the legacy indicator."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
import math

import pandas as pd


INICIO_ENERGIA_PHB = date(2025, 5, 20)
METODO = "PR_GHI_experimental_v1"
STATUS_VALIDO = "valido_experimental"
STATUS_PARCIAL = "parcial"
STATUS_INDISPONIVEL = "indisponivel"
INTERVALOS_POR_DIA = 96
DURACAO_INTERVALO_HORAS = 0.25
ETIQUETA_ENERGIA_DIVERGENTE = "energia_diverge_da_potencia"

SENSORES_GHI_PERMITIDOS = frozenset({"LPPYRA02", "LPNET14"})

_INDICES_SENSOR = {
    "LPPYRA02": (0, 1),
    "LPNET14": (2, 3),
}


def _normalizar_data(valor, nome):
    if isinstance(valor, datetime):
        raise ValueError(f"{nome} deve ser uma data civil, sem horário.")
    if isinstance(valor, date):
        return valor
    if not isinstance(valor, str):
        raise TypeError(f"{nome} deve ser uma data no formato YYYY-MM-DD.")
    try:
        resultado = date.fromisoformat(valor)
    except ValueError as exc:
        raise ValueError(f"{nome} deve estar no formato YYYY-MM-DD.") from exc
    if resultado.isoformat() != valor:
        raise ValueError(f"{nome} deve estar no formato YYYY-MM-DD.")
    return resultado


def _validar_numero(valor, nome, minimo, inclusivo):
    if isinstance(valor, bool):
        raise ValueError(f"{nome} deve ser numérico.")
    try:
        resultado = float(valor)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{nome} deve ser numérico.") from exc
    if not math.isfinite(resultado):
        raise ValueError(f"{nome} deve ser finito.")
    if resultado < minimo or (not inclusivo and resultado == minimo):
        operador = "maior ou igual a" if inclusivo else "maior que"
        raise ValueError(f"{nome} deve ser {operador} {minimo}.")
    return resultado


def _validar_entrada(inicio, fim, sensor, corte_irradiancia_w_m2, potencia_instalada_kwp):
    data_inicio = _normalizar_data(inicio, "inicio")
    data_fim = _normalizar_data(fim, "fim")
    if data_inicio < INICIO_ENERGIA_PHB:
        raise ValueError("inicio não pode ser anterior a 2025-05-20.")
    if data_inicio > data_fim:
        raise ValueError("inicio deve ser anterior ou igual a fim.")
    if not isinstance(sensor, str) or sensor not in SENSORES_GHI_PERMITIDOS:
        permitidos = ", ".join(sorted(SENSORES_GHI_PERMITIDOS))
        raise ValueError(f"sensor inválido; use um destes: {permitidos}.")
    corte = _validar_numero(corte_irradiancia_w_m2, "corte_irradiancia_w_m2", 0, True)
    potencia = _validar_numero(potencia_instalada_kwp, "potencia_instalada_kwp", 0, False)
    return data_inicio, data_fim, corte, potencia


def _datas(inicio, fim):
    atual = inicio
    while atual <= fim:
        yield atual
        atual += timedelta(days=1)


def _grade_civil(inicio, fim):
    return {
        datetime.combine(dia, time.min) + timedelta(minutes=15 * indice)
        for dia in _datas(inicio, fim)
        for indice in range(INTERVALOS_POR_DIA)
    }


def _formatar_timestamp(valor):
    return valor.strftime("%Y-%m-%d %H:%M:%S")


def _parse_timestamp(valor, coluna):
    if isinstance(valor, datetime):
        resultado = valor
    elif isinstance(valor, str):
        try:
            resultado = datetime.fromisoformat(valor)
        except ValueError as exc:
            raise ValueError(f"timestamp inválido em {coluna}: {valor!r}") from exc
    else:
        raise ValueError(f"timestamp inválido em {coluna}: {valor!r}")
    if resultado.tzinfo is not None:
        raise ValueError(f"{coluna} deve conter horário civil local sem fuso.")
    return resultado


def _tem_etiqueta(qualidade, etiqueta):
    if not qualidade or not isinstance(qualidade, str):
        return False
    etiquetas = {
        item.strip().casefold()
        for item in qualidade.split(";")
        if item.strip()
    }
    return etiqueta.casefold() in etiquetas


def _valor_nao_negativo(valor):
    if valor is None:
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numero) or numero < 0:
        return None
    return numero


def _ghi_valido(valor, flag):
    if flag != 0:
        return None
    return _valor_nao_negativo(valor)


def _consultar_registros(conn, inicio, fim):
    inicio_local = datetime.combine(inicio, time.min)
    fim_exclusivo = datetime.combine(fim + timedelta(days=1), time.min)
    limite_inferior = _formatar_timestamp(inicio_local)
    limite_superior = _formatar_timestamp(fim_exclusivo)

    phb = conn.execute(
        """SELECT ts_local, energia_intervalo_kwh, qualidade
           FROM phb_leitura
           WHERE ts_local >= ? AND ts_local < ?
           ORDER BY ts_local""",
        (limite_inferior, limite_superior),
    ).fetchall()
    meteorologia = conn.execute(
        """SELECT timestamp_15min,
                  ghi_lppyra02_w_m2, flag_ghi_lppyra02_w_m2,
                  ghi_lpnet14_w_m2, flag_ghi_lpnet14_w_m2
           FROM meteorologia_15min
           WHERE timestamp_15min >= ? AND timestamp_15min < ?
           ORDER BY timestamp_15min""",
        (limite_inferior, limite_superior),
    ).fetchall()
    return phb, meteorologia


def _flags_resultado(
    slots_civis_ausentes,
    registros_divergentes,
    registros_duplicados,
    registros_fora_grade,
    intervalos_solares_observados,
    pr_experimental_pct,
):
    valores = {
        "usa_ghi": True,
        "nao_usa_poa": True,
        "potencia_instalada_nao_confirmada": True,
        "sensor_nao_validado_metrologicamente": True,
        "cobertura_observada_proxy": True,
        "intervalos_ausentes": slots_civis_ausentes > 0,
        "energia_divergente_excluida": registros_divergentes > 0,
        "timestamps_duplicados_excluidos": registros_duplicados > 0,
        "timestamps_fora_grade_excluidos": registros_fora_grade > 0,
        "sem_intervalos_solares_observados": intervalos_solares_observados == 0,
        "pr_acima_de_100_pct": (
            pr_experimental_pct is not None and pr_experimental_pct > 100.0
        ),
    }
    valores["flags"] = tuple(sorted(nome for nome, ativo in valores.items() if ativo))
    return valores


def _status(cobertura_observada_pct, intervalos_pareados_validos, irradiacao):
    if (
        cobertura_observada_pct is None
        or intervalos_pareados_validos == 0
        or irradiacao is None
        or irradiacao <= 0
    ):
        return STATUS_INDISPONIVEL
    if cobertura_observada_pct >= 95.0:
        return STATUS_VALIDO
    if cobertura_observada_pct >= 80.0:
        return STATUS_PARCIAL
    return STATUS_INDISPONIVEL


def _preparar_registros(phb, meteorologia, grade):
    phb_por_timestamp = defaultdict(list)
    divergentes_por_data = defaultdict(int)
    fora_grade_por_data = defaultdict(int)
    meteorologia_por_timestamp = {}
    meteorologia_fora_grade_por_data = defaultdict(int)

    for timestamp, energia, qualidade in phb:
        instante = _parse_timestamp(timestamp, "phb_leitura.ts_local")
        phb_por_timestamp[instante].append((energia, qualidade))
        if _tem_etiqueta(qualidade, ETIQUETA_ENERGIA_DIVERGENTE):
            divergentes_por_data[instante.date()] += 1
        if instante not in grade:
            fora_grade_por_data[instante.date()] += 1

    for linha in meteorologia:
        instante = _parse_timestamp(linha[0], "meteorologia_15min.timestamp_15min")
        if instante in meteorologia_por_timestamp:
            raise ValueError(f"timestamp meteorológico duplicado: {_formatar_timestamp(instante)}")
        meteorologia_por_timestamp[instante] = linha[1:]
        if instante not in grade:
            meteorologia_fora_grade_por_data[instante.date()] += 1

    duplicados_por_data = defaultdict(int)
    for instante, registros in phb_por_timestamp.items():
        if len(registros) > 1:
            duplicados_por_data[instante.date()] += len(registros)

    return (
        phb_por_timestamp,
        meteorologia_por_timestamp,
        divergentes_por_data,
        duplicados_por_data,
        fora_grade_por_data,
        meteorologia_fora_grade_por_data,
    )


def _resultado_diario(
    dia,
    sensor,
    corte_irradiancia_w_m2,
    potencia_instalada_kwp,
    dados,
):
    (
        phb_por_timestamp,
        meteorologia_por_timestamp,
        divergentes_por_data,
        duplicados_por_data,
        phb_fora_grade_por_data,
        meteo_fora_grade_por_data,
    ) = dados
    inicio_dia = datetime.combine(dia, time.min)
    slots = [inicio_dia + timedelta(minutes=15 * indice) for indice in range(96)]
    indice_valor, indice_flag = _INDICES_SENSOR[sensor]
    energia_total = 0.0
    irradiacao_total = 0.0
    intervalos_phb_validos = 0
    intervalos_meteorologicos_validos = 0
    intervalos_pareados_validos = 0
    intervalos_solares_observados = 0
    slots_civis_ausentes = 0

    for slot in slots:
        registros_phb = phb_por_timestamp.get(slot, [])
        registro_meteo = meteorologia_por_timestamp.get(slot)
        if not registros_phb or registro_meteo is None:
            slots_civis_ausentes += 1

        energia = None
        if len(registros_phb) == 1:
            energia_bruta, qualidade = registros_phb[0]
            if not _tem_etiqueta(qualidade, ETIQUETA_ENERGIA_DIVERGENTE):
                energia = _valor_nao_negativo(energia_bruta)
                if energia is not None:
                    intervalos_phb_validos += 1

        ghi_selecionado = None
        if registro_meteo is not None:
            ghi_lppyra02 = _ghi_valido(registro_meteo[0], registro_meteo[1])
            ghi_lpnet14 = _ghi_valido(registro_meteo[2], registro_meteo[3])
            if (
                (ghi_lppyra02 is not None and ghi_lppyra02 > corte_irradiancia_w_m2)
                or (ghi_lpnet14 is not None and ghi_lpnet14 > corte_irradiancia_w_m2)
            ):
                intervalos_solares_observados += 1
            ghi_selecionado = _ghi_valido(
                registro_meteo[indice_valor],
                registro_meteo[indice_flag],
            )
            if ghi_selecionado is not None:
                intervalos_meteorologicos_validos += 1

        if (
            energia is not None
            and ghi_selecionado is not None
            and ghi_selecionado > corte_irradiancia_w_m2
        ):
            intervalos_pareados_validos += 1
            energia_total += energia
            irradiacao_total += ghi_selecionado * DURACAO_INTERVALO_HORAS / 1000.0

    energia_ac_kwh = energia_total if intervalos_pareados_validos else None
    irradiacao_ghi_kwh_m2 = irradiacao_total if intervalos_pareados_validos else None
    geracao_referencia_kwh = (
        potencia_instalada_kwp * irradiacao_ghi_kwh_m2
        if irradiacao_ghi_kwh_m2 is not None
        else None
    )
    cobertura_civil_pct = (
        100.0 * (INTERVALOS_POR_DIA - slots_civis_ausentes) / INTERVALOS_POR_DIA
    )
    cobertura_observada_pct = (
        100.0 * intervalos_pareados_validos / intervalos_solares_observados
        if intervalos_solares_observados
        else None
    )
    status = _status(
        cobertura_observada_pct,
        intervalos_pareados_validos,
        irradiacao_ghi_kwh_m2,
    )
    pr_experimental = (
        energia_ac_kwh / geracao_referencia_kwh
        if status != STATUS_INDISPONIVEL
        and energia_ac_kwh is not None
        and geracao_referencia_kwh is not None
        and geracao_referencia_kwh > 0
        else None
    )
    pr_experimental_pct = (
        100.0 * pr_experimental if pr_experimental is not None else None
    )
    registros_duplicados = duplicados_por_data[dia]
    registros_fora_grade = (
        phb_fora_grade_por_data[dia] + meteo_fora_grade_por_data[dia]
    )
    flags = _flags_resultado(
        slots_civis_ausentes,
        divergentes_por_data[dia],
        registros_duplicados,
        registros_fora_grade,
        intervalos_solares_observados,
        pr_experimental_pct,
    )

    resultado = {
        "inicio": _formatar_timestamp(inicio_dia),
        "fim": _formatar_timestamp(inicio_dia + timedelta(days=1)),
        "metodo": METODO,
        "sensor": sensor,
        "corte_irradiancia_w_m2": corte_irradiancia_w_m2,
        "potencia_instalada_kwp": potencia_instalada_kwp,
        "potencia_instalada_status": "hipotese_nao_confirmada",
        "energia_ac_kwh": energia_ac_kwh,
        "irradiacao_ghi_kwh_m2": irradiacao_ghi_kwh_m2,
        "geracao_referencia_kwh": geracao_referencia_kwh,
        "pr_experimental": pr_experimental,
        "pr_experimental_pct": pr_experimental_pct,
        "intervalos_civis_esperados": INTERVALOS_POR_DIA,
        "intervalos_phb_validos": intervalos_phb_validos,
        "intervalos_meteorologicos_validos": intervalos_meteorologicos_validos,
        "intervalos_pareados_validos": intervalos_pareados_validos,
        "intervalos_solares_observados": intervalos_solares_observados,
        "registros_energia_divergente_excluidos": divergentes_por_data[dia],
        "registros_phb_duplicados_excluidos": registros_duplicados,
        "registros_fora_grade_excluidos": registros_fora_grade,
        "slots_phb_ausentes": sum(not phb_por_timestamp.get(slot) for slot in slots),
        "slots_meteorologicos_ausentes": sum(
            slot not in meteorologia_por_timestamp for slot in slots
        ),
        "slots_civis_ausentes": slots_civis_ausentes,
        "cobertura_civil_pct": cobertura_civil_pct,
        "cobertura_observada_pct": cobertura_observada_pct,
        "status": status,
    }
    resultado.update(flags)
    return resultado


def _calcular_diarios_validado(
    conn,
    data_inicio,
    data_fim,
    sensor,
    corte,
    potencia,
):
    grade = _grade_civil(data_inicio, data_fim)
    phb, meteorologia = _consultar_registros(conn, data_inicio, data_fim)
    dados = _preparar_registros(phb, meteorologia, grade)
    return pd.DataFrame(
        [
            _resultado_diario(
                dia,
                sensor,
                corte,
                potencia,
                dados,
            )
            for dia in _datas(data_inicio, data_fim)
        ]
    )


def calcular_pr_ghi_diario(
    conn,
    inicio,
    fim,
    sensor,
    corte_irradiancia_w_m2=20.0,
    potencia_instalada_kwp=140.0,
):
    """Return one row per inclusive local civil date in ``inicio``..``fim``."""
    data_inicio, data_fim, corte, potencia = _validar_entrada(
        inicio, fim, sensor, corte_irradiancia_w_m2, potencia_instalada_kwp
    )
    return _calcular_diarios_validado(
        conn, data_inicio, data_fim, sensor, corte, potencia
    )


def _somar_coluna(frame, coluna):
    valores = [float(valor) for valor in frame[coluna] if pd.notna(valor)]
    return sum(valores) if valores else None


def _agregar_periodo(diarios, data_inicio, data_fim, sensor, corte, potencia):
    intervalos_civis_esperados = int(diarios["intervalos_civis_esperados"].sum())
    slots_civis_ausentes = int(diarios["slots_civis_ausentes"].sum())
    intervalos_pareados_validos = int(diarios["intervalos_pareados_validos"].sum())
    intervalos_solares_observados = int(diarios["intervalos_solares_observados"].sum())
    energia_ac_kwh = _somar_coluna(diarios, "energia_ac_kwh")
    irradiacao_ghi_kwh_m2 = _somar_coluna(diarios, "irradiacao_ghi_kwh_m2")
    geracao_referencia_kwh = (
        potencia * irradiacao_ghi_kwh_m2
        if irradiacao_ghi_kwh_m2 is not None
        else None
    )
    cobertura_civil_pct = (
        100.0
        * (intervalos_civis_esperados - slots_civis_ausentes)
        / intervalos_civis_esperados
        if intervalos_civis_esperados
        else 0.0
    )
    cobertura_observada_pct = (
        100.0 * intervalos_pareados_validos / intervalos_solares_observados
        if intervalos_solares_observados
        else None
    )
    status = _status(
        cobertura_observada_pct,
        intervalos_pareados_validos,
        irradiacao_ghi_kwh_m2,
    )
    pr_experimental = (
        energia_ac_kwh / geracao_referencia_kwh
        if status != STATUS_INDISPONIVEL
        and energia_ac_kwh is not None
        and geracao_referencia_kwh is not None
        and geracao_referencia_kwh > 0
        else None
    )
    pr_experimental_pct = (
        100.0 * pr_experimental if pr_experimental is not None else None
    )

    registros_divergentes = int(
        diarios["registros_energia_divergente_excluidos"].sum()
    )
    registros_duplicados = int(diarios["registros_phb_duplicados_excluidos"].sum())
    registros_fora_grade = int(diarios["registros_fora_grade_excluidos"].sum())
    flags = _flags_resultado(
        slots_civis_ausentes,
        registros_divergentes,
        registros_duplicados,
        registros_fora_grade,
        intervalos_solares_observados,
        pr_experimental_pct,
    )
    resultado = {
        "inicio": datetime.combine(data_inicio, time.min).strftime("%Y-%m-%d %H:%M:%S"),
        "fim": datetime.combine(
            data_fim + timedelta(days=1), time.min
        ).strftime("%Y-%m-%d %H:%M:%S"),
        "metodo": METODO,
        "sensor": sensor,
        "corte_irradiancia_w_m2": corte,
        "potencia_instalada_kwp": potencia,
        "potencia_instalada_status": "hipotese_nao_confirmada",
        "energia_ac_kwh": energia_ac_kwh,
        "irradiacao_ghi_kwh_m2": irradiacao_ghi_kwh_m2,
        "geracao_referencia_kwh": geracao_referencia_kwh,
        "pr_experimental": pr_experimental,
        "pr_experimental_pct": pr_experimental_pct,
        "intervalos_civis_esperados": intervalos_civis_esperados,
        "intervalos_phb_validos": int(diarios["intervalos_phb_validos"].sum()),
        "intervalos_meteorologicos_validos": int(
            diarios["intervalos_meteorologicos_validos"].sum()
        ),
        "intervalos_pareados_validos": intervalos_pareados_validos,
        "intervalos_solares_observados": intervalos_solares_observados,
        "registros_energia_divergente_excluidos": registros_divergentes,
        "registros_phb_duplicados_excluidos": registros_duplicados,
        "registros_fora_grade_excluidos": registros_fora_grade,
        "slots_phb_ausentes": int(diarios["slots_phb_ausentes"].sum()),
        "slots_meteorologicos_ausentes": int(
            diarios["slots_meteorologicos_ausentes"].sum()
        ),
        "slots_civis_ausentes": slots_civis_ausentes,
        "cobertura_civil_pct": cobertura_civil_pct,
        "cobertura_observada_pct": cobertura_observada_pct,
        "dias_validos": int((diarios["status"] == STATUS_VALIDO).sum()),
        "dias_parciais": int((diarios["status"] == STATUS_PARCIAL).sum()),
        "dias_indisponiveis": int(
            (diarios["status"] == STATUS_INDISPONIVEL).sum()
        ),
        "status": status,
    }
    resultado.update(flags)
    return resultado


def calcular_pr_ghi_periodo(
    conn,
    inicio,
    fim,
    sensor,
    corte_irradiancia_w_m2=20.0,
    potencia_instalada_kwp=140.0,
):
    """Return one row aggregated by ratio of sums over inclusive local dates."""
    data_inicio, data_fim, corte, potencia = _validar_entrada(
        inicio, fim, sensor, corte_irradiancia_w_m2, potencia_instalada_kwp
    )
    diarios = _calcular_diarios_validado(
        conn, data_inicio, data_fim, sensor, corte, potencia
    )
    resultado = _agregar_periodo(
        diarios, data_inicio, data_fim, sensor, corte, potencia
    )
    return pd.DataFrame([resultado])


def comparar_sensores_pr(
    conn,
    inicio,
    fim,
    corte_irradiancia_w_m2=20.0,
    potencia_instalada_kwp=140.0,
):
    """Return separate period results for LPPYRA02 and LPNET14."""
    resultados = [
        calcular_pr_ghi_periodo(
            conn,
            inicio,
            fim,
            sensor,
            corte_irradiancia_w_m2,
            potencia_instalada_kwp,
        )
        for sensor in sorted(SENSORES_GHI_PERMITIDOS)
    ]
    return pd.concat(resultados, ignore_index=True)
