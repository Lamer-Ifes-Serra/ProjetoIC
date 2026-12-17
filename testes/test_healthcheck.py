import io
import hashlib
import json
import sqlite3
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from app import healthcheck


class HealthcheckTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = self.root / "leituras.db"
        self.now = datetime(2026, 12, 17, 9, 48, tzinfo=timezone(timedelta(hours=-3)))

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_database(self, timestamp="2026-12-17 09:30:00", version=None, ingestion_status="ok"):
        connection = sqlite3.connect(str(self.database))
        connection.executescript(
            """
            CREATE TABLE meteorologia_15min (timestamp_15min TEXT);
            CREATE TABLE ingestao_arquivos (
                id INTEGER PRIMARY KEY,
                processado_em TEXT,
                status TEXT,
                linhas_lidas INTEGER,
                linhas_gravadas INTEGER
            );
            CREATE TABLE historico_alarmes (criado_em TEXT);
            """
        )
        if timestamp is not None:
            connection.execute(
                "INSERT INTO meteorologia_15min(timestamp_15min) VALUES (?)",
                (timestamp,),
            )
        if ingestion_status is not None:
            connection.execute(
                """INSERT INTO ingestao_arquivos
                   (processado_em, status, linhas_lidas, linhas_gravadas)
                   VALUES ('2026-12-17 09:43:00', ?, 1, 1)""",
                (ingestion_status,),
            )
        if version is None:
            version = healthcheck.expected_schema_version()
        connection.execute("PRAGMA user_version = {}".format(int(version)))
        connection.commit()
        connection.close()

    def result(self, results, name):
        return next(item for item in results if item["name"] == name)

    def test_freshness_boundaries(self):
        cases = (
            (30, healthcheck.STATUS_OK),
            (30.01, healthcheck.STATUS_WARNING),
            (60, healthcheck.STATUS_WARNING),
            (60.01, healthcheck.STATUS_CRITICAL),
        )
        for age, expected in cases:
            with self.subTest(age=age):
                timestamp = self.now - timedelta(minutes=age)
                self.assertEqual(
                    healthcheck.check_freshness(timestamp, now=self.now)["status"],
                    expected,
                )

    def test_missing_invalid_and_future_timestamps(self):
        self.assertEqual(
            healthcheck.check_freshness(None, now=self.now)["status"],
            healthcheck.STATUS_UNKNOWN,
        )
        self.assertEqual(
            healthcheck.check_freshness("not-a-timestamp", now=self.now)["status"],
            healthcheck.STATUS_UNKNOWN,
        )
        future = self.now + timedelta(minutes=1)
        result = healthcheck.check_freshness(future, now=self.now)
        self.assertEqual(result["status"], healthcheck.STATUS_WARNING)
        self.assertIn("futuro", result["message"])

    def test_timezone_aware_timestamp_is_compared_in_local_timezone(self):
        timestamp_utc = datetime(2026, 12, 17, 12, 48, tzinfo=timezone.utc)
        result = healthcheck.check_freshness(timestamp_utc, now=self.now)
        self.assertEqual(result["status"], healthcheck.STATUS_OK)
        self.assertEqual(result["details"]["idade_minutos"], 0)

    def test_freshness_handles_date_rollover(self):
        now = datetime(2026, 12, 17, 0, 5, tzinfo=timezone(timedelta(hours=-3)))
        result = healthcheck.check_freshness(
            "2026-12-16 23:50:00",
            now=now,
        )
        self.assertEqual(result["status"], healthcheck.STATUS_OK)
        self.assertEqual(result["details"]["idade_minutos"], 15)

    def test_readonly_connection_sets_query_only_and_rejects_writes(self):
        self.create_database()
        connection = sqlite3.connect(str(self.database))
        journal_before = connection.execute("PRAGMA journal_mode").fetchone()[0]
        connection.close()
        before = hashlib.sha256(self.database.read_bytes()).hexdigest()

        readonly = healthcheck.open_readonly_database(self.database)
        try:
            self.assertEqual(readonly.execute("PRAGMA query_only").fetchone()[0], 1)
            write_statements = (
                "CREATE TABLE forbidden (id INTEGER)",
                "INSERT INTO meteorologia_15min(timestamp_15min) VALUES ('2099-01-01')",
                "UPDATE meteorologia_15min SET timestamp_15min = '2099-01-01'",
                "DELETE FROM meteorologia_15min",
            )
            for statement in write_statements:
                with self.subTest(statement=statement), self.assertRaises(sqlite3.OperationalError):
                    readonly.execute(statement)
            self.assertEqual(readonly.execute("PRAGMA journal_mode").fetchone()[0], journal_before)
        finally:
            readonly.close()

        checked = healthcheck.inspect_database(self.database, now=self.now)
        after = hashlib.sha256(self.database.read_bytes()).hexdigest()
        self.assertEqual(after, before)
        self.assertEqual(
            self.result(checked, "sqlite_quick_check")["status"],
            healthcheck.STATUS_OK,
        )

    def test_missing_database_is_not_created(self):
        results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertFalse(self.database.exists())
        self.assertEqual(self.result(results, "sqlite_schema")["status"], healthcheck.STATUS_CRITICAL)

    def test_schema_version_mismatch_is_critical(self):
        self.create_database(version=healthcheck.expected_schema_version() + 1)
        results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertEqual(self.result(results, "sqlite_schema")["status"], healthcheck.STATUS_CRITICAL)

    def test_unexpected_schema_is_critical_and_freshness_unknown(self):
        connection = sqlite3.connect(str(self.database))
        connection.execute("CREATE TABLE unrelated (value TEXT)")
        connection.execute("PRAGMA user_version = {}".format(healthcheck.expected_schema_version()))
        connection.commit()
        connection.close()
        results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertEqual(self.result(results, "sqlite_schema")["status"], healthcheck.STATUS_CRITICAL)
        self.assertEqual(self.result(results, "maws55_freshness")["status"], healthcheck.STATUS_UNKNOWN)

    def test_inaccessible_database_is_reported_without_creation(self):
        self.database.write_bytes(b"synthetic")
        with mock.patch.object(
            healthcheck,
            "open_readonly_database",
            side_effect=PermissionError("synthetic access error"),
        ):
            results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertEqual(self.result(results, "sqlite_schema")["status"], healthcheck.STATUS_CRITICAL)

    def test_database_query_failure_returns_unknown_freshness(self):
        self.create_database()
        connection = healthcheck.open_readonly_database(self.database)
        proxy = mock.Mock(wraps=connection)
        execute = connection.execute

        def fail_freshness_query(statement, *parameters):
            if "MAX(timestamp_15min)" in statement:
                raise sqlite3.OperationalError("synthetic query failure")
            return execute(statement, *parameters)

        proxy.execute.side_effect = fail_freshness_query
        proxy.close.side_effect = connection.close
        with mock.patch.object(healthcheck, "open_readonly_database", return_value=proxy):
            results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertEqual(
            self.result(results, "maws55_freshness")["status"],
            healthcheck.STATUS_UNKNOWN,
        )

    def test_quick_check_can_be_disabled(self):
        self.create_database()
        results = healthcheck.inspect_database(
            self.database,
            now=self.now,
            run_quick_check=False,
        )
        self.assertEqual(
            self.result(results, "sqlite_quick_check")["status"],
            healthcheck.STATUS_UNKNOWN,
        )
        self.assertIn("desativada", self.result(results, "sqlite_quick_check")["message"])

    def test_quick_check_non_ok_result_is_critical(self):
        self.create_database()
        with mock.patch.object(healthcheck, "_run_quick_check", return_value=["synthetic error"]):
            results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertEqual(
            self.result(results, "sqlite_quick_check")["status"],
            healthcheck.STATUS_CRITICAL,
        )

    def test_empty_database_tables_return_unknown_measurement_statuses(self):
        self.create_database(timestamp=None, ingestion_status=None)
        results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertEqual(self.result(results, "maws55_freshness")["status"], healthcheck.STATUS_UNKNOWN)
        self.assertEqual(self.result(results, "latest_ingestion")["status"], healthcheck.STATUS_UNKNOWN)
        self.assertEqual(self.result(results, "alarm_history")["details"]["quantidade"], 0)

    def test_latest_ingestion_failure_is_warning(self):
        self.create_database(ingestion_status="erro")
        results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertEqual(self.result(results, "latest_ingestion")["status"], healthcheck.STATUS_WARNING)

    def test_acquisition_task_uses_last_result_and_freshness(self):
        snapshot = {
            "exists": True,
            "enabled": True,
            "trigger_count": 1,
            "last_run": (self.now - timedelta(minutes=30)).isoformat(),
            "last_result": 0,
            "next_run": (self.now + timedelta(minutes=15)).isoformat(),
        }
        result = healthcheck.check_acquisition_task(snapshot, now=self.now)
        self.assertEqual(result["status"], healthcheck.STATUS_OK)
        snapshot["last_result"] = 1
        self.assertEqual(
            healthcheck.check_acquisition_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_CRITICAL,
        )
        snapshot["last_run"] = None
        snapshot["last_result"] = 267011
        self.assertEqual(
            healthcheck.check_acquisition_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_UNKNOWN,
        )

    def test_acquisition_task_old_run_uses_freshness_boundaries(self):
        snapshot = {
            "exists": True,
            "enabled": True,
            "trigger_count": 1,
            "last_result": 0,
            "last_run": (self.now - timedelta(minutes=45)).isoformat(),
        }
        self.assertEqual(
            healthcheck.check_acquisition_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_WARNING,
        )
        snapshot["last_run"] = (self.now - timedelta(minutes=61)).isoformat()
        self.assertEqual(
            healthcheck.check_acquisition_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_CRITICAL,
        )

    def test_missing_scheduled_tasks_are_critical(self):
        snapshot = {
            "exists": False,
            "enabled": False,
            "trigger_count": 0,
        }
        self.assertEqual(
            healthcheck.check_acquisition_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_CRITICAL,
        )
        self.assertEqual(
            healthcheck.check_alarm_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_CRITICAL,
        )

    def test_alarm_task_zero_result_without_scheduled_trigger_is_unknown(self):
        snapshot = {
            "exists": True,
            "enabled": True,
            "trigger_count": 1,
            "last_run": self.now.isoformat(),
            "last_result": 0,
            "event_log_available": True,
            "scheduled_trigger": False,
        }
        result = healthcheck.check_alarm_task(snapshot, now=self.now)
        self.assertEqual(result["status"], healthcheck.STATUS_UNKNOWN)
        self.assertIn("não comprova", result["message"])
        snapshot["last_run"] = None
        snapshot["last_result"] = 267011
        self.assertEqual(
            healthcheck.check_alarm_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_UNKNOWN,
        )

    def test_alarm_task_requires_correlated_scheduled_trigger(self):
        snapshot = {
            "exists": True,
            "enabled": True,
            "trigger_count": 1,
            "last_run": self.now.isoformat(),
            "last_result": 0,
            "event_log_available": True,
            "scheduled_trigger": True,
            "scheduled_trigger_time": (self.now - timedelta(minutes=1)).isoformat(),
        }
        self.assertEqual(
            healthcheck.check_alarm_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_OK,
        )
        snapshot["scheduled_trigger_time"] = (self.now - timedelta(minutes=6)).isoformat()
        self.assertEqual(
            healthcheck.check_alarm_task(snapshot, now=self.now)["status"],
            healthcheck.STATUS_UNKNOWN,
        )

    def test_alarm_log_parses_success_failure_and_missing_file(self):
        log = self.root / "alarm.log"
        self.assertEqual(healthcheck.check_alarm_log(log)["status"], healthcheck.STATUS_UNKNOWN)
        log.write_text(
            "Inicio: 17/12/2026 09:40:00,00\n"
            "Fim: 17/12/2026 09:40:01,00\n"
            "Codigo de saida: 0\n",
            encoding="utf-8",
        )
        self.assertEqual(healthcheck.check_alarm_log(log)["status"], healthcheck.STATUS_OK)
        log.write_text(
            "Inicio: 17/12/2026 09:40:00,00\n"
            "Fim: 17/12/2026 09:40:01,00\n"
            "Codigo de saida: 1\n",
            encoding="utf-8",
        )
        self.assertEqual(healthcheck.check_alarm_log(log)["status"], healthcheck.STATUS_CRITICAL)
        log.write_text("Inicio: 17/12/2026 09:40:00,00\nERRO: synthetic\n", encoding="utf-8")
        self.assertEqual(healthcheck.check_alarm_log(log)["status"], healthcheck.STATUS_CRITICAL)

    def test_disk_thresholds_and_unavailable_volume(self):
        usage = type("Usage", (), {"total": 1000, "used": 790, "free": 210})()
        with mock.patch.object(healthcheck.shutil, "disk_usage", return_value=usage):
            self.assertEqual(
                healthcheck.check_disk_usage(self.root, 20, 10)["status"],
                healthcheck.STATUS_OK,
            )
        usage = type("Usage", (), {"total": 1000, "used": 800, "free": 200})()
        with mock.patch.object(healthcheck.shutil, "disk_usage", return_value=usage):
            self.assertEqual(
                healthcheck.check_disk_usage(self.root, 20, 10)["status"],
                healthcheck.STATUS_WARNING,
            )
        usage = type("Usage", (), {"total": 1000, "used": 910, "free": 90})()
        with mock.patch.object(healthcheck.shutil, "disk_usage", return_value=usage):
            self.assertEqual(
                healthcheck.check_disk_usage(self.root, 20, 10)["status"],
                healthcheck.STATUS_CRITICAL,
            )
        with mock.patch.object(healthcheck.shutil, "disk_usage", side_effect=OSError):
            self.assertEqual(
                healthcheck.check_disk_usage(self.root)["status"],
                healthcheck.STATUS_UNKNOWN,
            )

    def test_dashboard_endpoint_is_unknown_unless_local_url_is_given(self):
        self.assertEqual(
            healthcheck.check_dashboard_endpoint(None)["status"],
            healthcheck.STATUS_UNKNOWN,
        )
        with mock.patch.object(healthcheck, "urlopen") as request:
            result = healthcheck.check_dashboard_endpoint("https://example.com/health")
        self.assertEqual(result["status"], healthcheck.STATUS_UNKNOWN)
        request.assert_not_called()

    def test_dashboard_local_endpoint_response_and_timeout(self):
        response = mock.MagicMock()
        response.__enter__.return_value.getcode.return_value = 200
        with mock.patch.object(healthcheck, "urlopen", return_value=response):
            self.assertEqual(
                healthcheck.check_dashboard_endpoint("http://127.0.0.1:8501/health")["status"],
                healthcheck.STATUS_OK,
            )
        with mock.patch.object(healthcheck, "urlopen", side_effect=TimeoutError):
            self.assertEqual(
                healthcheck.check_dashboard_endpoint("http://localhost:8501/health")["status"],
                healthcheck.STATUS_WARNING,
            )
        response.__enter__.return_value.getcode.return_value = 503
        with mock.patch.object(healthcheck, "urlopen", return_value=response):
            self.assertEqual(
                healthcheck.check_dashboard_endpoint("http://localhost:8501/health")["status"],
                healthcheck.STATUS_WARNING,
            )

    def test_scheduled_task_query_is_read_only_and_parses_snapshot(self):
        task = {
            "name": healthcheck.ALARM_TASK,
            "exists": True,
            "enabled": True,
            "trigger_count": 1,
            "last_run": self.now.isoformat(),
            "last_result": 0,
            "event_log_available": True,
            "scheduled_trigger": False,
        }
        acquisition_task = {
            "name": healthcheck.ACQUISITION_TASK,
            "exists": True,
            "enabled": True,
            "trigger_count": 1,
        }
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps({"tasks": [acquisition_task, task]}),
            stderr="",
        )
        with mock.patch.object(healthcheck.os, "name", "nt"):
            with mock.patch.object(healthcheck.shutil, "which", return_value="powershell.exe"):
                with mock.patch.object(
                    healthcheck.subprocess,
                    "run",
                    return_value=completed,
                ) as run:
                    result = healthcheck.query_scheduled_tasks()
        self.assertEqual(result[healthcheck.ALARM_TASK]["last_result"], 0)
        script = run.call_args[0][0][-1]
        self.assertIn("Get-ScheduledTask", script)
        for forbidden in (
            "Start-ScheduledTask",
            "Register-ScheduledTask",
            "Set-ScheduledTask",
            "Unregister-ScheduledTask",
        ):
            self.assertNotIn(forbidden, script)

    def test_alarm_history_count_is_read_without_creating_events(self):
        self.create_database()
        connection = sqlite3.connect(str(self.database))
        connection.execute("INSERT INTO historico_alarmes(criado_em) VALUES ('2026-12-17 09:00:00')")
        connection.commit()
        connection.close()
        results = healthcheck.inspect_database(self.database, now=self.now)
        self.assertEqual(
            self.result(results, "alarm_history")["details"]["quantidade"],
            1,
        )

    def test_status_aggregation_and_exit_codes(self):
        self.assertEqual(healthcheck.aggregate_status([healthcheck.STATUS_OK]), healthcheck.STATUS_OK)
        self.assertEqual(
            healthcheck.aggregate_status([healthcheck.STATUS_UNKNOWN, healthcheck.STATUS_WARNING]),
            healthcheck.STATUS_WARNING,
        )
        self.assertEqual(
            healthcheck.aggregate_status([healthcheck.STATUS_CRITICAL, healthcheck.STATUS_WARNING]),
            healthcheck.STATUS_CRITICAL,
        )
        self.assertEqual(healthcheck.exit_code(healthcheck.STATUS_OK), 0)
        self.assertEqual(healthcheck.exit_code(healthcheck.STATUS_UNKNOWN), 1)
        self.assertEqual(healthcheck.exit_code(healthcheck.STATUS_CRITICAL), 2)

    def test_cli_json_uses_temporary_database_and_returns_aggregate_code(self):
        self.create_database(timestamp=self.now.isoformat())
        output = tempfile.TemporaryFile(mode="w+t", encoding="utf-8")
        with mock.patch.object(healthcheck, "query_scheduled_tasks", side_effect=OSError):
            with mock.patch("sys.stdout", output):
                code = healthcheck.main(
                    [
                        "--database",
                        str(self.database),
                        "--skip-quick-check",
                        "--json",
                        "--acquisition-log",
                        str(self.root / "missing-acquisition.log"),
                        "--alarm-log",
                        str(self.root / "missing-alarm.log"),
                    ]
                )
        output.seek(0)
        report = json.loads(output.read())
        output.close()
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], healthcheck.STATUS_UNKNOWN)
        self.assertIn("checked_at_utc", report)

    def test_cli_exit_codes_match_each_aggregate_status(self):
        expected_codes = {
            healthcheck.STATUS_OK: 0,
            healthcheck.STATUS_WARNING: 1,
            healthcheck.STATUS_UNKNOWN: 1,
            healthcheck.STATUS_CRITICAL: 2,
        }
        for status, expected_code in expected_codes.items():
            report = {
                "checked_at_utc": "2026-12-17T12:48:00Z",
                "status": status,
                "checks": [],
            }
            output = io.StringIO()
            with self.subTest(status=status):
                with mock.patch.object(healthcheck, "run_healthcheck", return_value=report):
                    with mock.patch("sys.stdout", output):
                        code = healthcheck.main(["--json"])
                self.assertEqual(code, expected_code)
                self.assertEqual(json.loads(output.getvalue())["status"], status)

    def test_cli_rejects_invalid_thresholds_without_checking_a_database(self):
        error = io.StringIO()
        with mock.patch("sys.stderr", error):
            code = healthcheck.main(
                ["--warning-minutes", "30", "--critical-minutes", "30"]
            )
        self.assertEqual(code, 2)
        self.assertIn("Configuração inválida", error.getvalue())


if __name__ == "__main__":
    unittest.main()
