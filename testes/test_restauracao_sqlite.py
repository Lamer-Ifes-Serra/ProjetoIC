import hashlib
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from app import backup_sqlite


class RestoreValidationError(ValueError):
    pass


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_backup_to_isolated_path(backup_path, destination_path):
    source = Path(backup_path).resolve(strict=True)
    destination = Path(destination_path).resolve(strict=False)
    if os.path.normcase(str(source)) == os.path.normcase(str(destination)):
        raise ValueError("Origem e destino da restauração são o mesmo arquivo.")
    if not source.is_file() or source.stat().st_size <= 0:
        raise RestoreValidationError("Backup ausente ou vazio.")
    if os.path.lexists(str(destination)):
        raise FileExistsError("O destino de restauração já existe.")
    if not destination.parent.is_dir():
        raise FileNotFoundError("O diretório temporário de restauração não existe.")

    created = False
    try:
        with source.open("rb") as source_file:
            with destination.open("xb") as destination_file:
                created = True
                shutil.copyfileobj(source_file, destination_file)
    except OSError:
        if created:
            destination.unlink()
        raise
    return destination


def _database_manifest(path, expected_version, expected_tables, expected_sha256=None):
    database = Path(path)
    if not database.is_file() or database.stat().st_size <= 0:
        raise RestoreValidationError("Arquivo de backup ausente ou vazio.")
    if expected_sha256 is not None and _sha256(database) != expected_sha256:
        raise RestoreValidationError("SHA-256 do arquivo restaurado não corresponde ao esperado.")
    uri = database.resolve().as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as connection:
            connection.execute("PRAGMA query_only=ON")
            if connection.execute("PRAGMA query_only").fetchone()[0] != 1:
                raise RestoreValidationError("A conexão restaurada não está em modo query_only.")
            integrity = [row[0] for row in connection.execute("PRAGMA integrity_check")]
            if integrity != ["ok"]:
                raise RestoreValidationError(
                    "integrity_check não retornou somente 'ok': {!r}".format(integrity)
                )
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version != expected_version:
                raise RestoreValidationError(
                    "Versão de schema inesperada: {} != {}.".format(version, expected_version)
                )
            objects = connection.execute(
                """SELECT type, name, tbl_name, sql
                   FROM sqlite_master
                   WHERE type IN ('table', 'index', 'view', 'trigger')
                     AND name NOT LIKE 'sqlite_%'
                   ORDER BY type, name"""
            ).fetchall()
            tables = sorted(
                name for kind, name, _, _ in objects if kind == "table"
            )
            if tables != sorted(expected_tables):
                raise RestoreValidationError(
                    "Tabelas divergentes: {!r} != {!r}.".format(
                        tables,
                        sorted(expected_tables),
                    )
                )
            table_rows = {}
            for table in tables:
                quoted_table = table.replace('"', '""')
                table_rows[table] = connection.execute(
                    'SELECT * FROM "{}" ORDER BY rowid'.format(quoted_table)
                ).fetchall()
            return {
                "integrity_check": integrity[0],
                "user_version": version,
                "objects": objects,
                "tables": tables,
                "counts": {table: len(rows) for table, rows in table_rows.items()},
                "rows": table_rows,
            }
    except sqlite3.Error as error:
        raise RestoreValidationError("SQLite rejeitou o backup: {}".format(error)) from error


class SqliteRestoreValidationTests(unittest.TestCase):
    def setUp(self):
        self.source_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.source_directory.name)
        self.source = self.root / "synthetic_source.db"
        self.backup_directory = self.root / "backups"
        self.backup_directory.mkdir()
        self.create_synthetic_database(self.source)

    def tearDown(self):
        self.source_directory.cleanup()

    def create_synthetic_database(self, path, wal=False, large_rows=False):
        with closing(sqlite3.connect(str(path))) as connection:
            if wal:
                connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE readings (
                    id INTEGER PRIMARY KEY,
                    observed_at TEXT,
                    nullable_value TEXT,
                    whole_value INTEGER,
                    real_value REAL,
                    label TEXT NOT NULL,
                    payload BLOB
                );
                CREATE INDEX idx_readings_observed_at ON readings(observed_at);
                CREATE TABLE asset_metadata (
                    asset_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    metadata_json TEXT
                );
                """
            )
            if large_rows:
                connection.executemany(
                    "INSERT INTO readings(observed_at, whole_value, real_value, label, payload) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [
                        (
                            "2026-12-18T08:{:02d}:00-03:00".format(index % 60),
                            index,
                            index / 10,
                            "synthetic-{}".format(index),
                            bytes([index % 256]) * 4096,
                        )
                        for index in range(240)
                    ],
                )
            else:
                connection.executemany(
                    """INSERT INTO readings
                       (observed_at, nullable_value, whole_value, real_value, label, payload)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    [
                        (
                            "2026-12-18T08:00:00-03:00",
                            None,
                            0,
                            12.5,
                            "Serra café ⚡",
                            b"\x00\xff\x10",
                        ),
                        (
                            None,
                            "valor presente",
                            -7,
                            -0.125,
                            "雪と太陽",
                            b"\x10\x20\x30",
                        ),
                    ],
                )
                connection.execute(
                    "INSERT INTO asset_metadata VALUES (?, ?, ?)",
                    (
                        "usina-phb",
                        "Usina PHB",
                        '{"unidade":"IFES","confirmado":false}',
                    ),
                )
            connection.execute("PRAGMA user_version=42")
            connection.commit()

    def destination_template(self, name="restore_case.db"):
        return self.backup_directory / name

    def make_backup(self, source=None, template=None, **options):
        return backup_sqlite.create_backup(
            source or self.source,
            template or self.destination_template(),
            identifier="e4-4",
            **options
        )

    def test_backup_restores_schema_indexes_counts_values_hash_and_source(self):
        source_before = _database_manifest(
            self.source,
            expected_version=42,
            expected_tables=("readings", "asset_metadata"),
        )
        source_size_before = self.source.stat().st_size
        source_hash_before = _sha256(self.source)

        backup_result = self.make_backup()

        self.assertEqual(backup_result["status"], backup_sqlite.STATUS_OK)
        self.assertEqual(backup_result["quick_check"], "ok")
        self.assertEqual(backup_result["schema_version"], 42)
        self.assertGreater(backup_result["size_bytes"], 0)
        backup_path = Path(backup_result["destination"])
        self.assertTrue(backup_path.is_file())
        self.assertEqual(_sha256(backup_path), backup_result["sha256"])
        backup_manifest = _database_manifest(
            backup_path,
            expected_version=42,
            expected_tables=("readings", "asset_metadata"),
        )
        self.assertEqual(backup_manifest, source_before)

        with tempfile.TemporaryDirectory() as restore_directory:
            restore_path = Path(restore_directory) / "restored.db"
            started_at = time.perf_counter()
            restored_path = _copy_backup_to_isolated_path(backup_path, restore_path)
            restore_manifest = _database_manifest(
                restored_path,
                expected_version=42,
                expected_tables=("readings", "asset_metadata"),
                expected_sha256=backup_result["sha256"],
            )
            restore_duration = time.perf_counter() - started_at
            self.assertGreaterEqual(restore_duration, 0)
            self.assertEqual(restore_manifest["integrity_check"], "ok")
            self.assertEqual(restore_manifest, backup_manifest)
            self.assertEqual(_sha256(restored_path), backup_result["sha256"])

        source_after = _database_manifest(
            self.source,
            expected_version=42,
            expected_tables=("readings", "asset_metadata"),
        )
        self.assertEqual(source_after, source_before)
        self.assertEqual(self.source.stat().st_size, source_size_before)
        self.assertEqual(_sha256(self.source), source_hash_before)

    def test_byte_change_in_separate_copy_is_detected_by_sha256(self):
        result = self.make_backup()
        backup_path = Path(result["destination"])
        with tempfile.TemporaryDirectory() as restore_directory:
            altered = Path(restore_directory) / "altered.db"
            shutil.copyfile(backup_path, altered)
            contents = bytearray(altered.read_bytes())
            contents[-1] ^= 0x01
            altered.write_bytes(contents)
            self.assertNotEqual(_sha256(altered), result["sha256"])
            self.assertEqual(_sha256(backup_path), result["sha256"])
            with self.assertRaises(RestoreValidationError):
                _database_manifest(
                    altered,
                    expected_version=42,
                    expected_tables=("readings", "asset_metadata"),
                    expected_sha256=result["sha256"],
                )

    def test_empty_truncated_and_invalid_files_are_rejected(self):
        result = self.make_backup()
        valid_backup = Path(result["destination"])
        with tempfile.TemporaryDirectory() as invalid_directory:
            invalid_root = Path(invalid_directory)
            empty = invalid_root / "empty.db"
            empty.write_bytes(b"")
            invalid = invalid_root / "invalid.db"
            invalid.write_bytes(b"not a SQLite database")
            truncated = invalid_root / "truncated.db"
            shutil.copyfile(valid_backup, truncated)
            with truncated.open("r+b") as database_file:
                database_file.truncate(max(1, truncated.stat().st_size // 3))

            for candidate in (empty, truncated, invalid):
                with self.subTest(candidate=candidate.name):
                    with self.assertRaises(RestoreValidationError):
                        _database_manifest(
                            candidate,
                            expected_version=42,
                            expected_tables=("readings", "asset_metadata"),
                        )

    def test_missing_backup_is_rejected(self):
        with self.assertRaises((FileNotFoundError, RestoreValidationError)):
            _database_manifest(
                self.root / "missing.db",
                expected_version=42,
                expected_tables=("readings", "asset_metadata"),
            )
        with self.assertRaises(FileNotFoundError):
            _copy_backup_to_isolated_path(
                self.root / "missing.db",
                self.root / "restore.db",
            )

    def test_restore_refuses_existing_or_same_destination(self):
        result = self.make_backup()
        backup_path = Path(result["destination"])
        with tempfile.TemporaryDirectory() as restore_directory:
            existing = Path(restore_directory) / "existing.db"
            existing.write_bytes(b"preserve")
            with self.assertRaises(FileExistsError):
                _copy_backup_to_isolated_path(backup_path, existing)
            self.assertEqual(existing.read_bytes(), b"preserve")
            with self.assertRaises(ValueError):
                _copy_backup_to_isolated_path(backup_path, backup_path)

    def test_restore_permission_failure_does_not_replace_destination(self):
        result = self.make_backup()
        backup_path = Path(result["destination"])
        with tempfile.TemporaryDirectory() as restore_directory:
            destination = Path(restore_directory) / "restore.db"
            original_open = Path.open

            def deny_destination_write(path, mode="r", *args, **kwargs):
                if path == destination and mode == "xb":
                    raise PermissionError("simulated restore permission failure")
                return original_open(path, mode, *args, **kwargs)

            with mock.patch.object(Path, "open", new=deny_destination_write):
                with self.assertRaises(PermissionError):
                    _copy_backup_to_isolated_path(backup_path, destination)
            self.assertFalse(destination.exists())

    def test_concurrent_backup_can_be_restored_as_a_consistent_snapshot(self):
        concurrent_source = self.root / "concurrent_source.db"
        self.create_synthetic_database(concurrent_source, wal=True, large_rows=True)
        writer_errors = []
        writer_finished = threading.Event()
        sqlite_backup_method = sqlite3.Connection.backup

        def writer():
            try:
                with closing(sqlite3.connect(str(concurrent_source), timeout=3)) as connection:
                    connection.execute(
                        """INSERT INTO readings
                           (observed_at, whole_value, real_value, label, payload)
                           VALUES (?, ?, ?, ?, ?)""",
                        (
                            "2026-12-18T08:44:00-03:00",
                            999,
                            99.9,
                            "committed-during-backup",
                            b"concurrent",
                        ),
                    )
                    connection.commit()
            except sqlite3.Error as error:
                writer_errors.append(error)
            finally:
                writer_finished.set()

        def backup_during_write(source_connection, destination_connection, pages, sleep):
            writer_started = [False]

            def progress(status, remaining, total):
                if remaining > 0 and not writer_started[0]:
                    writer_started[0] = True
                    thread = threading.Thread(target=writer)
                    thread.start()
                    if not writer_finished.wait(timeout=5):
                        raise sqlite3.OperationalError("Concurrent writer timed out.")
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
            side_effect=backup_during_write,
        ):
            result = self.make_backup(
                source=concurrent_source,
                template=self.destination_template("concurrent.db"),
                pages=1,
                retry_interval=0.01,
            )

        self.assertEqual(result["status"], backup_sqlite.STATUS_OK)
        self.assertEqual(writer_errors, [])
        self.assertTrue(writer_finished.is_set())
        backup_path = Path(result["destination"])
        backup_manifest = _database_manifest(
            backup_path,
            expected_version=42,
            expected_tables=("readings", "asset_metadata"),
        )
        snapshot_rows = backup_manifest["counts"]["readings"]
        self.assertIn(snapshot_rows, (240, 241))
        with closing(sqlite3.connect(backup_path.resolve().as_uri() + "?mode=ro", uri=True)) as backup:
            snapshot_writer_rows = backup.execute(
                "SELECT COUNT(*) FROM readings WHERE label='committed-during-backup'"
            ).fetchone()[0]
        self.assertEqual(snapshot_writer_rows, snapshot_rows - 240)
        with closing(sqlite3.connect(concurrent_source.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            source_rows = source.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
            writer_rows = source.execute(
                "SELECT COUNT(*) FROM readings WHERE label='committed-during-backup'"
            ).fetchone()[0]
        self.assertEqual(source_rows, 241)
        self.assertEqual(writer_rows, 1)

        with tempfile.TemporaryDirectory() as restore_directory:
            restored = _copy_backup_to_isolated_path(
                backup_path,
                Path(restore_directory) / "restored-concurrent.db",
            )
            restored_manifest = _database_manifest(
                restored,
                expected_version=42,
                expected_tables=("readings", "asset_metadata"),
                expected_sha256=result["sha256"],
            )
        self.assertEqual(restored_manifest, backup_manifest)
        self.assertEqual(
            restored_manifest["counts"]["readings"],
            snapshot_rows,
        )


if __name__ == "__main__":
    unittest.main()
