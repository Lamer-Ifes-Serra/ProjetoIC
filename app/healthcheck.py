"""Read-only operational checks for the ProjetoIC deployment."""

import argparse
import ipaddress
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = PROJECT_ROOT / "app" / "migracoes"
DEFAULT_DATABASE = PROJECT_ROOT / "dados" / "leituras.db"
DEFAULT_ACQUISITION_LOG = PROJECT_ROOT / "dados" / "aquisicao.log"
DEFAULT_ALARM_LOG = Path(r"C:\dev\logs\geracao_alarmes.log")

STATUS_OK = "OK"
STATUS_WARNING = "AVISO"
STATUS_CRITICAL = "CRITICO"
STATUS_UNKNOWN = "DESCONHECIDO"

ACQUISITION_TASK = "AquisicaoMAWS55"
ALARM_TASK = "GeracaoAlarmesProjetoIC"


def _result(name, status, message, **details):
    return {
        "name": name,
        "status": status,
        "message": message,
        "details": details,
    }


def aggregate_status(statuses):
    """Return the most severe known state; warnings take precedence over unknowns."""
    statuses = set(statuses)
    if STATUS_CRITICAL in statuses:
        return STATUS_CRITICAL
    if STATUS_WARNING in statuses:
        return STATUS_WARNING
    if STATUS_UNKNOWN in statuses:
        return STATUS_UNKNOWN
    return STATUS_OK


def exit_code(status):
    return {
        STATUS_OK: 0,
        STATUS_WARNING: 1,
        STATUS_UNKNOWN: 1,
        STATUS_CRITICAL: 2,
    }.get(status, 1)


def _validate_thresholds(warning_minutes, critical_minutes):
    if (
        not math.isfinite(warning_minutes)
        or not math.isfinite(critical_minutes)
        or warning_minutes <= 0
        or critical_minutes <= warning_minutes
    ):
        raise ValueError("Os limites de frescor devem satisfazer 0 < aviso < crítico.")


def _validate_disk_thresholds(warning_percent, critical_percent):
    if (
        not math.isfinite(warning_percent)
        or not math.isfinite(critical_percent)
        or not 0 <= critical_percent < warning_percent <= 100
    ):
        raise ValueError("Os limites de disco devem satisfazer 0 <= crítico < aviso <= 100.")


def _local_now():
    return datetime.now().astimezone()


def _parse_datetime(value, now=None):
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        text = re.sub(
            r"(\.\d{6})\d+(?=(?:[+-]\d{2}:\d{2})?$)",
            r"\1",
            text,
        )
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None

    reference = now or _local_now()
    if reference.tzinfo is None:
        reference = reference.astimezone()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=reference.tzinfo)
    else:
        parsed = parsed.astimezone(reference.tzinfo)
    return parsed


def _timestamp_text(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    return str(value)


def check_freshness(timestamp, now=None, warning_minutes=30, critical_minutes=60, name="maws55_freshness"):
    _validate_thresholds(warning_minutes, critical_minutes)
    current = _parse_datetime(now or _local_now())
    observed = _parse_datetime(timestamp, current)
    if observed is None:
        return _result(
            name,
            STATUS_UNKNOWN,
            "Não há timestamp válido para avaliar o frescor.",
            timestamp=_timestamp_text(timestamp),
        )

    age = (current - observed).total_seconds() / 60
    details = {
        "timestamp": observed.isoformat(timespec="seconds"),
        "idade_minutos": round(age, 2),
        "limite_aviso_minutos": warning_minutes,
        "limite_critico_minutos": critical_minutes,
    }
    if age < 0:
        return _result(
            name,
            STATUS_WARNING,
            "O timestamp está no futuro; verifique relógio e fuso horário.",
            **details,
        )
    if age <= warning_minutes:
        return _result(name, STATUS_OK, "Dados dentro do limite de frescor.", **details)
    if age <= critical_minutes:
        return _result(name, STATUS_WARNING, "Dados mais antigos que o limite de aviso.", **details)
    return _result(name, STATUS_CRITICAL, "Dados mais antigos que o limite crítico.", **details)


def expected_schema_version():
    versions = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        match = re.match(r"^(\d{3})_.+\.sql$", path.name)
        if match:
            versions.append(int(match.group(1)))
    return max(versions, default=0)


def open_readonly_database(path):
    database = Path(path)
    if not database.is_file():
        raise FileNotFoundError("O arquivo do banco não existe.")
    uri = database.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=2)
    try:
        connection.execute("PRAGMA query_only = ON")
        query_only = connection.execute("PRAGMA query_only").fetchone()[0]
        if query_only != 1:
            raise sqlite3.OperationalError("A conexão não confirmou query_only.")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def _columns(connection, table):
    return {row[1] for row in connection.execute('PRAGMA table_info("{}")'.format(table))}


def _run_quick_check(connection):
    return [row[0] for row in connection.execute("PRAGMA quick_check")]


def _unknown_database_checks(message):
    return [
        _result("sqlite_schema", STATUS_CRITICAL, message),
        _result("sqlite_quick_check", STATUS_UNKNOWN, "A verificação não pôde ser executada."),
        _result("maws55_freshness", STATUS_UNKNOWN, "O banco não pôde fornecer o timestamp."),
        _result("latest_ingestion", STATUS_UNKNOWN, "O diário de ingestão não pôde ser consultado."),
        _result("alarm_history", STATUS_UNKNOWN, "O histórico de alarmes não pôde ser consultado."),
    ]


def inspect_database(path, now=None, warning_minutes=30, critical_minutes=60, run_quick_check=True):
    _validate_thresholds(warning_minutes, critical_minutes)
    try:
        connection = open_readonly_database(path)
    except (OSError, sqlite3.Error, ValueError):
        return _unknown_database_checks("Banco ausente ou inacessível; nenhuma criação foi tentada.")

    results = []
    schema_valid = False
    try:
        try:
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            required_columns = {
                "meteorologia_15min": {"timestamp_15min"},
                "ingestao_arquivos": {
                    "id",
                    "processado_em",
                    "status",
                    "linhas_lidas",
                    "linhas_gravadas",
                },
                "historico_alarmes": {"criado_em"},
            }
            missing = []
            for table, expected_columns in required_columns.items():
                if table not in tables:
                    missing.append(table)
                elif not expected_columns.issubset(_columns(connection, table)):
                    missing.append(table + ".colunas")

            expected_version = expected_schema_version()
            schema_valid = version == expected_version and not missing
            if schema_valid:
                results.append(
                    _result(
                        "sqlite_schema",
                        STATUS_OK,
                        "Schema e versão compatíveis.",
                        versao=version,
                    )
                )
            else:
                results.append(
                    _result(
                        "sqlite_schema",
                        STATUS_CRITICAL,
                        "Schema inesperado ou versão incompatível.",
                        versao=version,
                        versao_esperada=expected_version,
                        ausencias=missing,
                    )
                )
        except sqlite3.Error:
            results.append(
                _result("sqlite_schema", STATUS_CRITICAL, "Não foi possível consultar o schema SQLite.")
            )

        if run_quick_check:
            try:
                messages = _run_quick_check(connection)
                if messages == ["ok"]:
                    results.append(
                        _result("sqlite_quick_check", STATUS_OK, "PRAGMA quick_check retornou ok.")
                    )
                else:
                    results.append(
                        _result(
                            "sqlite_quick_check",
                            STATUS_CRITICAL,
                            "PRAGMA quick_check reportou inconsistências.",
                            resultados=messages,
                        )
                    )
            except sqlite3.Error:
                results.append(
                    _result(
                        "sqlite_quick_check",
                        STATUS_CRITICAL,
                        "PRAGMA quick_check não pôde concluir a verificação.",
                    )
                )
        else:
            results.append(
                _result(
                    "sqlite_quick_check",
                    STATUS_UNKNOWN,
                    "Verificação desativada por configuração.",
                )
            )

        if schema_valid:
            try:
                latest_timestamp = connection.execute(
                    "SELECT MAX(timestamp_15min) FROM meteorologia_15min"
                ).fetchone()[0]
                results.append(
                    check_freshness(
                        latest_timestamp,
                        now=now,
                        warning_minutes=warning_minutes,
                        critical_minutes=critical_minutes,
                    )
                )
            except sqlite3.Error:
                results.append(
                    _result(
                        "maws55_freshness",
                        STATUS_UNKNOWN,
                        "Não foi possível consultar o timestamp meteorológico.",
                    )
                )

            try:
                ingestion = connection.execute(
                    """SELECT processado_em, status, linhas_lidas, linhas_gravadas
                       FROM ingestao_arquivos ORDER BY id DESC LIMIT 1"""
                ).fetchone()
                if ingestion is None:
                    results.append(
                        _result("latest_ingestion", STATUS_UNKNOWN, "O diário de ingestão está vazio.")
                    )
                elif ingestion[1] == "ok":
                    results.append(
                        _result(
                            "latest_ingestion",
                            STATUS_OK,
                            "O registro mais recente do diário terminou com status ok.",
                            processado_em=ingestion[0],
                            linhas_lidas=ingestion[2],
                            linhas_gravadas=ingestion[3],
                        )
                    )
                elif ingestion[1] == "erro":
                    results.append(
                        _result(
                            "latest_ingestion",
                            STATUS_WARNING,
                            "O registro mais recente do diário indica falha.",
                            processado_em=ingestion[0],
                            ingestion_status=ingestion[1],
                        )
                    )
                else:
                    results.append(
                        _result(
                            "latest_ingestion",
                            STATUS_UNKNOWN,
                            "O diário contém um status não reconhecido.",
                            ingestion_status=ingestion[1],
                        )
                    )
            except sqlite3.Error:
                results.append(
                    _result("latest_ingestion", STATUS_UNKNOWN, "Não foi possível consultar o diário.")
                )

            try:
                alarm_count, latest_alarm = connection.execute(
                    "SELECT COUNT(*), MAX(criado_em) FROM historico_alarmes"
                ).fetchone()
                results.append(
                    _result(
                        "alarm_history",
                        STATUS_OK,
                        "Histórico consultável; a quantidade de eventos não determina execução natural.",
                        quantidade=int(alarm_count),
                        ultimo_registro=latest_alarm,
                    )
                )
            except sqlite3.Error:
                results.append(
                    _result("alarm_history", STATUS_UNKNOWN, "Não foi possível consultar o histórico.")
                )
        else:
            results.extend(
                [
                    _result("maws55_freshness", STATUS_UNKNOWN, "O schema não permite avaliar o frescor."),
                    _result("latest_ingestion", STATUS_UNKNOWN, "O schema não permite consultar o diário."),
                    _result("alarm_history", STATUS_UNKNOWN, "O schema não permite consultar o histórico."),
                ]
            )
    finally:
        connection.close()
    return results


def _age_status(name, timestamp, now, warning_minutes, critical_minutes):
    return check_freshness(
        timestamp,
        now=now,
        warning_minutes=warning_minutes,
        critical_minutes=critical_minutes,
        name=name,
    )


def _task_result_value(snapshot):
    try:
        return int(snapshot.get("last_result"))
    except (TypeError, ValueError):
        return None


def _task_is_configured(snapshot):
    if "enabled" not in snapshot or "trigger_count" not in snapshot:
        return None
    if not isinstance(snapshot["enabled"], bool):
        return None
    try:
        trigger_count = int(snapshot["trigger_count"])
    except (TypeError, ValueError):
        return None
    if trigger_count < 0:
        return None
    return (
        snapshot["enabled"]
        and trigger_count > 0
        and str(snapshot.get("state", "")).lower() != "disabled"
    )


def check_acquisition_task(snapshot, now=None, warning_minutes=30, critical_minutes=60):
    if snapshot is None:
        return _result("acquisition_task", STATUS_UNKNOWN, "Agendador indisponível.")
    if not snapshot.get("exists"):
        return _result("acquisition_task", STATUS_CRITICAL, "Tarefa MAWS55 não encontrada.")
    configured = _task_is_configured(snapshot)
    if configured is False:
        return _result("acquisition_task", STATUS_CRITICAL, "Tarefa MAWS55 desabilitada ou sem gatilho.")
    if configured is None:
        return _result("acquisition_task", STATUS_UNKNOWN, "Configuração da tarefa MAWS55 indisponível.")

    last_run = _parse_datetime(snapshot.get("last_run"), now)
    if last_run is None:
        return _result("acquisition_task", STATUS_UNKNOWN, "A tarefa MAWS55 ainda não tem execução conhecida.")
    last_result = _task_result_value(snapshot)
    if last_result is None:
        return _result("acquisition_task", STATUS_UNKNOWN, "Resultado da última execução indisponível.")
    if last_result != 0:
        return _result(
            "acquisition_task",
            STATUS_CRITICAL,
            "A última execução da tarefa MAWS55 retornou código diferente de zero.",
            last_result=last_result,
        )

    result = _age_status(
        "acquisition_task",
        last_run,
        now,
        warning_minutes,
        critical_minutes,
    )
    result["message"] = (
        "Última execução registrada dentro do limite."
        if result["status"] == STATUS_OK
        else "A idade da última execução requer atenção."
        if result["status"] in (STATUS_WARNING, STATUS_CRITICAL)
        else "Não foi possível avaliar a última execução."
    )
    result["details"]["last_result"] = last_result
    result["details"]["next_run"] = snapshot.get("next_run")
    result["details"]["scheduled_trigger_event"] = snapshot.get("scheduled_trigger")
    return result


def check_alarm_task(snapshot, now=None):
    if snapshot is None:
        return _result("alarm_task_natural_execution", STATUS_UNKNOWN, "Agendador indisponível.")
    if not snapshot.get("exists"):
        return _result("alarm_task_natural_execution", STATUS_CRITICAL, "Tarefa de alarmes não encontrada.")
    configured = _task_is_configured(snapshot)
    if configured is False:
        return _result(
            "alarm_task_natural_execution",
            STATUS_CRITICAL,
            "Tarefa de alarmes desabilitada ou sem gatilho.",
        )
    if configured is None:
        return _result(
            "alarm_task_natural_execution",
            STATUS_UNKNOWN,
            "Configuração da tarefa de alarmes indisponível.",
        )

    last_run = _parse_datetime(snapshot.get("last_run"), now)
    if last_run is None:
        return _result(
            "alarm_task_natural_execution",
            STATUS_UNKNOWN,
            "A tarefa de alarmes ainda não tem execução conhecida.",
        )
    last_result = _task_result_value(snapshot)
    if last_result is not None and last_result != 0:
        return _result(
            "alarm_task_natural_execution",
            STATUS_CRITICAL,
            "A última execução registrada da tarefa de alarmes falhou.",
            last_result=last_result,
        )
    if last_result is None or not snapshot.get("event_log_available"):
        return _result(
            "alarm_task_natural_execution",
            STATUS_UNKNOWN,
            "Não há evidência suficiente do gatilho agendado.",
        )
    if not snapshot.get("scheduled_trigger"):
        return _result(
            "alarm_task_natural_execution",
            STATUS_UNKNOWN,
            "A existência da tarefa ou LastTaskResult=0 não comprova execução natural.",
            last_result=last_result,
            last_run=snapshot.get("last_run"),
        )

    trigger_time = _parse_datetime(snapshot.get("scheduled_trigger_time"), now)
    if trigger_time is None:
        return _result(
            "alarm_task_natural_execution",
            STATUS_UNKNOWN,
            "O evento de gatilho não pôde ser associado à última execução.",
        )
    delay = (last_run - trigger_time).total_seconds()
    if delay < 0 or delay > 5 * 60:
        return _result(
            "alarm_task_natural_execution",
            STATUS_UNKNOWN,
            "O evento agendado não corresponde à última execução registrada.",
            last_run=last_run.isoformat(timespec="seconds"),
            scheduled_trigger_time=trigger_time.isoformat(timespec="seconds"),
        )
    return _result(
        "alarm_task_natural_execution",
        STATUS_OK,
        "Há evidência de gatilho agendado associado à última execução bem-sucedida.",
        last_run=last_run.isoformat(timespec="seconds"),
        scheduled_trigger_time=trigger_time.isoformat(timespec="seconds"),
        last_result=last_result,
    )


def query_scheduled_tasks():
    if os.name != "nt":
        raise OSError("O Agendador do Windows está indisponível nesta plataforma.")
    executable = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
    if not executable:
        raise OSError("PowerShell não está disponível.")

    script = r"""
$ErrorActionPreference = 'Stop'
$names = @('AquisicaoMAWS55', 'GeracaoAlarmesProjetoIC')
$eventLogAvailable = $true
try {
    $events = @(Get-WinEvent -FilterHashtable @{
        LogName = 'Microsoft-Windows-TaskScheduler/Operational'
        Id = 100, 107
        StartTime = (Get-Date).AddDays(-7)
    } -MaxEvents 500 -ErrorAction Stop)
} catch {
    $events = @()
    $eventLogAvailable = $false
}
$registeredTasks = @(Get-ScheduledTask -ErrorAction Stop)
$tasks = @(
    foreach ($name in $names) {
        $task = $registeredTasks | Where-Object { $_.TaskName -eq $name } |
            Select-Object -First 1
        if (-not $task) {
            [pscustomobject]@{
                name = $name
                exists = $false
                enabled = $false
                trigger_count = 0
                state = $null
                last_run = $null
                last_result = $null
                next_run = $null
                event_log_available = $eventLogAvailable
                scheduled_trigger = $false
                scheduled_trigger_time = $null
            }
            continue
        }
        try {
            $info = Get-ScheduledTaskInfo -TaskName $name -TaskPath $task.TaskPath -ErrorAction Stop
        } catch {
            $info = $null
        }
        $taskPathAndName = $task.TaskPath + $name
        $taskEvents = @($events | Where-Object { $_.Message -match [regex]::Escape($taskPathAndName) })
        $startEvent = $taskEvents | Where-Object { $_.Id -eq 100 } |
            Sort-Object TimeCreated -Descending | Select-Object -First 1
        $triggerEvent = $null
        if ($startEvent) {
            $instanceMatch = [regex]::Match(
                [string]$startEvent.Message,
                '\{[0-9a-fA-F-]{36}\}'
            )
            if ($instanceMatch.Success) {
                $instanceId = $instanceMatch.Value
                $triggerEvent = $taskEvents | Where-Object {
                    $_.Id -eq 107 -and $_.Message -match [regex]::Escape($instanceId) -and
                    $_.TimeCreated -le $startEvent.TimeCreated -and
                    ($startEvent.TimeCreated - $_.TimeCreated).TotalMinutes -le 5
                } | Sort-Object TimeCreated -Descending | Select-Object -First 1
            }
        }
        [pscustomobject]@{
            name = $name
            exists = $true
            enabled = [bool]$task.Settings.Enabled
            trigger_count = @($task.Triggers).Count
            state = [string]$task.State
            last_run = if ($info -and $info.LastRunTime.Year -gt 1900) { $info.LastRunTime.ToString('o') } else { $null }
            last_result = if ($info) { [int]$info.LastTaskResult } else { $null }
            next_run = if ($info -and $info.NextRunTime.Year -gt 1900) { $info.NextRunTime.ToString('o') } else { $null }
            event_log_available = $eventLogAvailable
            scheduled_trigger = [bool]$triggerEvent
            scheduled_trigger_time = if ($triggerEvent) { $triggerEvent.TimeCreated.ToString('o') } else { $null }
        }
    }
)
[pscustomobject]@{ tasks = $tasks } | ConvertTo-Json -Compress -Depth 4
"""
    completed = subprocess.run(
        [executable, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if completed.returncode != 0:
        raise OSError("Não foi possível consultar o Agendador.")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise ValueError("Resposta inválida do Agendador.") from error
    if not isinstance(payload, dict):
        raise ValueError("Resposta incompleta do Agendador.")
    tasks = payload.get("tasks")
    if not isinstance(tasks, list) or not all(isinstance(task, dict) for task in tasks):
        raise ValueError("Resposta incompleta do Agendador.")
    snapshots = {task.get("name"): task for task in tasks if task.get("name")}
    if not {ACQUISITION_TASK, ALARM_TASK}.issubset(snapshots):
        raise ValueError("Resposta incompleta do Agendador.")
    return snapshots


def _parse_log_datetime(value):
    text = re.sub(r"\s+", " ", value.strip())
    try:
        return datetime.fromisoformat(text.replace(",", "."))
    except ValueError:
        pass
    formats = (
        "%d/%m/%Y %H:%M:%S,%f",
        "%d/%m/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M:%S,%f",
        "%m/%d/%Y %H:%M:%S",
    )
    for date_format in formats:
        try:
            return datetime.strptime(text, date_format)
        except ValueError:
            continue
    return None


def check_acquisition_log(path, now=None, warning_minutes=30, critical_minutes=60):
    if path is None:
        return _result("acquisition_log", STATUS_UNKNOWN, "Caminho do log de aquisição não configurado.")
    try:
        stat = Path(path).stat()
    except OSError:
        return _result("acquisition_log", STATUS_UNKNOWN, "Log de aquisição ausente ou inacessível.")

    modified = datetime.fromtimestamp(stat.st_mtime).astimezone()
    result = _age_status(
        "acquisition_log",
        modified,
        now,
        warning_minutes,
        critical_minutes,
    )
    result["message"] = (
        "Log de aquisição atualizado."
        if result["status"] == STATUS_OK
        else "A atualização do log de aquisição requer atenção."
        if result["status"] in (STATUS_WARNING, STATUS_CRITICAL)
        else "Não foi possível avaliar a atualização do log."
    )
    result["details"]["bytes"] = stat.st_size
    return result


def check_alarm_log(path):
    if path is None:
        return _result("alarm_log", STATUS_UNKNOWN, "Caminho do log de alarmes não configurado.")
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return _result("alarm_log", STATUS_UNKNOWN, "Log de alarmes ausente ou inacessível.")

    runs = []
    current = None
    for line in lines:
        start = re.match(r"^\s*Inicio:\s*(.+)$", line, re.IGNORECASE)
        if start:
            if current is not None:
                runs.append(current)
            current = {
                "started": _parse_log_datetime(start.group(1)),
                "finished": None,
                "exit_code": None,
                "error_marker": False,
            }
            continue
        if current is None:
            continue
        finish = re.match(r"^\s*Fim:\s*(.+)$", line, re.IGNORECASE)
        code = re.match(r"^\s*Codigo de saida:\s*(-?\d+)\s*$", line, re.IGNORECASE)
        if finish:
            current["finished"] = _parse_log_datetime(finish.group(1))
        elif code:
            current["exit_code"] = int(code.group(1))
        elif re.match(r"^\s*ERRO:", line, re.IGNORECASE):
            current["error_marker"] = True
    if current is not None:
        runs.append(current)
    if not runs:
        return _result("alarm_log", STATUS_UNKNOWN, "O log existe, mas não contém execução reconhecível.")

    latest = runs[-1]
    details = {
        "inicio": _timestamp_text(latest["started"]),
        "fim": _timestamp_text(latest["finished"]),
        "codigo_saida": latest["exit_code"],
    }
    if latest["started"] is None:
        return _result("alarm_log", STATUS_UNKNOWN, "O início da última execução não pôde ser interpretado.")
    if latest["exit_code"] is not None and latest["exit_code"] != 0:
        return _result("alarm_log", STATUS_CRITICAL, "A última execução registrada falhou.", **details)
    if latest["error_marker"]:
        return _result("alarm_log", STATUS_CRITICAL, "O log contém erro na última execução.", **details)
    if latest["exit_code"] is None or latest["finished"] is None:
        return _result("alarm_log", STATUS_WARNING, "A última execução não tem marcador de conclusão.", **details)
    return _result(
        "alarm_log",
        STATUS_OK,
        "A última execução registrada terminou sem erro; isso não comprova gatilho natural.",
        **details
    )


def check_disk_usage(path, warning_free_percent=20, critical_free_percent=10):
    _validate_disk_thresholds(warning_free_percent, critical_free_percent)
    candidate = Path(path)
    while not candidate.exists() and candidate.parent != candidate:
        candidate = candidate.parent
    try:
        usage = shutil.disk_usage(str(candidate))
    except OSError:
        return _result("disk_space", STATUS_UNKNOWN, "Não foi possível consultar o espaço em disco.")
    if usage.total <= 0:
        return _result("disk_space", STATUS_UNKNOWN, "Capacidade do volume indisponível.")

    free_percent = usage.free * 100 / usage.total
    details = {
        "livre_percentual": round(free_percent, 2),
        "limite_aviso_percentual": warning_free_percent,
        "limite_critico_percentual": critical_free_percent,
    }
    if free_percent <= critical_free_percent:
        return _result("disk_space", STATUS_CRITICAL, "Espaço livre abaixo do limite crítico.", **details)
    if free_percent <= warning_free_percent:
        return _result("disk_space", STATUS_WARNING, "Espaço livre abaixo do limite de aviso.", **details)
    return _result("disk_space", STATUS_OK, "Espaço livre acima do limite de aviso.", **details)


def check_dashboard_endpoint(url, timeout_seconds=2):
    if not url:
        return _result("dashboard_endpoint", STATUS_UNKNOWN, "Endpoint HTTP não confirmado ou configurado.")
    try:
        parsed = urlparse(url)
        host = parsed.hostname
        _ = parsed.port
        if parsed.scheme not in ("http", "https") or not host or parsed.username or parsed.password:
            return _result("dashboard_endpoint", STATUS_UNKNOWN, "Endpoint inválido; nenhuma requisição foi feita.")
        is_loopback = host.lower() == "localhost"
        if not is_loopback:
            try:
                is_loopback = ipaddress.ip_address(host).is_loopback
            except ValueError:
                is_loopback = False
        if not is_loopback:
            return _result(
                "dashboard_endpoint",
                STATUS_UNKNOWN,
                "Somente endpoints locais são permitidos; nenhuma requisição externa foi feita.",
            )
    except ValueError:
        return _result("dashboard_endpoint", STATUS_UNKNOWN, "Endpoint inválido; nenhuma requisição foi feita.")

    try:
        with urlopen(url, timeout=timeout_seconds) as response:
            status_code = response.getcode()
    except HTTPError as error:
        status_code = error.code
    except (URLError, TimeoutError, OSError):
        return _result("dashboard_endpoint", STATUS_WARNING, "Endpoint local indisponível ou expirou.")

    if 200 <= status_code < 300:
        return _result(
            "dashboard_endpoint",
            STATUS_OK,
            "Endpoint local respondeu com sucesso.",
            http_status=status_code,
        )
    return _result(
        "dashboard_endpoint",
        STATUS_WARNING,
        "Endpoint local respondeu com status HTTP inesperado.",
        http_status=status_code,
    )


def run_healthcheck(
    database_path=DEFAULT_DATABASE,
    now=None,
    warning_minutes=30,
    critical_minutes=60,
    run_quick_check=True,
    warning_free_percent=20,
    critical_free_percent=10,
    acquisition_log=DEFAULT_ACQUISITION_LOG,
    alarm_log=DEFAULT_ALARM_LOG if os.name == "nt" else None,
    dashboard_url=None,
):
    _validate_thresholds(warning_minutes, critical_minutes)
    _validate_disk_thresholds(warning_free_percent, critical_free_percent)
    current = _parse_datetime(now or _local_now())

    checks = inspect_database(
        database_path,
        now=current,
        warning_minutes=warning_minutes,
        critical_minutes=critical_minutes,
        run_quick_check=run_quick_check,
    )

    try:
        tasks = query_scheduled_tasks()
    except (OSError, ValueError, subprocess.SubprocessError):
        tasks = None
    checks.append(
        check_acquisition_task(
            None if tasks is None else tasks.get(ACQUISITION_TASK),
            now=current,
            warning_minutes=warning_minutes,
            critical_minutes=critical_minutes,
        )
    )
    checks.append(
        check_alarm_task(None if tasks is None else tasks.get(ALARM_TASK), now=current)
    )
    checks.append(
        check_acquisition_log(
            acquisition_log,
            now=current,
            warning_minutes=warning_minutes,
            critical_minutes=critical_minutes,
        )
    )
    checks.append(check_alarm_log(alarm_log))
    checks.append(
        check_disk_usage(
            Path(database_path).parent,
            warning_free_percent=warning_free_percent,
            critical_free_percent=critical_free_percent,
        )
    )
    checks.append(check_dashboard_endpoint(dashboard_url))

    checked_at = current.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {
        "checked_at_utc": checked_at,
        "status": aggregate_status(check["status"] for check in checks),
        "checks": checks,
    }


def _build_parser():
    parser = argparse.ArgumentParser(description="Diagnóstico operacional somente leitura do ProjetoIC.")
    parser.add_argument("--database", default=str(DEFAULT_DATABASE), help="Caminho do SQLite a consultar.")
    parser.add_argument("--json", action="store_true", help="Emite o relatório em JSON.")
    parser.add_argument(
        "--skip-quick-check",
        action="store_true",
        help="Desativa PRAGMA quick_check nesta execução.",
    )
    parser.add_argument("--warning-minutes", type=float, default=30)
    parser.add_argument("--critical-minutes", type=float, default=60)
    parser.add_argument("--disk-warning-free-percent", type=float, default=20)
    parser.add_argument("--disk-critical-free-percent", type=float, default=10)
    parser.add_argument("--acquisition-log", default=str(DEFAULT_ACQUISITION_LOG))
    parser.add_argument(
        "--alarm-log",
        default=str(DEFAULT_ALARM_LOG) if os.name == "nt" else None,
    )
    parser.add_argument(
        "--dashboard-url",
        help="Endpoint HTTP local previamente confirmado; endpoints externos são recusados.",
    )
    return parser


def main(argv=None):
    parser = _build_parser()
    arguments = parser.parse_args(argv)
    try:
        report = run_healthcheck(
            database_path=arguments.database,
            warning_minutes=arguments.warning_minutes,
            critical_minutes=arguments.critical_minutes,
            run_quick_check=not arguments.skip_quick_check,
            warning_free_percent=arguments.disk_warning_free_percent,
            critical_free_percent=arguments.disk_critical_free_percent,
            acquisition_log=arguments.acquisition_log,
            alarm_log=arguments.alarm_log,
            dashboard_url=arguments.dashboard_url,
        )
    except ValueError as error:
        print("Configuração inválida: {}".format(error), file=sys.stderr)
        return 2

    if arguments.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("Health check ProjetoIC: {}".format(report["status"]))
        print("Verificado em UTC: {}".format(report["checked_at_utc"]))
        for check in report["checks"]:
            print("- {}: {} — {}".format(check["name"], check["status"], check["message"]))
    return exit_code(report["status"])


if __name__ == "__main__":
    sys.exit(main())
