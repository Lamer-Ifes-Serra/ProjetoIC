"""Create manually requested, verified SQLite backups."""

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OPERATIONAL_DATA_DIR = PROJECT_ROOT / "dados"

STATUS_OK = "OK"
STATUS_VALIDATION_ERROR = "ERRO_VALIDACAO"
STATUS_FAILURE = "FALHA"


class BackupValidationError(ValueError):
    """Raised when a source, destination, or option is unsafe."""


class BackupIntegrityError(RuntimeError):
    """Raised when the created snapshot fails validation."""


class BackupArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, "{}: error: {}\n".format(self.prog, message))


def _utc_timestamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _same_path(first, second):
    return os.path.normcase(os.path.abspath(str(first))) == os.path.normcase(
        os.path.abspath(str(second))
    )


def _is_within(candidate, directory):
    candidate_path = os.path.normcase(os.path.abspath(str(candidate)))
    directory_path = os.path.normcase(os.path.abspath(str(directory)))
    try:
        return os.path.commonpath((candidate_path, directory_path)) == directory_path
    except ValueError:
        return False


def _validate_options(pages, timeout, retry_interval, identifier):
    if isinstance(pages, bool) or not isinstance(pages, int) or pages <= 0:
        raise BackupValidationError("pages deve ser um inteiro positivo.")
    timeout_is_number = isinstance(timeout, (int, float)) and not isinstance(timeout, bool)
    if timeout_is_number:
        try:
            timeout_is_finite = math.isfinite(timeout)
        except OverflowError:
            timeout_is_finite = False
    else:
        timeout_is_finite = False
    if (
        not timeout_is_number
        or not timeout_is_finite
        or timeout <= 0
    ):
        raise BackupValidationError("timeout deve ser um número finito maior que zero.")
    retry_is_number = isinstance(retry_interval, (int, float)) and not isinstance(
        retry_interval, bool
    )
    if retry_is_number:
        try:
            retry_is_finite = math.isfinite(retry_interval)
        except OverflowError:
            retry_is_finite = False
    else:
        retry_is_finite = False
    if (
        not retry_is_number
        or not retry_is_finite
        or retry_interval < 0
    ):
        raise BackupValidationError("retry_interval deve ser um número finito não negativo.")
    if identifier is not None and (
        not isinstance(identifier, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", identifier)
    ):
        raise BackupValidationError(
            "identifier deve conter de 1 a 32 caracteres ASCII alfanuméricos, '_' ou '-'."
        )


def _resolve_paths(source, destination_template):
    try:
        source_candidate = Path(source).expanduser()
        destination_candidate = Path(destination_template).expanduser()
    except (TypeError, ValueError) as error:
        raise BackupValidationError("Origem ou destino inválido.") from error

    try:
        source_path = source_candidate.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise BackupValidationError("O arquivo de origem não existe ou não pode ser resolvido.") from error
    if not source_path.is_file():
        raise BackupValidationError("A origem deve ser um arquivo SQLite existente.")

    if destination_candidate.suffix.lower() != ".db":
        raise BackupValidationError("O destino deve ser um caminho-base terminado em .db.")
    try:
        destination_parent = destination_candidate.parent.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise BackupValidationError("O diretório de destino não existe ou não pode ser resolvido.") from error
    if not destination_parent.is_dir():
        raise BackupValidationError("O diretório pai do destino não é um diretório.")

    requested_path = destination_parent / destination_candidate.name
    if _same_path(source_path, requested_path):
        raise BackupValidationError("Origem e destino não podem ser o mesmo arquivo.")
    if os.path.lexists(str(requested_path)):
        raise BackupValidationError("O caminho de destino já existe; sobrescrita não permitida.")

    try:
        operational_data_dir = OPERATIONAL_DATA_DIR.resolve(strict=False)
    except (OSError, RuntimeError) as error:
        raise BackupValidationError("Não foi possível resolver o diretório operacional de dados.") from error
    if _is_within(destination_parent, operational_data_dir):
        raise BackupValidationError("O destino não pode ficar dentro do diretório operacional dados/.")

    return source_path, destination_parent, destination_candidate.stem


def _safe_name(value):
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("_-")
    return name or "sqlite"


def _build_final_path(destination_parent, name_prefix, identifier, started_at):
    timestamp = started_at.strftime("%Y%m%dT%H%M%S%fZ")
    unique_token = uuid.uuid4().hex[:12]
    parts = [_safe_name(name_prefix), "backup", timestamp]
    if identifier:
        parts.append(identifier)
    parts.append(unique_token)
    return destination_parent / ("_".join(parts) + ".db")


def _open_readonly_connection(path, timeout):
    uri = path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=timeout)
    try:
        connection.execute("PRAGMA query_only = ON")
        if connection.execute("PRAGMA query_only").fetchone()[0] != 1:
            raise sqlite3.OperationalError("A conexão não confirmou PRAGMA query_only=ON.")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def _run_sqlite_backup(source_connection, destination_connection, pages, retry_interval):
    source_connection.backup(
        destination_connection,
        pages=pages,
        sleep=retry_interval,
    )


def _run_quick_check(connection):
    return [row[0] for row in connection.execute("PRAGMA quick_check")]


def _sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as backup_file:
        for chunk in iter(lambda: backup_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cleanup_temporary_files(path):
    if path is None:
        return []
    errors = []
    for candidate in (
        path,
        Path(str(path) + "-journal"),
        Path(str(path) + "-wal"),
        Path(str(path) + "-shm"),
    ):
        try:
            candidate.unlink()
        except FileNotFoundError:
            pass
        except OSError as error:
            errors.append("{}: {}".format(candidate.name, error))
    return errors


def _publish_without_overwrite(temporary_path, final_path):
    if os.name == "nt":
        # Windows os.rename fails rather than replacing an existing destination.
        os.rename(str(temporary_path), str(final_path))
        return

    # POSIX rename replaces an existing path; linking publishes atomically without replacement.
    os.link(str(temporary_path), str(final_path))
    temporary_path.unlink()


def create_backup(
    source_path,
    destination_path,
    identifier=None,
    pages=256,
    timeout=5.0,
    retry_interval=0.1,
):
    """Create and verify a timestamped backup in the destination template's directory.

    ``destination_path`` is a non-existing ``.db`` path used as a filename
    template. The final file receives a UTC timestamp and a random suffix.
    """
    started_at = datetime.now(timezone.utc)
    started_clock = time.perf_counter()
    source_label = str(source_path)
    final_path = None
    temporary_path = None
    size_bytes = None
    digest = None
    schema_version = None
    quick_check = None
    status = STATUS_OK
    error_message = None
    cleanup_error = None
    exit_code = 0

    try:
        _validate_options(pages, timeout, retry_interval, identifier)
        source, destination_parent, name_prefix = _resolve_paths(
            source_path,
            destination_path,
        )
        source_label = str(source)
        final_path = _build_final_path(
            destination_parent,
            name_prefix,
            identifier,
            started_at,
        )
        if _same_path(source, final_path):
            raise BackupValidationError("Origem e destino final não podem ser o mesmo arquivo.")
        if _is_within(final_path.parent, OPERATIONAL_DATA_DIR.resolve(strict=False)):
            raise BackupValidationError("O destino não pode ficar dentro do diretório operacional dados/.")
        if os.path.lexists(str(final_path)):
            raise BackupValidationError("O nome único gerado já existe; nenhum arquivo foi sobrescrito.")

        with closing(_open_readonly_connection(source, timeout)) as source_connection:
            schema_version = int(
                source_connection.execute("PRAGMA user_version").fetchone()[0]
            )
            with tempfile.NamedTemporaryFile(
                prefix="." + final_path.stem + ".",
                suffix=".tmp",
                dir=str(destination_parent),
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)

            with closing(sqlite3.connect(str(temporary_path), timeout=timeout)) as destination_connection:
                _run_sqlite_backup(
                    source_connection,
                    destination_connection,
                    pages,
                    retry_interval,
                )

        with closing(_open_readonly_connection(temporary_path, timeout)) as backup_connection:
            quick_check_results = _run_quick_check(backup_connection)
            if quick_check_results != ["ok"]:
                raise BackupIntegrityError(
                    "PRAGMA quick_check não retornou somente 'ok': {!r}".format(
                        quick_check_results
                    )
                )
            quick_check = "ok"
            backup_version = int(
                backup_connection.execute("PRAGMA user_version").fetchone()[0]
            )
            if backup_version != schema_version:
                raise BackupIntegrityError(
                    "A versão do schema do backup diverge da origem ({} != {}).".format(
                        backup_version,
                        schema_version,
                    )
                )

        size_bytes = temporary_path.stat().st_size
        if size_bytes <= 0:
            raise BackupIntegrityError("O arquivo temporário de backup está vazio.")
        digest = _sha256_file(temporary_path)
        _publish_without_overwrite(temporary_path, final_path)
        temporary_path = None
    except BackupValidationError as error:
        status = STATUS_VALIDATION_ERROR
        error_message = str(error)
        exit_code = 1
    except (BackupIntegrityError, OSError, sqlite3.Error) as error:
        status = STATUS_FAILURE
        error_message = str(error)
        exit_code = 2
    finally:
        cleanup_errors = _cleanup_temporary_files(temporary_path)
        if cleanup_errors:
            cleanup_error = "; ".join(cleanup_errors)
            if error_message:
                error_message += " Falha na limpeza do temporário: " + cleanup_error
            else:
                status = STATUS_FAILURE
                error_message = "Não foi possível remover o arquivo temporário: " + cleanup_error
                exit_code = 2

    finished_at = datetime.now(timezone.utc)
    return {
        "status": status,
        "started_at_utc": _utc_timestamp(started_at),
        "finished_at_utc": _utc_timestamp(finished_at),
        "duration_seconds": round(time.perf_counter() - started_clock, 3),
        "source": source_label,
        "destination": str(final_path) if status == STATUS_OK else None,
        "destination_candidate": str(final_path) if final_path is not None else None,
        "size_bytes": size_bytes,
        "sha256": digest,
        "schema_version": schema_version,
        "quick_check": quick_check,
        "error_message": error_message,
        "temporary_cleanup_error": cleanup_error,
        "exit_code": exit_code,
    }


def _build_parser():
    parser = BackupArgumentParser(
        description="Cria manualmente um backup SQLite consistente e verificado."
    )
    parser.add_argument("--source", required=True, help="Arquivo SQLite de origem.")
    parser.add_argument(
        "--dest",
        required=True,
        help="Caminho-base .db inexistente; o nome final recebe timestamp UTC e sufixo único.",
    )
    parser.add_argument(
        "--id",
        dest="identifier",
        help="Identificador opcional curto, incluído no nome final do backup.",
    )
    parser.add_argument("--pages", type=int, default=256, help="Páginas por lote da API SQLite.")
    parser.add_argument("--timeout", type=float, default=5.0, help="Timeout SQLite em segundos.")
    parser.add_argument(
        "--retry-interval",
        type=float,
        default=0.1,
        help="Intervalo de espera entre tentativas da API de backup, em segundos.",
    )
    parser.add_argument("--json", action="store_true", help="Emite o resultado estruturado em JSON.")
    return parser


def _print_result(result, as_json):
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print("Backup SQLite: {}".format(result["status"]))
    print("Início UTC: {}".format(result["started_at_utc"]))
    print("Término UTC: {}".format(result["finished_at_utc"]))
    print("Duração (s): {}".format(result["duration_seconds"]))
    print("Origem: {}".format(result["source"]))
    print("Destino: {}".format(result["destination"] or "não publicado"))
    if result["destination_candidate"] and not result["destination"]:
        print("Destino tentado: {}".format(result["destination_candidate"]))
    print("Tamanho (bytes): {}".format(result["size_bytes"]))
    print("Schema: {}".format(result["schema_version"]))
    print("quick_check: {}".format(result["quick_check"]))
    print("SHA-256: {}".format(result["sha256"]))
    if result["error_message"]:
        print("Erro: {}".format(result["error_message"]), file=sys.stderr)


def main(argv=None):
    parser = _build_parser()
    arguments = parser.parse_args(argv)
    result = create_backup(
        source_path=arguments.source,
        destination_path=arguments.dest,
        identifier=arguments.identifier,
        pages=arguments.pages,
        timeout=arguments.timeout,
        retry_interval=arguments.retry_interval,
    )
    _print_result(result, arguments.json)
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
