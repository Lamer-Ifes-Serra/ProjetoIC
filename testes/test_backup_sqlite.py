import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from app import backup_sqlite


class BackupSqliteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "source.db"
        self.destination_directory = self.root / "backups"
        self.destination_directory.mkdir()
        self.operational_data = self.root / "operational" / "dados"
        self.operational_data.mkdir(parents=True)
        self.data_directory_patch = mock.patch.object(
            backup_sqlite,
            "OPERATIONAL_DATA_DIR",
            self.operational_data,
        )
        self.data_directory_patch.start()
        self.create_database()

    def tearDown(self):
        self.data_directory_patch.stop()
        self.temporary_directory.cleanup()

    def create_database(self, rows=1, wal=False):
        with closing(sqlite3.connect(str(self.source))) as connection:
            if wal:
                connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                "CREATE TABLE readings (id INTEGER PRIMARY KEY, value TEXT NOT NULL)"
            )
            connection.executemany(
                "INSERT INTO readings(value) VALUES (?)",
                [("synthetic-{}".format(index),) for index in range(rows)],
            )
            connection.execute("PRAGMA user_version = 10")
            connection.commit()

    def destination_template(self, name="backup.db"):
        return self.destination_directory / name

    def run_backup(self, destination=None, **options):
        return backup_sqlite.create_backup(
            self.source,
            destination or self.destination_template(),
            **options
        )

    def readonly_connection(self, path):
        return backup_sqlite._open_readonly_connection(Path(path), 2)

    def test_backup_is_verified_and_preserves_source_data(self):
        source_digest_before = hashlib.sha256(self.source.read_bytes()).hexdigest()
        with closing(self.readonly_connection(self.source)) as connection:
            journal_mode_before = connection.execute("PRAGMA journal_mode").fetchone()[0]

        result = self.run_backup(identifier="manual-01")

        self.assertEqual(result["status"], backup_sqlite.STATUS_OK)
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["schema_version"], 10)
        self.assertEqual(result["quick_check"], "ok")
        self.assertGreater(result["size_bytes"], 0)
        self.assertRegex(result["sha256"], r"^[0-9a-f]{64}$")
        self.assertIn("_manual-01_", Path(result["destination"]).name)
        self.assertRegex(
            Path(result["destination"]).name,
            r"^\w+_backup_\d{8}T\d{12}Z_manual-01_[0-9a-f]{12}\.db$",
        )
        self.assertEqual(
            hashlib.sha256(Path(result["destination"]).read_bytes()).hexdigest(),
            result["sha256"],
        )
        self.assertEqual(
            hashlib.sha256(self.source.read_bytes()).hexdigest(),
            source_digest_before,
        )
        with closing(self.readonly_connection(self.source)) as connection:
            self.assertEqual(
                connection.execute("PRAGMA journal_mode").fetchone()[0],
                journal_mode_before,
            )
        with closing(self.readonly_connection(result["destination"])) as connection:
            self.assertEqual(
                connection.execute("SELECT value FROM readings").fetchall(),
                [("synthetic-0",)],
            )

    def test_source_connection_is_read_only_and_query_only(self):
        with closing(self.readonly_connection(self.source)) as connection:
            self.assertEqual(connection.execute("PRAGMA query_only").fetchone()[0], 1)
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute("INSERT INTO readings(value) VALUES ('blocked')")

    def test_missing_source_is_validation_error_and_creates_no_backup(self):
        missing = self.root / "missing.db"
        result = backup_sqlite.create_backup(
            missing,
            self.destination_template(),
        )
        self.assertEqual(result["status"], backup_sqlite.STATUS_VALIDATION_ERROR)
        self.assertEqual(result["exit_code"], 1)
        self.assertEqual(list(self.destination_directory.iterdir()), [])

    def test_existing_destination_is_never_overwritten(self):
        existing = self.destination_template()
        existing.write_bytes(b"keep this file")
        result = self.run_backup(destination=existing)
        self.assertEqual(result["status"], backup_sqlite.STATUS_VALIDATION_ERROR)
        self.assertEqual(existing.read_bytes(), b"keep this file")

    def test_source_and_destination_cannot_be_the_same_path(self):
        result = self.run_backup(destination=self.source)
        self.assertEqual(result["status"], backup_sqlite.STATUS_VALIDATION_ERROR)
        self.assertIn("mesmo arquivo", result["error_message"])

    def test_destination_inside_operational_data_directory_is_rejected(self):
        destination = self.operational_data / "backup.db"
        result = self.run_backup(destination=destination)
        self.assertEqual(result["status"], backup_sqlite.STATUS_VALIDATION_ERROR)
        self.assertIn("dados/", result["error_message"])
        self.assertFalse(destination.exists())

    def test_invalid_sqlite_source_fails_without_publishing(self):
        invalid_source = self.root / "invalid.db"
        invalid_source.write_text("not a SQLite database", encoding="ascii")
        result = backup_sqlite.create_backup(
            invalid_source,
            self.destination_template(),
        )
        self.assertEqual(result["status"], backup_sqlite.STATUS_FAILURE)
        self.assertEqual(result["exit_code"], 2)
        self.assertFalse(list(self.destination_directory.glob("*.db")))
        self.assertEqual(list(self.destination_directory.iterdir()), [])

    def test_backup_failure_removes_only_its_temporary_file(self):
        with mock.patch.object(
            backup_sqlite,
            "_run_sqlite_backup",
            side_effect=sqlite3.OperationalError("simulated backup failure"),
        ):
            result = self.run_backup()
        self.assertEqual(result["status"], backup_sqlite.STATUS_FAILURE)
        self.assertEqual(result["exit_code"], 2)
        self.assertIn("simulated backup failure", result["error_message"])
        self.assertEqual(list(self.destination_directory.iterdir()), [])

    def test_quick_check_failure_prevents_publication_and_cleans_temporary(self):
        with mock.patch.object(backup_sqlite, "_run_quick_check", return_value=["corrupt"]):
            result = self.run_backup()
        self.assertEqual(result["status"], backup_sqlite.STATUS_FAILURE)
        self.assertEqual(result["exit_code"], 2)
        self.assertIsNone(result["sha256"])
        self.assertEqual(list(self.destination_directory.iterdir()), [])

    def test_schema_version_is_preserved_and_reported(self):
        result = self.run_backup()
        self.assertEqual(result["schema_version"], 10)
        with closing(self.readonly_connection(result["destination"])) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 10)

    def test_temporary_file_permission_error_is_reported(self):
        with mock.patch.object(
            backup_sqlite.tempfile,
            "NamedTemporaryFile",
            side_effect=PermissionError("simulated denied access"),
        ):
            result = self.run_backup()
        self.assertEqual(result["status"], backup_sqlite.STATUS_FAILURE)
        self.assertEqual(result["exit_code"], 2)
        self.assertIn("simulated denied access", result["error_message"])
        self.assertEqual(list(self.destination_directory.iterdir()), [])

    def test_invalid_backup_options_are_validation_errors(self):
        for options in (
            {"pages": 0},
            {"timeout": 0},
            {"retry_interval": -1},
            {"timeout": 10**400},
            {"identifier": "../escape"},
        ):
            with self.subTest(options=options):
                result = self.run_backup(**options)
                self.assertEqual(result["status"], backup_sqlite.STATUS_VALIDATION_ERROR)
                self.assertEqual(result["exit_code"], 1)

    def test_reexecution_uses_distinct_names_without_overwriting(self):
        first = self.run_backup()
        first_path = Path(first["destination"])
        first_bytes = first_path.read_bytes()
        second = self.run_backup()
        self.assertEqual(first["status"], backup_sqlite.STATUS_OK)
        self.assertEqual(second["status"], backup_sqlite.STATUS_OK)
        self.assertNotEqual(first_path, Path(second["destination"]))
        self.assertEqual(first_path.read_bytes(), first_bytes)
        self.assertEqual(len(list(self.destination_directory.glob("*.db"))), 2)

    def test_windows_path_case_is_normalized(self):
        upper_source = Path(str(self.source).upper())
        result = self.run_backup(destination=upper_source)
        self.assertEqual(result["status"], backup_sqlite.STATUS_VALIDATION_ERROR)
        self.assertIn("mesmo arquivo", result["error_message"])

    def test_destination_symlink_to_source_is_rejected_when_supported(self):
        link = self.destination_template("source-link.db")
        source_digest_before = hashlib.sha256(self.source.read_bytes()).hexdigest()
        try:
            os.symlink(self.source, link)
        except (OSError, NotImplementedError) as error:
            self.skipTest("Symlink creation unavailable: {}".format(error))
        result = self.run_backup(destination=link)
        self.assertEqual(result["status"], backup_sqlite.STATUS_VALIDATION_ERROR)
        self.assertEqual(
            hashlib.sha256(self.source.read_bytes()).hexdigest(),
            source_digest_before,
        )

    def test_destination_directory_symlink_into_data_is_rejected_when_supported(self):
        link_directory = self.root / "backups-link"
        try:
            os.symlink(self.operational_data, link_directory, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest("Directory symlink creation unavailable: {}".format(error))
        result = self.run_backup(destination=link_directory / "backup.db")
        self.assertEqual(result["status"], backup_sqlite.STATUS_VALIDATION_ERROR)
        self.assertFalse((self.operational_data / "backup.db").exists())

    def test_cli_json_success_and_exit_code(self):
        from io import StringIO

        output = StringIO()
        with mock.patch("sys.stdout", output):
            code = backup_sqlite.main(
                [
                    "--source",
                    str(self.source),
                    "--dest",
                    str(self.destination_template()),
                    "--json",
                ]
            )
        report = json.loads(output.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], backup_sqlite.STATUS_OK)
        self.assertEqual(report["quick_check"], "ok")
        self.assertIn("started_at_utc", report)
        self.assertIn("finished_at_utc", report)
        self.assertIn("duration_seconds", report)

    def test_cli_validation_and_backup_failure_exit_codes(self):
        from io import StringIO

        with mock.patch("sys.stderr", StringIO()):
            with self.assertRaises(SystemExit) as missing_arguments:
                backup_sqlite.main([])
        self.assertEqual(missing_arguments.exception.code, 1)

        with mock.patch("sys.stdout", StringIO()):
            validation_code = backup_sqlite.main(
                [
                    "--source",
                    str(self.root / "missing.db"),
                    "--dest",
                    str(self.destination_template()),
                    "--json",
                ]
            )
        self.assertEqual(validation_code, 1)

        with mock.patch.object(
            backup_sqlite,
            "_run_sqlite_backup",
            side_effect=sqlite3.OperationalError("simulated failure"),
        ), mock.patch("sys.stdout", StringIO()):
            failure_code = backup_sqlite.main(
                [
                    "--source",
                    str(self.source),
                    "--dest",
                    str(self.destination_template()),
                    "--json",
                ]
            )
        self.assertEqual(failure_code, 2)

    def test_concurrent_writer_and_backup_produce_valid_snapshot(self):
        self.source.unlink()
        self.create_database(rows=200, wal=True)
        writer_errors = []
        writer_finished = threading.Event()
        sqlite_backup_method = sqlite3.Connection.backup

        def writer():
            try:
                with closing(sqlite3.connect(str(self.source), timeout=3)) as connection:
                    connection.execute(
                        "INSERT INTO readings(value) VALUES ('concurrent-commit')"
                    )
                    connection.commit()
            except sqlite3.Error as error:
                writer_errors.append(error)
            finally:
                writer_finished.set()

        def backup_with_concurrent_writer(source_connection, destination_connection, pages, sleep):
            triggered = [False]

            def progress(status, remaining, total):
                if remaining > 0 and not triggered[0]:
                    triggered[0] = True
                    thread = threading.Thread(target=writer)
                    thread.start()
                    if not writer_finished.wait(timeout=5):
                        raise sqlite3.OperationalError("concurrent writer timed out")
                    thread.join(timeout=1)

            sqlite_backup_method(
                source_connection,
                destination_connection,
                pages=1,
                progress=progress,
                sleep=sleep,
            )

        with mock.patch.object(
            backup_sqlite,
            "_run_sqlite_backup",
            side_effect=backup_with_concurrent_writer,
        ):
            result = self.run_backup(pages=1, retry_interval=0.01)

        self.assertEqual(result["status"], backup_sqlite.STATUS_OK)
        self.assertEqual(writer_errors, [])
        self.assertTrue(writer_finished.is_set())
        with closing(self.readonly_connection(self.source)) as source_connection:
            source_rows = source_connection.execute(
                "SELECT COUNT(*) FROM readings"
            ).fetchone()[0]
            source_marker = source_connection.execute(
                "SELECT COUNT(*) FROM readings WHERE value = 'concurrent-commit'"
            ).fetchone()[0]
        with closing(self.readonly_connection(result["destination"])) as backup_connection:
            self.assertEqual(
                backup_connection.execute("PRAGMA quick_check").fetchone()[0],
                "ok",
            )
            self.assertEqual(
                backup_connection.execute("SELECT COUNT(*) FROM readings").fetchone()[0],
                source_rows,
            )
            self.assertEqual(
                backup_connection.execute(
                    "SELECT COUNT(*) FROM readings WHERE value = 'concurrent-commit'"
                ).fetchone()[0],
                source_marker,
            )
        self.assertEqual(source_marker, 1)


if __name__ == "__main__":
    unittest.main()
