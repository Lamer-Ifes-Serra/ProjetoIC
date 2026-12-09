"""
dashboard.py - camada de apresentação sobre o leituras.db.

Este arquivo só LÊ o banco (via consultas.py) e desenha a interface. Toda a
lógica de query fica em consultas.py, e o cálculo de PR fica isolado em
performance_ratio.py -- de propósito, pra não virar um arquivo gigante com
tudo misturado.

Rodar com:  streamlit run dashboard.py
"""

import os
import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import banco
import catalogo_meteorologia as catalogo
import consultas
import performance_ratio as pr
import pr_experimental as pr_ghi

st.set_page_config(page_title="Monitoramento IFES Serra", layout="wide")

INVERSORES = ["INV01", "INV02", "INV03", "INV04"]
CORES_INVERSORES = {
    "INV01": "#1f77b4",
    "INV02": "#2ca02c",
    "INV03": "#d62728",  # vermelho de propósito - é o inversor do achado
    "INV04": "#9467bd",
}


# ------------------------------------------------------------------
# Conexão e dados base (com cache, pra não reabrir o banco a cada clique)
# ------------------------------------------------------------------

@st.cache_data(ttl=300)
def carregar_dados():
    with banco.conectar() as conn:
        return {
            "datas": consultas.datas_disponiveis(conn),
            "resumo": consultas.resumo_diario(conn),
            "hist_inv": consultas.historico_anual_inversores(conn),
            "hist_inv_long": consultas.historico_anual_inversores_long(conn),
            "hist_usina": consultas.historico_anual_usina(conn),
            "cobertura": consultas.cobertura_geral(conn),
        }


@st.cache_data(ttl=300)
def carregar_dia(data_iso):
    with banco.conectar() as conn:
        return consultas.leitura_15min_do_dia(conn, data_iso)


RELATORIOS_DB_ENV = "PROJETOIC_RELATORIOS_DB_PATH"


def _conectar_banco_relatorios(caminho):
    if not os.path.isfile(caminho):
        raise FileNotFoundError(f"Banco de historicos nao encontrado: {caminho}")
    uri = Path(caminho).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _qualidade_tem_etiqueta(qualidade, etiqueta):
    if not qualidade:
        return 0
    etiquetas = {
        item.strip().casefold()
        for item in str(qualidade).split(";")
        if item.strip()
    }
    return int(str(etiqueta).casefold() in etiquetas)


def _disponibilidade_pr_experimental(conn):
    tabelas = {
        linha[0]
        for linha in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    if "phb_leitura" not in tabelas:
        return None, "O banco selecionado não possui a tabela phb_leitura."
    if "meteorologia_15min" not in tabelas:
        return None, "O banco selecionado não possui a tabela meteorologia_15min."

    colunas_necessarias = {
        "phb_leitura": {"ts_local", "energia_intervalo_kwh", "qualidade"},
        "meteorologia_15min": {
            "timestamp_15min",
            "ghi_lppyra02_w_m2",
            "flag_ghi_lppyra02_w_m2",
            "ghi_lpnet14_w_m2",
            "flag_ghi_lpnet14_w_m2",
        },
    }
    for tabela, necessarias in colunas_necessarias.items():
        existentes = {
            linha[1] for linha in conn.execute(f"PRAGMA table_info({tabela})")
        }
        faltantes = sorted(necessarias - existentes)
        if faltantes:
            return None, (
                f"O schema de {tabela} não contém as colunas necessárias: "
                f"{', '.join(faltantes)}."
            )

    conn.create_function("pr_qualidade_tem_etiqueta", 2, _qualidade_tem_etiqueta)
    phb_inicio, phb_fim = conn.execute(
        """SELECT MIN(DATE(ts_local)), MAX(DATE(ts_local))
           FROM (
               SELECT ts_local,
                      COUNT(*) AS quantidade,
                      MAX(energia_intervalo_kwh) AS energia,
                      MAX(qualidade) AS qualidade
               FROM phb_leitura
               WHERE ts_local >= ?
               GROUP BY ts_local
           ) AS candidatos
           WHERE quantidade = 1
             AND energia IS NOT NULL
             AND energia >= 0
             AND pr_qualidade_tem_etiqueta(qualidade, ?) = 0""",
        (
            pr_ghi.INICIO_ENERGIA_PHB.isoformat() + " 00:00:00",
            pr_ghi.ETIQUETA_ENERGIA_DIVERGENTE,
        ),
    ).fetchone()
    if phb_inicio is None or phb_fim is None:
        total_phb = conn.execute("SELECT COUNT(*) FROM phb_leitura").fetchone()[0]
        if not total_phb:
            return None, "Não há energia PHB carregada neste banco."
        divergentes = conn.execute(
            """SELECT COUNT(*) FROM phb_leitura
               WHERE ts_local >= ?
                 AND pr_qualidade_tem_etiqueta(qualidade, ?) = 1""",
            (
                pr_ghi.INICIO_ENERGIA_PHB.isoformat() + " 00:00:00",
                pr_ghi.ETIQUETA_ENERGIA_DIVERGENTE,
            ),
        ).fetchone()[0]
        if divergentes:
            return None, (
                "Os registros PHB disponíveis foram excluídos pelas regras "
                "de qualidade; não há energia medida válida para calcular o PR."
            )
        return None, (
            "Não há dados PHB com energia medida válida desde 20/05/2025."
        )

    meteo_inicio, meteo_fim = conn.execute(
        """SELECT MIN(DATE(timestamp_15min)), MAX(DATE(timestamp_15min))
           FROM meteorologia_15min
           WHERE timestamp_15min IS NOT NULL"""
    ).fetchone()
    if meteo_inicio is None or meteo_fim is None:
        return None, "A tabela meteorológica não possui registros."

    inicio_disponivel = max(
        pr_ghi.INICIO_ENERGIA_PHB,
        date.fromisoformat(phb_inicio),
        date.fromisoformat(meteo_inicio),
    )
    fim_disponivel = min(
        date.fromisoformat(phb_fim),
        date.fromisoformat(meteo_fim),
    )
    if inicio_disponivel > fim_disponivel:
        return None, "Não há período temporal comum entre PHB e meteorologia."
    return (inicio_disponivel, fim_disponivel), None


def _inicio_padrao_pr_experimental(fim_disponivel, inicio_disponivel):
    primeiro_dia_mes = fim_disponivel.replace(day=1)
    ultimo_dia_mes_anterior = primeiro_dia_mes - timedelta(days=1)
    primeiro_dia_mes_anterior = ultimo_dia_mes_anterior.replace(day=1)
    return max(primeiro_dia_mes_anterior, inicio_disponivel)


def _meses_no_intervalo(inicio, fim):
    atual = inicio.replace(day=1)
    while atual <= fim:
        proximo = (
            date(atual.year + 1, 1, 1)
            if atual.month == 12
            else date(atual.year, atual.month + 1, 1)
        )
        yield max(inicio, atual), min(fim, proximo - timedelta(days=1))
        atual = proximo


def _cenarios_pr_experimental(sensor, corte, comparar):
    if comparar:
        return [
            (nome_sensor, limiar)
            for nome_sensor in ("LPPYRA02", "LPNET14")
            for limiar in (20.0, 50.0)
        ]
    return [(sensor, corte)]


def _resultados_pr_experimental(
    conn, inicio, fim, escala, cenarios, potencia_instalada_kwp
):
    resumos = []
    series = []
    for sensor, corte in cenarios:
        resumo = pr_ghi.calcular_pr_ghi_periodo(
            conn, inicio, fim, sensor, corte, potencia_instalada_kwp
        )
        resumo["serie"] = f"{sensor} > {corte:.0f} W/m²"
        resumos.append(resumo)

        if escala == "Diário":
            serie = pr_ghi.calcular_pr_ghi_diario(
                conn, inicio, fim, sensor, corte, potencia_instalada_kwp
            )
        elif escala == "Mensal":
            partes = [
                pr_ghi.calcular_pr_ghi_periodo(
                    conn, inicio_mes, fim_mes, sensor, corte, potencia_instalada_kwp
                )
                for inicio_mes, fim_mes in _meses_no_intervalo(inicio, fim)
            ]
            serie = pd.concat(partes, ignore_index=True)
        else:
            serie = resumo.copy()
        serie["serie"] = f"{sensor} > {corte:.0f} W/m²"
        series.append(serie)

    return (
        pd.concat(resumos, ignore_index=True),
        pd.concat(series, ignore_index=True),
    )


def _formatar_numero_pr(valor, casas=1, sufixo=""):
    if valor is None or pd.isna(valor):
        return "—"
    formatado = f"{valor:,.{casas}f}".translate(
        str.maketrans({",": ".", ".": ","})
    )
    return f"{formatado}{sufixo}"


def _texto_status_pr(status):
    return {
        pr_ghi.STATUS_VALIDO: "Válido segundo critérios experimentais",
        pr_ghi.STATUS_PARCIAL: "Parcial segundo critérios experimentais",
        pr_ghi.STATUS_INDISPONIVEL: "Indisponível para o período",
    }.get(status, status)


_ROTULOS_FLAGS_PR = {
    "usa_ghi": "Usa irradiância global, não POA.",
    "nao_usa_poa": "O plano dos módulos ainda não foi modelado.",
    "potencia_instalada_nao_confirmada": "Potência DC provisória, sem confirmação documental.",
    "sensor_nao_validado_metrologicamente": "Sensor ainda não validado metrologicamente.",
    "cobertura_observada_proxy": "Cobertura calculada sobre irradiância observada.",
    "intervalos_ausentes": "Existem slots civis sem registro PHB ou meteorológico.",
    "energia_divergente_excluida": "Registros PHB sinalizados foram removidos.",
    "timestamps_duplicados_excluidos": "Timestamps PHB duplicados foram excluídos.",
    "timestamps_fora_grade_excluidos": "Registros fora da grade civil não foram pareados.",
    "sem_intervalos_solares_observados": "Não houve irradiância observada acima do corte.",
    "pr_acima_de_100_pct": "Resultado acima de 100%; investigar unidade, sensor, potência ou sincronização.",
}


def _figura_serie_pr_experimental(resultados, coluna, titulo, cobertura=False):
    figura = go.Figure()
    dados = resultados.copy()
    dados["_data_grafico"] = pd.to_datetime(dados["inicio"])
    dados["_valor_grafico"] = pd.to_numeric(dados[coluna], errors="coerce")

    for nome_serie, grupo in dados.groupby("serie", sort=False):
        figura.add_trace(go.Scatter(
            x=grupo["_data_grafico"],
            y=grupo["_valor_grafico"],
            mode="lines",
            name=nome_serie,
            connectgaps=False,
            hovertemplate="%{x|%d/%m/%Y}<br>%{y:.2f}<extra>%{fullData.name}</extra>",
        ))

    cores_status = {
        pr_ghi.STATUS_VALIDO: "#2e8b57",
        pr_ghi.STATUS_PARCIAL: "#e6a700",
        pr_ghi.STATUS_INDISPONIVEL: "#777777",
    }
    for status, cor in cores_status.items():
        pontos = dados[
            (dados["status"] == status) & dados["_valor_grafico"].notna()
        ]
        if pontos.empty:
            continue
        figura.add_trace(go.Scatter(
            x=pontos["_data_grafico"],
            y=pontos["_valor_grafico"],
            mode="markers",
            marker={"color": cor, "size": 8},
            name=_texto_status_pr(status),
            customdata=pontos[["serie"]].to_numpy(),
            hovertemplate=(
                "%{x|%d/%m/%Y}<br>%{y:.2f}<br>%{customdata[0]}"
                "<extra>" + _texto_status_pr(status) + "</extra>"
            ),
        ))

    if cobertura:
        for limite in (80, 95):
            figura.add_hline(
                y=limite,
                line_dash="dash",
                annotation_text=f"{limite}% — limite experimental",
            )
    figura.update_layout(
        title=titulo,
        xaxis_title="Data",
        yaxis_title=(
            "Cobertura observada (%)"
            if cobertura
            else "PR experimental (%)"
        ),
        height=400,
    )
    return figura


def _exibir_flags_pr(resultados):
    flags = sorted({
        flag
        for lista in resultados["flags"]
        for flag in lista
    })
    with st.expander("Limitações e flags do resultado"):
        for flag in flags:
            texto = _ROTULOS_FLAGS_PR.get(flag, "Flag de qualidade.")
            st.write(f"- `{flag}` — {texto}")


def _exibir_resultados_pr(summary, series, escala, inicio, fim):
    st.subheader("Resultados experimentais")
    if len(summary) == 1:
        resultado = summary.iloc[0]
        linha_1 = st.columns(4)
        linha_1[0].metric(
            "PR experimental",
            _formatar_numero_pr(resultado["pr_experimental_pct"], 2, "%"),
        )
        linha_1[1].metric(
            "Energia AC pareada",
            _formatar_numero_pr(resultado["energia_ac_kwh"], 1, " kWh"),
        )
        linha_1[2].metric(
            "GHI acumulada",
            _formatar_numero_pr(resultado["irradiacao_ghi_kwh_m2"], 3, " kWh/m²"),
        )
        linha_1[3].metric(
            "Cobertura observada",
            _formatar_numero_pr(resultado["cobertura_observada_pct"], 2, "%"),
        )
        linha_2 = st.columns(4)
        linha_2[0].metric("Intervalos pareados", int(resultado["intervalos_pareados_validos"]))
        linha_2[1].metric("Slots civis ausentes", int(resultado["slots_civis_ausentes"]))
        linha_2[2].metric(
            "Cobertura civil (não solar)",
            _formatar_numero_pr(resultado["cobertura_civil_pct"], 3, "%"),
        )
        linha_2[3].metric("Status", _texto_status_pr(resultado["status"]))
        if resultado["status"] == pr_ghi.STATUS_VALIDO:
            st.success(_texto_status_pr(resultado["status"]))
        elif resultado["status"] == pr_ghi.STATUS_PARCIAL:
            st.warning(_texto_status_pr(resultado["status"]))
        else:
            st.info(_texto_status_pr(resultado["status"]))
    else:
        colunas = st.columns(len(summary))
        for coluna, (_, resultado) in zip(colunas, summary.iterrows()):
            coluna.metric(
                resultado["serie"],
                _formatar_numero_pr(resultado["pr_experimental_pct"], 2, "%"),
            )
            coluna.caption(_texto_status_pr(resultado["status"]))
        st.caption(
            "Os cenários são independentes; esta comparação não escolhe sensor "
            "ou corte vencedor."
        )

    st.caption(
        "A cobertura civil considera todos os 96 slots do dia, inclusive o "
        "período noturno. Não representa cobertura solar."
    )
    st.caption(
        "Comparação com o indicador legado: as fontes e metodologias são "
        "diferentes e não são diretamente intercambiáveis."
    )

    if escala != "Período completo":
        st.plotly_chart(
            _figura_serie_pr_experimental(
                series,
                "pr_experimental_pct",
                "Série do PR experimental — lacunas indisponíveis permanecem abertas",
            ),
            width="stretch",
        )
        st.plotly_chart(
            _figura_serie_pr_experimental(
                series,
                "cobertura_observada_pct",
                "Cobertura observada — limites experimentais",
                cobertura=True,
            ),
            width="stretch",
        )

    st.subheader("Tabela técnica")
    colunas_tabela = [
        "serie",
        "inicio",
        "fim",
        "metodo",
        "sensor",
        "corte_irradiancia_w_m2",
        "potencia_instalada_kwp",
        "potencia_instalada_status",
        "energia_ac_kwh",
        "irradiacao_ghi_kwh_m2",
        "pr_experimental",
        "pr_experimental_pct",
        "intervalos_civis_esperados",
        "intervalos_phb_validos",
        "intervalos_meteorologicos_validos",
        "cobertura_observada_pct",
        "cobertura_civil_pct",
        "intervalos_pareados_validos",
        "intervalos_solares_observados",
        "registros_energia_divergente_excluidos",
        "registros_phb_duplicados_excluidos",
        "registros_fora_grade_excluidos",
        "slots_phb_ausentes",
        "slots_meteorologicos_ausentes",
        "slots_civis_ausentes",
        "dias_validos",
        "dias_parciais",
        "dias_indisponiveis",
        "status",
        "flags",
    ]
    colunas_tabela = [coluna for coluna in colunas_tabela if coluna in series.columns]
    tabela = series[colunas_tabela].copy()
    tabela["inicio"] = pd.to_datetime(tabela["inicio"]).dt.strftime("%d/%m/%Y")
    tabela["fim"] = pd.to_datetime(tabela["fim"]).dt.strftime("%d/%m/%Y")
    tabela["flags"] = tabela["flags"].map(lambda valores: "; ".join(valores))
    tabela = tabela.rename(columns={
        "serie": "Cenário",
        "inicio": "Início",
        "fim": "Fim (exclusivo)",
        "metodo": "Método",
        "sensor": "Sensor",
        "corte_irradiancia_w_m2": "Corte (W/m²)",
        "potencia_instalada_kwp": "Potência (kWp)",
        "potencia_instalada_status": "Status da potência",
        "energia_ac_kwh": "Energia AC (kWh)",
        "irradiacao_ghi_kwh_m2": "GHI (kWh/m²)",
        "pr_experimental": "PR experimental (fração)",
        "pr_experimental_pct": "PR experimental (%)",
        "intervalos_civis_esperados": "Intervalos civis esperados",
        "intervalos_phb_validos": "Intervalos PHB válidos",
        "intervalos_meteorologicos_validos": "Intervalos meteorológicos válidos",
        "cobertura_observada_pct": "Cobertura observada (%)",
        "cobertura_civil_pct": "Cobertura civil (%)",
        "intervalos_pareados_validos": "Intervalos pareados",
        "intervalos_solares_observados": "Intervalos solares observados",
        "registros_energia_divergente_excluidos": "PHB divergentes excluídos",
        "registros_phb_duplicados_excluidos": "PHB duplicados excluídos",
        "registros_fora_grade_excluidos": "Registros fora da grade excluídos",
        "slots_phb_ausentes": "Slots PHB ausentes",
        "slots_meteorologicos_ausentes": "Slots meteorológicos ausentes",
        "slots_civis_ausentes": "Slots civis ausentes",
        "dias_validos": "Dias válidos",
        "dias_parciais": "Dias parciais",
        "dias_indisponiveis": "Dias indisponíveis",
        "status": "Status",
        "flags": "Flags",
    })
    st.dataframe(
        tabela,
        width="stretch",
        hide_index=True,
        column_config={
            "Corte (W/m²)": st.column_config.NumberColumn(format="%.0f"),
            "Potência (kWp)": st.column_config.NumberColumn(format="%.2f kWp"),
            "Energia AC (kWh)": st.column_config.NumberColumn(format="%.1f kWh"),
            "GHI (kWh/m²)": st.column_config.NumberColumn(format="%.3f kWh/m²"),
            "PR experimental (fração)": st.column_config.NumberColumn(format="%.4f"),
            "PR experimental (%)": st.column_config.NumberColumn(format="%.2f%%"),
            "Cobertura observada (%)": st.column_config.NumberColumn(format="%.2f%%"),
            "Cobertura civil (%)": st.column_config.NumberColumn(format="%.3f%%"),
        },
    )

    csv_resultados = series.copy()
    csv_resultados["flags"] = csv_resultados["flags"].map(lambda valores: ";".join(valores))
    st.download_button(
        "Baixar resultados experimentais em CSV",
        data=csv_resultados.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"pr_ghi_experimental_{inicio.isoformat()}_{fim.isoformat()}.csv",
        mime="text/csv",
        key="pr_ghi_download",
    )
    _exibir_flags_pr(series)


def _renderizar_pagina_pr_experimental():
    st.title("PR experimental com GHI")
    st.warning(
        "Indicador experimental baseado em GHI, não em irradiância no plano "
        "dos módulos (POA). A potência instalada, o sensor de referência e a "
        "geometria do arranjo ainda não foram confirmados documentalmente. "
        "Este resultado não substitui o Performance Ratio legado e não deve "
        "ser interpretado como PR oficial."
    )
    st.caption(
        "Método: PR_GHI_experimental_v1 · Energia: PHB medida · "
        "Pareamento: timestamp local exato · Período disponível: 20/05/2025 em diante"
    )

    caminho_relatorios = os.environ.get(RELATORIOS_DB_ENV, banco.DB_PATH)
    try:
        conn = _conectar_banco_relatorios(caminho_relatorios)
    except (FileNotFoundError, sqlite3.Error) as erro:
        st.info(f"PR experimental indisponível: não foi possível abrir o banco selecionado. {erro}")
        return

    try:
        conn.execute("PRAGMA query_only=ON")
        periodo_disponivel, mensagem = _disponibilidade_pr_experimental(conn)
        if mensagem:
            st.info(f"PR experimental indisponível: {mensagem}")
            return

        inicio_disponivel, fim_disponivel = periodo_disponivel
        st.caption(
            "Dados comuns disponíveis: "
            f"{inicio_disponivel.strftime('%d/%m/%Y')} a "
            f"{fim_disponivel.strftime('%d/%m/%Y')}."
        )
        padrao_inicio = _inicio_padrao_pr_experimental(
            fim_disponivel, inicio_disponivel
        )
        filtros = st.columns(4)
        inicio = filtros[0].date_input(
            "Data inicial",
            value=padrao_inicio,
            min_value=inicio_disponivel,
            max_value=fim_disponivel,
            key="pr_ghi_data_inicial",
        )
        fim = filtros[1].date_input(
            "Data final",
            value=fim_disponivel,
            min_value=inicio_disponivel,
            max_value=fim_disponivel,
            key="pr_ghi_data_final",
        )
        sensor = filtros[2].selectbox(
            "Sensor de irradiância",
            options=["LPPYRA02", "LPNET14"],
            key="pr_ghi_sensor",
        )
        corte = filtros[3].radio(
            "Corte de irradiância",
            options=[20.0, 50.0],
            format_func=lambda valor: f"> {valor:.0f} W/m²",
            key="pr_ghi_corte",
        )
        st.caption(
            "20 W/m² é o corte experimental principal; 50 W/m² é usado para "
            "análise de sensibilidade."
        )
        col_potencia, col_escala, col_comparar = st.columns([1.3, 1, 1.4])
        potencia = col_potencia.number_input(
            "Potência DC instalada utilizada no cálculo (kWp)",
            min_value=0.01,
            max_value=1000.0,
            value=140.0,
            step=0.25,
            format="%.2f",
            key="pr_ghi_potencia",
        )
        col_potencia.caption("Valor provisório, ainda sem confirmação documental definitiva.")
        escala = col_escala.radio(
            "Escala temporal",
            options=["Diário", "Mensal", "Período completo"],
            key="pr_ghi_escala",
        )
        comparar = col_comparar.checkbox(
            "Comparar os dois sensores e os dois cortes",
            value=False,
            key="pr_ghi_comparar",
        )

        if inicio > fim:
            st.error("A data inicial deve ser anterior ou igual à data final.")
            return

        cenarios = _cenarios_pr_experimental(sensor, corte, comparar)
        try:
            summary, series = _resultados_pr_experimental(
                conn, inicio, fim, escala, cenarios, potencia
            )
        except (ValueError, sqlite3.Error) as erro:
            st.error(f"Não foi possível calcular o PR experimental: {erro}")
            return

        if not summary["intervalos_pareados_validos"].any():
            if summary["registros_energia_divergente_excluidos"].sum():
                st.info(
                    "Os registros PHB do período foram excluídos pelas regras "
                    "de qualidade; não há intervalos pareados para calcular o PR."
                )
            else:
                st.info(
                    "Não há intervalos PHB e meteorológicos pareados para este período."
                )

        _exibir_resultados_pr(summary, series, escala, inicio, fim)
    except sqlite3.Error as erro:
        st.info(f"PR experimental indisponível: falha ao consultar o banco selecionado. {erro}")
    finally:
        conn.close()


@st.cache_data(ttl=300)
def carregar_resumo_phb_pagina(caminho):
    conn = _conectar_banco_relatorios(caminho)
    try:
        return consultas.datas_phb(conn), consultas.resumo_phb(conn)
    finally:
        conn.close()


@st.cache_data(ttl=300)
def carregar_resumo_historicos(caminho):
    conn = _conectar_banco_relatorios(caminho)
    try:
        return consultas.resumo_phb(conn), consultas.resumo_kstar(conn)
    finally:
        conn.close()


@st.cache_data(ttl=300)
def carregar_phb_pagina(caminho, inicio, fim):
    conn = _conectar_banco_relatorios(caminho)
    try:
        return consultas.phb_periodo(conn, inicio, fim)
    finally:
        conn.close()


@st.cache_data(ttl=300)
def carregar_resumo_kstar_pagina(caminho):
    conn = _conectar_banco_relatorios(caminho)
    try:
        return consultas.datas_kstar(conn), consultas.resumo_kstar(conn)
    finally:
        conn.close()


@st.cache_data(ttl=300)
def carregar_kstar_pagina(caminho, inicio, fim):
    conn = _conectar_banco_relatorios(caminho)
    try:
        return consultas.kstar_periodo(conn, inicio, fim)
    finally:
        conn.close()


@st.cache_data(ttl=300)
def carregar_resumo_meteorologia_dashboard():
    with banco.conectar() as conn:
        return consultas.resumo_meteorologia(conn), consultas.datas_meteorologia(conn)


@st.cache_data(ttl=300)
def carregar_meteorologia_agregada_dashboard(variavel, modo, inicio, fim):
    with banco.conectar() as conn:
        return consultas.meteorologia_agregada(conn, variavel, modo, inicio, fim)


@st.cache_data(ttl=300)
def carregar_resumo_variavel_meteorologica_dashboard(coluna):
    with banco.conectar() as conn:
        return consultas.resumo_variavel_meteorologica(conn, coluna)


@st.cache_data(ttl=300)
def carregar_resumo_lacunas_meteorologia_dashboard():
    with banco.conectar() as conn:
        return consultas.resumo_lacunas_meteorologia(conn)


@st.cache_data(ttl=300)
def carregar_lacunas_meteorologia_dashboard():
    with banco.conectar() as conn:
        return consultas.lacunas_meteorologia(conn)


@st.cache_data(ttl=300)
def carregar_resumo_ingestao_meteorologia_dashboard():
    with banco.conectar() as conn:
        return consultas.resumo_ingestao_meteorologia(conn)


@st.cache_data(ttl=300)
def carregar_ingestao_meteorologia_dashboard(limite=50):
    with banco.conectar() as conn:
        return consultas.ingestao_meteorologia_periodo(conn, limite=limite)


@st.cache_data(ttl=300)
def carregar_dados_alarmes_dashboard():
    with banco.conectar() as conn:
        return (
            consultas.resumo_alarmes(conn),
            consultas.alarmes_por_origem(conn),
            consultas.alarmes_por_severidade(conn),
        )


@st.cache_data(ttl=300)
def carregar_alarmes_periodo_dashboard(inicio, fim):
    with banco.conectar() as conn:
        return consultas.alarmes_periodo(conn, inicio, fim)


def _formatar_data_ingestao(valor, incluir_hora=False):
    if not valor:
        return "?"
    try:
        data_hora = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        formato = "%d/%m/%Y %H:%M" if incluir_hora else "%d/%m/%Y"
        return data_hora.strftime(formato)
    except ValueError:
        return str(valor)



FUSO_LOCAL_ALARMES = ZoneInfo("America/Sao_Paulo")


def _timestamp_alarme_local(valor):
    if not valor:
        return "—"
    timestamp = datetime.fromisoformat(str(valor))
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(FUSO_LOCAL_ALARMES).strftime("%Y-%m-%d %H:%M:%S")


def _data_local_para_utc(data, fim_do_dia=False):
    horario = time(23, 59, 59) if fim_do_dia else time.min
    instante_local = datetime.combine(data, horario, tzinfo=FUSO_LOCAL_ALARMES)
    return instante_local.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _data_evento_local(valor):
    if not valor:
        return None
    timestamp = datetime.fromisoformat(str(valor))
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(FUSO_LOCAL_ALARMES).date()


def _formatar_numero_meteorologico(valor):
    if valor is None:
        return "—"
    return f"{valor:,.2f}".translate(str.maketrans({",": ".", ".": ","}))



def _formatar_duracao_minutos(minutos):
    dias, resto = divmod(int(minutos), 1440)
    horas, minutos = divmod(resto, 60)
    partes = []
    if dias:
        partes.append(f"{dias} d")
    if horas:
        partes.append(f"{horas} h")
    if minutos or not partes:
        partes.append(f"{minutos} min")
    return " ".join(partes)

# ------------------------------------------------------------------
# Navegacao

pagina = st.sidebar.radio(
    "Seção",
    [
        "Visão geral",
        "Geração da usina",
        "Comparação entre inversores",
        "Histórico 2020–2026",
        "Qualidade dos dados",
        "PR Experimental",
        "Meteorologia × Geração",
        "Meteorologia",
        "Alertas e diagnóstico",
        "Histórico PHB",
        "Histórico KSTAR",
        "Histórico de Alarmes",
    ],
)

if pagina not in ("Meteorologia", "Histórico de Alarmes", "PR Experimental"):
    try:
        dados = carregar_dados()
    except banco.BancoNaoEncontrado as erro:
        st.error(str(erro))
        st.stop()

    if not dados["datas"]:
        st.warning("O banco existe mas está vazio (nenhum dia em leitura_15min). "
                   "Rode o pipeline (pipeline/integra_usina_meteorologia.py) e depois "
                   "pipeline/carrega_banco.py antes de usar o dashboard.")
        st.stop()



st.sidebar.markdown("---")
st.sidebar.caption(
    "Usina FV de 119 kW AC / 140 kWp — IFES Campus Serra. "
    "Dados de 2 dias de exemplo (22/09/2025 e 22/09/2026); mais dias entram "
    "automaticamente assim que novos relatórios forem processados pelo "
    "pipeline."
)


# ------------------------------------------------------------------
# 1. Visão geral
# ------------------------------------------------------------------

if pagina == "Visão geral":
    st.title("Visão geral — Usina Fotovoltaica IFES Campus Serra")

    cobertura = dados["cobertura"]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Dias na base", len(dados["datas"]))
    col2.metric("Registros de 15min", cobertura["total_registros_15min"])
    col3.metric("Com meteorologia", f'{cobertura["pct_meteorologia"]}%')
    col4.metric("Com os 4 inversores", f'{cobertura["pct_4_inversores"]}%')

    if cobertura["timestamps_duplicados"] > 0:
        st.error(f'{cobertura["timestamps_duplicados"]} timestamp(s) duplicado(s) '
                  f'encontrados no banco — isso não deveria acontecer, verificar o pipeline.')
    else:
        st.success("Nenhum timestamp duplicado no banco (checado a cada carregamento).")

    st.subheader("Resumo por dia processado")
    st.dataframe(dados["resumo"], width="stretch")

    st.caption(
        "Esta tabela vem direto da tabela `resumo_diario`, gerada pelo pipeline de integração "
        "(um registro por dia processado pelo pipeline)."
    )


# ------------------------------------------------------------------
    st.divider()
    st.subheader("Históricos carregados")
    caminho_relatorios = os.environ.get(RELATORIOS_DB_ENV, banco.DB_PATH)
    try:
        resumo_phb_hist, resumo_kstar_hist = carregar_resumo_historicos(caminho_relatorios)
    except (FileNotFoundError, sqlite3.Error) as erro:
        st.info(f"Não foi possível consultar os históricos PHB/KSTAR: {erro}")
    else:
        st.markdown("**PHB**")
        phb_cols = st.columns(3)
        phb_cols[0].metric("Primeira data", resumo_phb_hist["primeira_data"] or "—")
        phb_cols[1].metric("Última data", resumo_phb_hist["ultima_data"] or "—")
        phb_cols[2].metric("Registros", f'{resumo_phb_hist["total_registros"]:,}'.replace(",", "."))

        st.markdown("**KSTAR**")
        kstar_cols = st.columns(3)
        kstar_cols[0].metric("Primeira data", resumo_kstar_hist["primeira_data"] or "—")
        kstar_cols[1].metric("Última data", resumo_kstar_hist["ultima_data"] or "—")
        kstar_cols[2].metric("Registros", f'{resumo_kstar_hist["total_registros"]:,}'.replace(",", "."))

        total_relatorios = resumo_phb_hist["total_registros"] + resumo_kstar_hist["total_registros"]
        st.metric("Total de registros dos relatórios", f"{total_relatorios:,}".replace(",", "."))


# 2. Geração da usina
# ------------------------------------------------------------------

elif pagina == "Geração da usina":
    st.title("Geração da usina — potência ao longo do dia")

    data_escolhida = st.selectbox("Escolha o dia", dados["datas"])
    df_dia = carregar_dia(data_escolhida)

    if df_dia.empty:
        st.warning("Não há dados de 15min para esse dia.")
    else:
        series_disponiveis = st.multiselect(
            "Séries a mostrar",
            ["Usina (potência total)"] + INVERSORES,
            default=["Usina (potência total)"] + INVERSORES,
        )

        fig = go.Figure()
        if "Usina (potência total)" in series_disponiveis:
            fig.add_trace(go.Scatter(
                x=df_dia["timestamp_15min"], y=df_dia["potencia_fv_kw"],
                name="Usina (medida)", mode="lines", line=dict(width=3, color="black"),
            ))
        for inv in INVERSORES:
            if inv in series_disponiveis:
                fig.add_trace(go.Scatter(
                    x=df_dia["timestamp_15min"], y=df_dia[inv],
                    name=inv, mode="lines", line=dict(color=CORES_INVERSORES[inv]),
                ))
        fig.update_layout(
            xaxis_title="Horário", yaxis_title="Potência (kW)",
            legend_title="Série", height=500,
        )
        st.plotly_chart(fig, width="stretch")

        st.subheader("Usina medida × soma dos inversores")
        fig2 = go.Figure()
        fig2.add_trace(go.Scatter(
            x=df_dia["timestamp_15min"], y=df_dia["potencia_fv_kw"],
            name="Usina (medida)", mode="lines",
        ))
        fig2.add_trace(go.Scatter(
            x=df_dia["timestamp_15min"], y=df_dia["potencia_inversores_soma_kw"],
            name="Soma dos 4 inversores", mode="lines", line=dict(dash="dash"),
        ))
        fig2.update_layout(xaxis_title="Horário", yaxis_title="Potência (kW)", height=400)
        st.plotly_chart(fig2, width="stretch")

        with banco.conectar() as conn:
            resumo_dia = consultas.resumo_do_dia(conn, data_escolhida)
        if resumo_dia is not None and pd.notna(resumo_dia["correlacao_usina_vs_soma_inversores"]):
            st.metric(
                "Correlação usina × soma dos inversores neste dia",
                f'{resumo_dia["correlacao_usina_vs_soma_inversores"]:.6f}',
            )
        st.caption(
            "As duas curvas quase se sobrepõem quando os 4 inversores têm dado "
            "no mesmo instante — é a validação cruzada feita no pipeline de integração."
        )


# ------------------------------------------------------------------
# 3. Comparação entre inversores
# ------------------------------------------------------------------

elif pagina == "Comparação entre inversores":
    st.title("Comparação entre inversores")

    data_escolhida = st.selectbox("Dia de referência", dados["datas"], key="cmp_dia")
    df_dia = carregar_dia(data_escolhida)

    if not df_dia.empty:
        maximos = {inv: df_dia[inv].max() for inv in INVERSORES}
        cols = st.columns(4)
        for col, inv in zip(cols, INVERSORES):
            valor = maximos[inv]
            texto = f"{valor:.2f} kW" if pd.notna(valor) else "sem dado"
            col.metric(f"Pico {inv}", texto)

        st.info(
            "⚠️ **INV03** aparece com valores bem mais baixos de geração histórica "
            "(veja a seção Histórico 2020–2026) — não é erro de leitura deste dia, "
            "é um padrão que se repete ano após ano."
        )

    st.subheader("Participação na geração anual (2026, ano em curso)")
    df_hist = dados["hist_inv"]
    if not df_hist.empty and "2026" in df_hist.columns:
        fig = px.pie(
            df_hist, names="inversor", values="2026",
            color="inversor", color_discrete_map=CORES_INVERSORES,
            title="Participação de cada inversor na geração de 2026 (parcial)",
        )
        st.plotly_chart(fig, width="stretch")
        st.caption(
            "2026 é um ano ainda em curso no momento da extração dos dados "
            "(o relatório 'estatístico ALL' cobre até a data em que foi baixado) "
            "— os valores não representam o ano fechado."
        )


# ------------------------------------------------------------------
# 4. Histórico 2020–2026
# ------------------------------------------------------------------

elif pagina == "Histórico 2020–2026":
    st.title("Histórico de geração anual (2020–2026)")

    df_long = dados["hist_inv_long"]
    if df_long.empty:
        st.warning("Sem dados de histórico anual no banco.")
    else:
        fig = px.bar(
            df_long, x="ano", y="geracao_kwh", color="inversor", barmode="group",
            color_discrete_map=CORES_INVERSORES,
            labels={"geracao_kwh": "Geração (kWh)", "ano": "Ano"},
            title="Geração anual por inversor",
        )
        st.plotly_chart(fig, width="stretch")

        st.error(
            "**INV03 — achado de diagnóstico:** geração igual a 0 kWh entre 2020 "
            "e 2024 (5 anos seguidos), voltando a gerar em 2025. A causa não foi "
            "determinada a partir dos dados analisados até aqui — fica registrado "
            "como algo a confirmar com quem opera a usina, não como falha do pipeline."
        )

        st.subheader("Tabela completa")
        st.dataframe(dados["hist_inv"], width="stretch")
        st.dataframe(dados["hist_usina"], width="stretch")


# ------------------------------------------------------------------
# 5. Qualidade dos dados
# ------------------------------------------------------------------

elif pagina == "Qualidade dos dados":
    st.title("Qualidade e cobertura dos dados")

    cobertura = dados["cobertura"]
    col1, col2, col3 = st.columns(3)
    col1.metric("Registros de 15min", cobertura["total_registros_15min"])
    col2.metric("Com meteorologia", f'{cobertura["com_meteorologia"]} ({cobertura["pct_meteorologia"]}%)')
    col3.metric("Com 4 inversores", f'{cobertura["com_4_inversores"]} ({cobertura["pct_4_inversores"]}%)')

    st.subheader("Correlação usina × soma dos inversores, por dia")
    st.dataframe(
        dados["resumo"][["data", "correlacao_usina_vs_soma_inversores",
                          "registros_com_meteorologia", "registros_15min"]],
        width="stretch",
    )

    st.subheader("Timestamps duplicados")
    if cobertura["timestamps_duplicados"] == 0:
        st.success("0 timestamps duplicados em `leitura_15min` (testado a cada carregamento do dashboard).")
    else:
        st.error(f'{cobertura["timestamps_duplicados"]} timestamps duplicados encontrados.')

    st.caption(
        "Esta página existe porque o diferencial do projeto não é só mostrar "
        "geração — é mostrar o quanto se pode confiar no dado que está sendo mostrado."
    )


# ------------------------------------------------------------------
    st.divider()
    st.subheader("Cobertura dos históricos carregados")
    caminho_relatorios = os.environ.get(RELATORIOS_DB_ENV, banco.DB_PATH)
    try:
        resumo_phb_hist, resumo_kstar_hist = carregar_resumo_historicos(caminho_relatorios)
    except (FileNotFoundError, sqlite3.Error) as erro:
        st.info(f"Não foi possível consultar a cobertura PHB/KSTAR: {erro}")
    else:
        cobertura_hist = pd.DataFrame([
            {
                "Fonte": "PHB",
                "Início": resumo_phb_hist["primeira_data"] or "—",
                "Fim": resumo_phb_hist["ultima_data"] or "—",
                "Registros": resumo_phb_hist["total_registros"],
            },
            {
                "Fonte": "KSTAR",
                "Início": resumo_kstar_hist["primeira_data"] or "—",
                "Fim": resumo_kstar_hist["ultima_data"] or "—",
                "Registros": resumo_kstar_hist["total_registros"],
            },
        ])
        st.dataframe(cobertura_hist, width="stretch", hide_index=True)
        qualidade_cols = st.columns(3)
        qualidade_cols[0].metric(
            "PHB com temperatura",
            f'{resumo_phb_hist["registros_com_temperatura"]:,}'.replace(",", "."),
        )
        qualidade_cols[1].metric("KSTAR hora corrigida", f'{resumo_kstar_hist["pct_hora_corrigida"]}%')
        qualidade_cols[2].metric("KSTAR modo inferido", f'{resumo_kstar_hist["pct_modo_inferido"]}%')


# 6. PR Experimental
# ------------------------------------------------------------------

elif pagina == "PR Experimental":
    _renderizar_pagina_pr_experimental()


# ------------------------------------------------------------------
# 7. Meteorologia × Geração
# ------------------------------------------------------------------

elif pagina == "Meteorologia × Geração":
    st.title("Meteorologia × Geração")

    data_escolhida = st.selectbox("Dia", dados["datas"], key="meteo_dia")
    df_dia = carregar_dia(data_escolhida)

    if df_dia.empty or not df_dia["meteorologia_disponivel"].any():
        st.warning(
            f"Não há dados meteorológicos integrados disponíveis para {data_escolhida}. "
            "O dashboard não calcula o Performance Ratio sem dados meteorológicos "
            "correspondentes."
        )
    else:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=df_dia["timestamp_15min"], y=df_dia["ghi_lppyra02_w_m2"],
            name="Irradiância LPPYRA02 (W/m²)", yaxis="y1",
        ))
        fig.add_trace(go.Scatter(
            x=df_dia["timestamp_15min"], y=df_dia["ghi_lpnet14_w_m2"],
            name="Irradiância LPNET14 (W/m²)", yaxis="y1",
        ))
        fig.add_trace(go.Scatter(
            x=df_dia["timestamp_15min"], y=df_dia["potencia_fv_kw"],
            name="Potência da usina (kW)", yaxis="y2", line=dict(color="black"),
        ))
        fig.update_layout(
            xaxis_title="Horário",
            yaxis=dict(title="Irradiância (W/m²)"),
            yaxis2=dict(title="Potência (kW)", overlaying="y", side="right"),
            height=500,
        )
        st.plotly_chart(fig, width="stretch")

        st.subheader("Performance Ratio (PR)")
        resultado_pr = pr.calcular_pr(df_dia)
        if resultado_pr is None:
            st.warning(
                "PR não calculado para este dia: nem todos os registros de 15min "
                "têm irradiância disponível (o cálculo exige cobertura completa "
                "pra não distorcer o resultado)."
            )
        else:
            colp1, colp2, colp3 = st.columns(3)
            colp1.metric("PR do dia", resultado_pr["pr"])
            colp2.metric("Energia gerada (kWh)", resultado_pr["energia_ac_kwh"])
            colp3.metric("Horas de sol pleno (Yr)", resultado_pr["yr_horas_sol_pleno"])
            with st.expander("Como esse PR foi calculado (fórmula e premissas)"):
                st.markdown(f"""
- **Fórmula (IEC 61724):** `PR = Yf / Yr`, onde `Yf = Energia_AC / P_nominal` e
  `Yr = Insolação (kWh/m²) / 1 kW/m²`.
- **P_nominal usado:** {resultado_pr['p_nominal_kwp_usado']} kWp (potência DC
  nominal dos módulos — não confundir com os 119 kW AC, que é o limite de
  saída dos inversores).
- **Irradiância:** média entre os dois sensores da MAWS55 (LPPYRA02 e
  LPNET14), por não ter informação de calibração de qual é mais confiável.
- **Registros usados:** {resultado_pr['registros_usados']} de 96 possíveis
  (só calculamos quando 100% dos intervalos do dia têm irradiância).
- **Limitação:** PR de 1 dia é sensível a nuvens passageiras e não substitui
  uma análise de período mais longo (mês/ano).
""")


# ------------------------------------------------------------------
# 8. Alertas e diagnóstico
# ------------------------------------------------------------------

elif pagina == "Alertas e diagnóstico":
    st.title("Alertas e diagnóstico")

    st.error(
        "**INV03 — geração zero por 5 anos.** Histórico indica geração igual "
        "a 0 kWh entre 2020 e 2024. Causa não determinada pelos dados "
        "analisados — a confirmar com os responsáveis pela operação da usina."
    )

    st.warning(
        "**INV04 — potência nominal assumida.** A análise usa 14 kW como "
        "potência nominal do INV04 (os outros três são 35 kW cada). Esse "
        "valor ainda depende de confirmação documental — a evidência a favor "
        "é que 35+35+35+14 = 119 kW, batendo exatamente com a potência AC "
        "total da usina, mas isso não é uma prova definitiva."
    )

    st.info(
        "**Cobertura meteorológica.** A base operacional da MAWS55 recebe dados "
        "diretamente do FTP e é atualizada automaticamente. A disponibilidade "
        "meteorológica nas análises integradas depende da correspondência temporal "
        "com os dados elétricos; períodos ausentes não são preenchidos artificialmente."
    )

    st.info(
        "**Strings desconectadas (INV01).** As entradas PV-2, PV-5, PV-8 e PV-11 "
        "do INV01 aparecem com corrente 0,00 A de forma consistente — interpretado "
        "como entrada sem string física conectada, não como falha."
    )

    st.info(
        "**Espaço Energia (KSTAR, 3 kWp).** O histórico de relatórios está "
        "carregado e disponível nas páginas Histórico PHB e Histórico KSTAR."
    )

    st.caption(
        "Esta página reúne achados derivados dos dados processados pelo pipeline. "
        "Os diagnósticos devem ser interpretados no contexto da fonte e do período "
        "analisado; causas operacionais exigem confirmação em campo."
    )

# ------------------------------------------------------------------
# 9. Historico PHB
# ------------------------------------------------------------------

elif pagina == "Histórico PHB":
    st.title("Histórico PHB")
    caminho_relatorios = os.environ.get(RELATORIOS_DB_ENV, banco.DB_PATH)

    try:
        datas_hist, resumo_hist = carregar_resumo_phb_pagina(caminho_relatorios)
    except (FileNotFoundError, sqlite3.Error) as erro:
        st.error(f"Nao foi possivel consultar o historico PHB: {erro}")
        st.caption(
            "O banco selecionado precisa conter as tabelas e views PHB. "
            f"Para usar outro banco, configure {RELATORIOS_DB_ENV}."
        )
    else:
        if not datas_hist:
            st.info("Ainda nao ha leituras PHB neste banco.")
        else:
            st.caption(
                f"Periodo disponivel: {datas_hist[0][:4]} a {datas_hist[-1][:4]}. "
                "Os indicadores resumem todo o historico; o filtro controla os graficos."
            )
            c1, c2, c3 = st.columns(3)
            c1.metric("Primeira data", resumo_hist["primeira_data"])
            c2.metric("Ultima data", resumo_hist["ultima_data"])
            c3.metric("Registros", f"{resumo_hist['total_registros']:,}".replace(",", "."))
            c4, c5, c6 = st.columns(3)
            c4.metric("Dias com potencia", resumo_hist["dias_com_potencia"])
            c5.metric("Dias com energia", resumo_hist["dias_com_energia"])
            c6.metric("Dias com temperatura", resumo_hist["dias_com_temperatura"])

            inicio_disp = date.fromisoformat(datas_hist[0])
            fim_disp = date.fromisoformat(datas_hist[-1])
            periodo = st.date_input(
                "Periodo local dos graficos",
                value=(inicio_disp, fim_disp),
                min_value=inicio_disp,
                max_value=fim_disp,
                key="historico_phb_periodo",
            )
            if not isinstance(periodo, (tuple, list)) or len(periodo) != 2:
                st.info("Selecione as datas inicial e final para exibir os graficos.")
            else:
                inicio, fim = (valor.isoformat() for valor in periodo)
                try:
                    df_hist = carregar_phb_pagina(caminho_relatorios, inicio, fim)
                except (FileNotFoundError, sqlite3.Error) as erro:
                    st.error(f"Falha ao carregar o periodo PHB: {erro}")
                else:
                    if df_hist.empty:
                        st.info("Nao ha registros PHB no intervalo selecionado.")
                    else:
                        st.caption(f"{len(df_hist):,} leituras no intervalo.".replace(",", "."))
                        graficos = [
                            ("potencia_w", "Potencia (W)"),
                            ("energia_intervalo_kwh", "Energia do intervalo (kWh)"),
                            ("temperatura_c", "Temperatura (C)"),
                            ("inversores_ativos", "Inversores ativos"),
                        ]
                        for pos in range(0, len(graficos), 2):
                            colunas = st.columns(2)
                            for coluna, (campo, rotulo) in zip(colunas, graficos[pos:pos + 2]):
                                if df_hist[campo].notna().any():
                                    figura = px.line(
                                        df_hist, x="ts_local", y=campo, title=rotulo,
                                        labels={"ts_local": "Data/hora local", campo: rotulo},
                                    )
                                    coluna.plotly_chart(figura, width="stretch")
                                else:
                                    coluna.info(f"Sem valores de {rotulo.lower()} neste intervalo.")


# ------------------------------------------------------------------
# 10. Historico KSTAR
# ------------------------------------------------------------------

elif pagina == "Histórico KSTAR":
    st.title("Histórico KSTAR")
    caminho_relatorios = os.environ.get(RELATORIOS_DB_ENV, banco.DB_PATH)

    try:
        datas_hist, resumo_hist = carregar_resumo_kstar_pagina(caminho_relatorios)
    except (FileNotFoundError, sqlite3.Error) as erro:
        st.error(f"Nao foi possivel consultar o historico KSTAR: {erro}")
        st.caption(
            "O banco selecionado precisa conter as tabelas e views KSTAR. "
            f"Para usar outro banco, configure {RELATORIOS_DB_ENV}."
        )
    else:
        if not datas_hist:
            st.info("Ainda nao ha leituras KSTAR neste banco.")
        else:
            st.caption(
                f"Periodo disponivel: {datas_hist[0][:4]} a {datas_hist[-1][:4]}. "
                "Os indicadores resumem todo o historico; o filtro controla os graficos."
            )
            c1, c2, c3 = st.columns(3)
            c1.metric("Primeira data", resumo_hist["primeira_data"])
            c2.metric("Ultima data", resumo_hist["ultima_data"])
            c3.metric("Registros", f"{resumo_hist['total_registros']:,}".replace(",", "."))
            c4, c5 = st.columns(2)
            c4.metric("Horario corrigido", f"{resumo_hist['pct_hora_corrigida']}%")
            c5.metric("Modo inferido", f"{resumo_hist['pct_modo_inferido']}%")

            inicio_disp = date.fromisoformat(datas_hist[0])
            fim_disp = date.fromisoformat(datas_hist[-1])
            periodo = st.date_input(
                "Periodo local dos graficos",
                value=(inicio_disp, fim_disp),
                min_value=inicio_disp,
                max_value=fim_disp,
                key="historico_kstar_periodo",
            )
            if not isinstance(periodo, (tuple, list)) or len(periodo) != 2:
                st.info("Selecione as datas inicial e final para exibir os graficos.")
            else:
                inicio, fim = (valor.isoformat() for valor in periodo)
                try:
                    df_hist = carregar_kstar_pagina(caminho_relatorios, inicio, fim)
                except (FileNotFoundError, sqlite3.Error) as erro:
                    st.error(f"Falha ao carregar o periodo KSTAR: {erro}")
                else:
                    if df_hist.empty:
                        st.info("Nao ha registros KSTAR no intervalo selecionado.")
                    else:
                        st.caption(f"{len(df_hist):,} leituras no intervalo.".replace(",", "."))
                        figura = px.line(
                            df_hist,
                            x="ts_local",
                            y=["potencia_w", "pv1_w", "pv2_w", "pv3_w"],
                            title="Potencia total e canais PV",
                            labels={
                                "ts_local": "Data/hora local",
                                "value": "Potencia (W)",
                                "variable": "Serie",
                            },
                        )
                        st.plotly_chart(figura, width="stretch")

# ------------------------------------------------------------------
# 11. Meteorologia independente
# ------------------------------------------------------------------

elif pagina == "Meteorologia":
    st.title("Meteorologia")
    try:
        resumo_meteo, datas_meteo = carregar_resumo_meteorologia_dashboard()
        resumo_lacunas = carregar_resumo_lacunas_meteorologia_dashboard()
    except (banco.BancoNaoEncontrado, sqlite3.Error) as erro:
        st.error(f"Não foi possível consultar meteorologia_15min: {erro}")
    else:
        indicadores = st.columns(5)
        primeira_data = (
            date.fromisoformat(resumo_meteo["primeira_data"]).strftime("%d/%m/%Y")
            if resumo_meteo["primeira_data"] else "—"
        )
        ultima_data = (
            date.fromisoformat(resumo_meteo["ultima_data"]).strftime("%d/%m/%Y")
            if resumo_meteo["ultima_data"] else "—"
        )
        indicadores[0].metric("Primeiro registro", primeira_data)
        indicadores[1].metric("Último registro", ultima_data)
        indicadores[2].metric("Registros", f'{resumo_meteo["total_registros"]:,}'.replace(",", "."))
        indicadores[3].metric("Dias", resumo_meteo["total_dias"])
        indicadores[4].metric(
            "Maior lacuna",
            _formatar_duracao_minutos(resumo_lacunas["maior_lacuna_min"]),
        )
        indicadores_lacunas = st.columns(2)
        indicadores_lacunas[0].metric(
            "Quantidade de lacunas", resumo_lacunas["quantidade_lacunas"]
        )
        indicadores_lacunas[1].metric(
            "Registros ausentes", resumo_lacunas["total_registros_ausentes"]
        )

        if not datas_meteo:
            st.info("A tabela meteorologia_15min ainda nao tem registros.")
        else:
            st.subheader("10 maiores lacunas")
            df_lacunas = carregar_lacunas_meteorologia_dashboard()
            if df_lacunas.empty:
                st.info("Nenhuma lacuna de 15 minutos foi encontrada.")
            else:
                df_lacunas_top = (
                    df_lacunas.sort_values(
                        ["minutos_ausentes", "registros_ausentes"], ascending=False
                    )
                    .head(10)
                    .rename(columns={
                        "inicio": "Início",
                        "fim": "Fim",
                        "minutos_ausentes": "Minutos ausentes",
                        "registros_ausentes": "Registros ausentes",
                    })
                )
                st.dataframe(df_lacunas_top, width="stretch", hide_index=True)

            data_minima = date.fromisoformat(datas_meteo[0])
            data_maxima = date.fromisoformat(datas_meteo[-1])
            variaveis = catalogo.variaveis_da_tabela_meteorologia()
            opcoes_variaveis = {
                f"{variavel.descricao} ({variavel.unidade}) — {variavel.coluna}": variavel.coluna
                for variavel in variaveis
            }
            filtros = st.columns([1, 1, 3])
            data_inicio = filtros[0].date_input(
                "Data inicial", value=data_minima, min_value=data_minima, max_value=data_maxima,
                key="meteorologia_data_inicio",
            )
            data_fim = filtros[1].date_input(
                "Data final", value=data_maxima, min_value=data_minima, max_value=data_maxima,
                key="meteorologia_data_fim",
            )
            rotulo_variavel = filtros[2].selectbox(
                "Variável meteorológica", list(opcoes_variaveis), key="meteorologia_variavel"
            )
            coluna = opcoes_variaveis[rotulo_variavel]
            periodo_visualizacao = st.radio(
                "Escala temporal",
                ["Dia", "Mês", "Ano", "Todos"],
                horizontal=True,
                key="meteorologia_escala_temporal",
            )
            metadados_variavel = next(v for v in variaveis if v.coluna == coluna)
            if coluna in catalogo.VARIAVEIS_ACUMULATIVAS:
                nome_variavel = f"{metadados_variavel.grupo} acumulada"
            else:
                nome_variavel = metadados_variavel.descricao.split(" (", 1)[0]

            st.subheader("Estatísticas da variável")
            st.caption("Estatísticas calculadas sobre todos os registros meteorológicos; o período filtra o gráfico.")
            try:
                estatisticas = carregar_resumo_variavel_meteorologica_dashboard(coluna)
            except sqlite3.Error as erro:
                st.error(f"Falha ao calcular estatísticas em meteorologia_15min: {erro}")
            else:
                estatisticas_1 = st.columns(4)
                estatisticas_1[0].metric("Mínimo", _formatar_numero_meteorologico(estatisticas["minimo"]))
                estatisticas_1[1].metric("Máximo", _formatar_numero_meteorologico(estatisticas["maximo"]))
                estatisticas_1[2].metric("Média", _formatar_numero_meteorologico(estatisticas["media"]))
                estatisticas_1[3].metric("Mediana", _formatar_numero_meteorologico(estatisticas["mediana"]))
                estatisticas_2 = st.columns(3)
                estatisticas_2[0].metric("Válidos", f'{estatisticas["nao_nulos"]:,}'.replace(",", "."))
                estatisticas_2[1].metric("Nulos", f'{estatisticas["nulos"]:,}'.replace(",", "."))
                percentual = f'{estatisticas["percentual_valido"]:.1f}'.replace(".", ",")
                estatisticas_2[2].metric("Percentual válido", f"{percentual}%")

            if data_inicio > data_fim:
                st.warning("A data inicial deve ser anterior ou igual à data final.")
            else:
                try:
                    df_meteo = carregar_meteorologia_agregada_dashboard(
                        coluna,
                        periodo_visualizacao,
                        data_inicio.isoformat(),
                        data_fim.isoformat(),
                    )
                except sqlite3.Error as erro:
                    st.error(f"Falha ao carregar meteorologia_15min: {erro}")
                else:
                    df_grafico = df_meteo[["timestamp_15min", coluna]].dropna(subset=[coluna])
                    if df_grafico.empty:
                        st.info("Não há valores válidos desta variável no intervalo selecionado.")
                    else:
                        figura = px.line(
                            df_grafico,
                            x="timestamp_15min",
                            y=coluna,
                            title=f"{nome_variavel} — {periodo_visualizacao}",
                            labels={
                                "timestamp_15min": "Data/hora",
                                coluna: nome_variavel,
                            },
                        )
                        st.caption(
                            f"{len(df_grafico):,} pontos na escala {periodo_visualizacao}.".replace(",", ".")
                        )
                        st.plotly_chart(figura, width="stretch")

        st.divider()
        st.subheader("Diário de ingestão")
        try:
            resumo_ingestao = carregar_resumo_ingestao_meteorologia_dashboard()
            eventos_ingestao = carregar_ingestao_meteorologia_dashboard(limite=50)
        except sqlite3.Error as erro:
            st.error(f"Falha ao consultar o diário de ingestão: {erro}")
        else:
            if resumo_ingestao["ultima_aquisicao"] is None:
                st.info("Nenhum registro de ingestão encontrado.")
            indicadores_ingestao = st.columns(4)
            indicadores_ingestao[0].metric(
                "Última aquisição",
                _formatar_data_ingestao(resumo_ingestao["ultima_aquisicao"], incluir_hora=True),
            )
            indicadores_ingestao[1].metric("Arquivos OK", resumo_ingestao["arquivos_ok"])
            indicadores_ingestao[2].metric("Arquivos com erro", resumo_ingestao["arquivos_erro"])
            primeiro_registro = _formatar_data_ingestao(resumo_ingestao["primeiro_registro"])
            ultimo_registro = _formatar_data_ingestao(resumo_ingestao["ultimo_registro"])
            indicadores_ingestao[3].metric(
                "Período coberto",
                f"{primeiro_registro} → {ultimo_registro}"
                if primeiro_registro != "—" or ultimo_registro != "—" else "—",
            )
            if not eventos_ingestao.empty:
                eventos_visiveis = eventos_ingestao.rename(columns={
                    "data_hora": "Data/Hora",
                    "arquivo": "Arquivo",
                    "status": "Status",
                    "mensagem": "Mensagem",
                }).copy()
                eventos_visiveis["Data/Hora"] = eventos_visiveis["Data/Hora"].map(
                    lambda valor: _formatar_data_ingestao(valor, incluir_hora=True)
                )
                st.dataframe(eventos_visiveis, width="stretch", hide_index=True)

# ------------------------------------------------------------------
# 12. Histórico de Alarmes
# ------------------------------------------------------------------

elif pagina == "Histórico de Alarmes":
    st.title("Histórico de Alarmes")
    try:
        resumo_alarm, por_origem, por_severidade = carregar_dados_alarmes_dashboard()
    except (banco.BancoNaoEncontrado, sqlite3.Error) as erro:
        st.error(f"Não foi possível consultar historico_alarmes: {erro}")
    else:
        metricas_alarme = st.columns(5)
        metricas_alarme[0].metric("Total de alarmes", resumo_alarm["total"])
        metricas_alarme[1].metric("Informação", resumo_alarm["informacao"])
        metricas_alarme[2].metric("Aviso", resumo_alarm["aviso"])
        metricas_alarme[3].metric("Erro", resumo_alarm["erro"])
        metricas_alarme[4].metric("Crítico", resumo_alarm["critico"])
        datas_evento = st.columns(2)
        datas_evento[0].metric(
            "Primeiro evento (UTC−3)",
            _timestamp_alarme_local(resumo_alarm["primeiro_evento"]),
        )
        datas_evento[1].metric(
            "Último evento (UTC−3)",
            _timestamp_alarme_local(resumo_alarm["ultimo_evento"]),
        )

        distribuicoes = st.columns(2)
        origem_labels = {
            "aquisicao": "Aquisição",
            "meteorologia": "Meteorologia",
            "phb": "PHB",
            "kstar": "KSTAR",
            "qualidade": "Qualidade",
        }
        severidade_labels = {
            "informacao": "Informação",
            "aviso": "Aviso",
            "erro": "Erro",
            "critico": "Crítico",
        }
        tabela_origens = por_origem.copy()
        tabela_origens["origem"] = tabela_origens["origem"].map(origem_labels)
        tabela_origens = tabela_origens.rename(columns={
            "origem": "Origem", "quantidade": "Quantidade"
        }).sort_values(["Quantidade", "Origem"], ascending=[False, True])
        tabela_severidades = por_severidade.copy()
        tabela_severidades["severidade"] = tabela_severidades["severidade"].map(severidade_labels)
        tabela_severidades = tabela_severidades.rename(columns={
            "severidade": "Severidade", "quantidade": "Quantidade"
        })
        with distribuicoes[0]:
            st.subheader("Distribuição por origem")
            st.dataframe(tabela_origens, width="stretch", hide_index=True)
        with distribuicoes[1]:
            st.subheader("Distribuição por severidade")
            st.dataframe(tabela_severidades, width="stretch", hide_index=True)

        if resumo_alarm["total"] == 0:
            st.info("Nenhum alarme registrado.")
        else:
            primeira_data = _data_evento_local(resumo_alarm["primeiro_evento"])
            ultima_data = _data_evento_local(resumo_alarm["ultimo_evento"])
            filtros = st.columns(4)
            data_inicio = filtros[0].date_input(
                "Data inicial", value=primeira_data, min_value=primeira_data,
                max_value=ultima_data, key="alarmes_data_inicio",
            )
            data_fim = filtros[1].date_input(
                "Data final", value=ultima_data, min_value=primeira_data,
                max_value=ultima_data, key="alarmes_data_fim",
            )
            origem_opcao = filtros[2].selectbox(
                "Origem", ["Todas"] + list(origem_labels.values()),
                key="alarmes_origem",
            )
            severidade_opcao = filtros[3].selectbox(
                "Severidade", ["Todas"] + list(severidade_labels.values()),
                key="alarmes_severidade",
            )
            if data_inicio > data_fim:
                st.warning("A data inicial deve ser anterior ou igual à data final.")
            else:
                inicio_utc = _data_local_para_utc(data_inicio)
                fim_utc = _data_local_para_utc(data_fim, fim_do_dia=True)
                try:
                    eventos = carregar_alarmes_periodo_dashboard(inicio_utc, fim_utc)
                except sqlite3.Error as erro:
                    st.error(f"Falha ao carregar eventos do período: {erro}")
                else:
                    origem_por_rotulo = {rotulo: codigo for codigo, rotulo in origem_labels.items()}
                    severidade_por_rotulo = {
                        rotulo: codigo for codigo, rotulo in severidade_labels.items()
                    }
                    if origem_opcao != "Todas":
                        eventos = eventos[eventos["origem"] == origem_por_rotulo[origem_opcao]]
                    if severidade_opcao != "Todas":
                        eventos = eventos[
                            eventos["severidade"] == severidade_por_rotulo[severidade_opcao]
                        ]
                    eventos = eventos.sort_values(
                        "timestamp_evento", ascending=False, kind="stable"
                    ).copy()
                    if eventos.empty:
                        st.info("Nenhum alarme encontrado para os filtros selecionados.")
                    else:
                        eventos["timestamp_evento"] = eventos["timestamp_evento"].map(
                            _timestamp_alarme_local
                        )
                        eventos = eventos.rename(columns={
                            "timestamp_evento": "timestamp_evento (UTC−3)"
                        })
                        st.dataframe(
                            eventos[[
                                "timestamp_evento (UTC−3)", "origem", "codigo",
                                "severidade", "titulo", "referencia",
                            ]],
                            width="stretch",
                            hide_index=True,
                        )
