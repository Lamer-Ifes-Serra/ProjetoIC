"""Geração idempotente dos alarmes sustentados por critérios já definidos.

As funções recebem uma conexão SQLite já aberta e confirmam (commit) somente
os alarmes novos. Nenhuma função é chamada automaticamente pelo dashboard ou
pelo pipeline.
"""

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import consultas

UTC = timezone.utc
FUSO_METEOROLOGIA = ZoneInfo("America/Sao_Paulo")


def _timestamp_utc(valor, timestamp_local=False):
    """Normalize a source timestamp to the schema's naive UTC text format."""
    instante = datetime.fromisoformat(str(valor))
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=FUSO_METEOROLOGIA if timestamp_local else UTC)
    instante = instante.astimezone(UTC).replace(tzinfo=None)
    return instante.strftime("%Y-%m-%d %H:%M:%S")


def _criado_em_utc():
    return datetime.now(UTC).replace(microsecond=0, tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")


def _resumo_geracao(candidatos, inseridos):
    return {
        "candidatos": candidatos,
        "inseridos": inseridos,
        "ignorados": candidatos - inseridos,
    }


def _inserir_eventos(conn, eventos, detalhado=False):
    eventos = list(eventos)
    if not eventos:
        return _resumo_geracao(0, 0) if detalhado else 0
    try:
        cursor = conn.executemany(
            """INSERT OR IGNORE INTO historico_alarmes
               (timestamp_evento, origem, codigo, severidade, titulo,
                descricao, referencia, criado_em)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            eventos,
        )
        inseridos = int(cursor.rowcount)
        conn.commit()
        if detalhado:
            return _resumo_geracao(len(eventos), inseridos)
        return inseridos
    except Exception:
        conn.rollback()
        raise

def gerar_alarmes_meteorologia(conn, detalhado=False):
    """Create one warning per detected meteorological gap."""
    eventos = []
    for linha in consultas.lacunas_meteorologia(conn).to_dict("records"):
        inicio_local = datetime.fromisoformat(str(linha["inicio"]))
        fim_local = datetime.fromisoformat(str(linha["fim"]))
        primeiro_slot_ausente = inicio_local + timedelta(minutes=15)
        inicio_utc = _timestamp_utc(inicio_local, timestamp_local=True)
        fim_utc = _timestamp_utc(fim_local, timestamp_local=True)
        timestamp_evento = _timestamp_utc(primeiro_slot_ausente, timestamp_local=True)
        minutos = int(linha["minutos_ausentes"])
        registros = int(linha["registros_ausentes"])
        referencia = f"{inicio_utc}/{fim_utc}"
        descricao = (
            f"Faltaram {registros} registros de 15 minutos ({minutos} min) "
            f"entre os horários observados {inicio_utc} e {fim_utc} UTC."
        )
        eventos.append((
            timestamp_evento,
            "meteorologia",
            "lacuna_dados",
            "aviso",
            "Lacuna meteorológica detectada",
            descricao,
            referencia,
            _criado_em_utc(),
        ))
    return _inserir_eventos(conn, eventos, detalhado=detalhado)


def gerar_alarmes_phb(conn, detalhado=False):
    """Create one warning per UTC date carrying the validated PHB quality flag."""
    linhas = conn.execute(
        """SELECT DATE(ts_utc) AS dia_utc, MIN(ts_utc), COUNT(*),
                  GROUP_CONCAT(DISTINCT arquivo)
           FROM phb_leitura
           WHERE instr(COALESCE(qualidade, ''), 'energia_diverge_da_potencia') > 0
             AND ts_utc IS NOT NULL
           GROUP BY DATE(ts_utc)
           ORDER BY DATE(ts_utc)"""
    ).fetchall()
    eventos = []
    for dia_utc, primeiro_ts, quantidade, arquivos in linhas:
        descricao = (
            f"{quantidade} registros PHB neste dia foram marcados pelo normalizador "
            "com energia divergente da potência."
        )
        if arquivos:
            descricao += f" Arquivo(s): {arquivos}."
        eventos.append((
            _timestamp_utc(primeiro_ts),
            "phb",
            "energia_diverge_da_potencia",
            "aviso",
            "Divergência entre energia e potência no PHB",
            descricao,
            dia_utc,
            _criado_em_utc(),
        ))
    return _inserir_eventos(conn, eventos, detalhado=detalhado)


def gerar_alarmes_kstar(conn, detalhado=False):
    """Create one historical summary event for all available corrected samples.

    A single event summarizes the observed correction interval, rather than
    creating one alarm per sample. The interval may contain gaps in source data.
    """
    linha = conn.execute(
        """SELECT MIN(ts_utc), MAX(ts_utc), COUNT(*),
                  GROUP_CONCAT(DISTINCT qualidade)
           FROM kstar_leitura
           WHERE hora_corrigida = 1 AND ts_utc IS NOT NULL"""
    ).fetchone()
    primeiro_ts, ultimo_ts, quantidade, qualidades = linha
    if not quantidade:
        return _resumo_geracao(0, 0) if detalhado else 0

    inicio_utc = _timestamp_utc(primeiro_ts)
    fim_utc = _timestamp_utc(ultimo_ts)
    descricao = (
        f"{quantidade} amostras KSTAR foram marcadas como hora corrigida. "
        f"Intervalo observado: {inicio_utc} a {fim_utc} UTC; o intervalo pode conter "
        "lacunas de dados."
    )
    if qualidades:
        descricao += f" Qualidade registrada: {qualidades}."
    referencia = f"{inicio_utc}/{fim_utc}"
    evento = (
        inicio_utc,
        "kstar",
        "hora_corrigida",
        "informacao",
        "Período histórico com hora corrigida",
        descricao,
        referencia,
        _criado_em_utc(),
    )
    return _inserir_eventos(conn, [evento], detalhado=detalhado)


def gerar_alarmes(conn, detalhado=False):
    """Generate approved alarms, optionally returning candidate/insert counts.

    The default return shape remains compatible with existing callers.
    """
    geradores = {
        "meteorologia": gerar_alarmes_meteorologia,
        "phb": gerar_alarmes_phb,
        "kstar": gerar_alarmes_kstar,
    }
    resultado = {
        origem: gerador(conn, detalhado=detalhado)
        for origem, gerador in geradores.items()
    }
    if detalhado:
        resultado["total"] = {
            chave: sum(resultado[o][chave] for o in geradores)
            for chave in ("candidatos", "inseridos", "ignorados")
        }
    else:
        resultado["total"] = sum(resultado.values())
    return resultado


def _criar_parser():
    parser = argparse.ArgumentParser(
        description="Gera alarmes idempotentes no banco SQLite informado."
    )
    parser.add_argument(
        "--banco",
        required=True,
        help="caminho para um arquivo SQLite existente (obrigatório)",
    )
    return parser


def main(argv=None):
    """CLI entry point. Returns zero on success and nonzero on operational errors."""
    args = _criar_parser().parse_args(argv)
    caminho = os.path.expanduser(args.banco)
    if not os.path.isfile(caminho):
        print(
            "Erro: o caminho de --banco não existe ou não é um arquivo regular.",
            file=sys.stderr,
        )
        return 1

    try:
        conn = sqlite3.connect(caminho)
        try:
            consultas.inicializar_schema(conn)
            resultado = gerar_alarmes(conn, detalhado=True)
        finally:
            conn.close()
    except Exception as exc:
        # Avoid echoing exception text, which may include sensitive paths or values.
        print(
            f"Erro: falha ao inicializar o banco ou gerar alarmes ({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 1

    rotulos = {
        "meteorologia": "Meteorologia",
        "phb": "PHB",
        "kstar": "KSTAR",
    }
    for origem, rotulo in rotulos.items():
        contagem = resultado[origem]
        print(
            f"{rotulo}: candidatos={contagem['candidatos']} "
            f"inseridos={contagem['inseridos']} ignorados={contagem['ignorados']}"
        )
    total = resultado["total"]
    print(
        f"Total: candidatos={total['candidatos']} "
        f"inseridos={total['inseridos']} ignorados={total['ignorados']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
