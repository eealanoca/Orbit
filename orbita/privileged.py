"""Small root helper for four fixed maintenance operations.

Run with /usr/bin/python3 -I privileged.py --action apt_clean [--action ...].
No shell, user-provided command, cleanup target, or package name is accepted.
The helper writes JSONL to stdout; --log can additionally create a new private
*.jsonl file in a real, non-group/world-writable directory named ``outputs``.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
from typing import Any


ACTIONS = ("apt_clean", "snap_old", "journal_trim", "snap_cache")
_ENV = dict(os.environ, LC_ALL="C", PATH="/usr/sbin:/usr/bin:/sbin:/bin")


class CleanupError(RuntimeError):
    pass


def _interrupt(signum: int, _frame: Any) -> None:
    raise CleanupError(f"Limpieza interrumpida por señal {signum}.")


def _new_log_file(path: str):
    """Directory-FD-based creation; never overwrite or follow any symlink."""
    target = Path(path)
    if not target.is_absolute() or target.suffix != ".jsonl" or target.parent.name != "outputs":
        raise CleanupError("--log debe ser un archivo nuevo .jsonl absoluto dentro de un directorio outputs.")
    if any(part in (".", "..") for part in target.parts[1:]):
        raise CleanupError("Ruta de log no permitida.")
    directory_fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in target.parent.parts[1:]:
            next_fd = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                              dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd
        parent = os.fstat(directory_fd)
        if parent.st_mode & 0o022:
            raise CleanupError("El directorio de logs permite escritura a terceros.")
        fd = os.open(target.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=directory_fd)
        try:
            if os.geteuid() == 0:
                os.fchown(fd, parent.st_uid, parent.st_gid)
            return os.fdopen(fd, "w", encoding="utf-8", buffering=1)
        except BaseException:
            os.close(fd)
            raise
    finally:
        os.close(directory_fd)


class Logger:
    def __init__(self, path: str | None = None):
        self.file = _new_log_file(path) if path and path != "-" else None

    def emit(self, event: str, message: str = "", **fields: Any) -> None:
        record = {"time": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  "event": event, "message": message, **fields}
        encoded = json.dumps(record, ensure_ascii=False, allow_nan=False)
        # A closed viewer must not prevent restoring system services.
        try:
            print(encoded, flush=True)
        except (BrokenPipeError, OSError):
            pass
        if self.file:
            try:
                self.file.write(encoded + "\n")
                self.file.flush()
            except OSError:
                # Diagnostic output must never block service restoration.
                try:
                    self.file.close()
                except OSError:
                    pass
                self.file = None

    def close(self) -> None:
        if self.file:
            try:
                self.file.close()
            except OSError:
                pass


def _run(args: list[str], logger: Logger, timeout: float = 60,
         check: bool = True) -> subprocess.CompletedProcess[str]:
    logger.emit("command", command=args)
    try:
        p = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env=_ENV, timeout=timeout, errors="replace")
    except subprocess.TimeoutExpired as exc:
        logger.emit("error", "El comando alcanzó su límite de tiempo.", command=args)
        raise CleanupError("Tiempo agotado. Si era una operación Snap, consulta snap changes antes de repetir.") from exc
    logger.emit("output", p.stdout[:64000], command=args, returncode=p.returncode)
    if check and p.returncode:
        raise CleanupError(f"Falló {args[0]} (código {p.returncode}).")
    return p


def parse_snap_list(text: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Strict table parsing; ambiguous/unrecognised rows fail closed."""
    rows = []
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines or not lines[0].split() or lines[0].split()[0] != "Name":
        raise CleanupError("No se reconoce la tabla de aplicaciones Snap.")
    for line in lines[1:]:
        c = line.split()
        if len(c) < 6:
            raise CleanupError("Fila de Snap incompleta; no se elimina nada.")
        name, revision = c[0], c[2]
        if (not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name)
                or not re.fullmatch(r"(?:[1-9][0-9]*|x[1-9][0-9]*)", revision)):
            raise CleanupError("Nombre o revisión de Snap inesperados.")
        rows.append((name, revision, "disabled" in c[-1].split(",")))
    active: dict[str, str] = {}
    for name, revision, disabled in rows:
        if not disabled:
            if name in active:
                raise CleanupError("Hay varias revisiones activas para una aplicación; no se elimina nada.")
            active[name] = revision
    disabled_rows = [{"name": name, "revision": rev, "active_revision": active[name]}
                     for name, rev, disabled in rows if disabled and name in active and active[name] != rev]
    return active, disabled_rows


def _snap_state(logger: Logger) -> tuple[dict[str, str], list[dict[str, str]]]:
    return parse_snap_list(_run(["/usr/bin/snap", "list", "--all"], logger, 25).stdout)


def _snap_idle(logger: Logger) -> None:
    output = _run(["/usr/bin/snap", "changes"], logger, 25).stdout
    for line in output.splitlines()[1:]:
        if not line.strip():
            continue
        c = line.split()
        if len(c) < 2 or c[1] not in ("Done", "Error", "Undone"):
            raise CleanupError("Snap tiene operaciones pendientes. Espera a que terminen.")


def _package_digest(logger: Logger) -> str:
    p = _run(["/usr/bin/dpkg-query", "-W", "-f=${binary:Package} ${Version} ${db:Status-Abbrev}\n"], logger, 30)
    return hashlib.sha256(p.stdout.encode()).hexdigest()


def _available() -> int:
    s = os.statvfs("/")
    return s.f_bavail * (s.f_frsize or s.f_bsize)


def _remove_old_snaps(logger: Logger) -> dict[str, Any]:
    _snap_idle(logger)
    active_before, candidates = _snap_state(logger)
    if not active_before and candidates:
        raise CleanupError("No se pueden comprobar las revisiones activas.")
    removed = []
    for candidate in candidates:
        _snap_idle(logger)
        active_now, disabled_now = _snap_state(logger)
        if active_now != active_before:
            raise CleanupError("Cambió una revisión activa durante la limpieza. Se detiene Snap.")
        if candidate not in disabled_now:
            logger.emit("skip", "La revisión ya no es candidata.", **candidate)
            continue
        name, revision = candidate["name"], candidate["revision"]
        # No --terminate, --purge, full-app removal, or caller-supplied arguments.
        _run(["/usr/bin/snap", "remove", name, "--revision=" + revision], logger, 240)
        removed.append(candidate)
    active_after, _ = _snap_state(logger)
    if active_after != active_before:
        raise CleanupError("Cambió la lista de revisiones activas; requiere revisión.")
    return {"removed": removed, "removed_revisions": len(removed)}


def _trusted_cache_fd() -> int:
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in ("var", "lib", "snapd", "cache"):
            new_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = new_fd
            s = os.fstat(fd)
            if s.st_uid != 0 or s.st_mode & 0o022:
                raise CleanupError("Propietario o permisos inesperados en la caché de Snap.")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _clear_snap_cache(logger: Logger) -> dict[str, Any]:
    _snap_idle(logger)
    active_before, _ = _snap_state(logger)
    units = ("snapd.socket", "snapd.service")
    states = {}
    for unit in units:
        value = _run(["/usr/bin/systemctl", "show", unit, "--property=ActiveState", "--value"], logger, 25).stdout.strip()
        if value not in ("active", "inactive"):
            raise CleanupError(f"Estado inesperado de {unit}: {value}.")
        states[unit] = value
    count = estimated = 0
    old_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        _run(["/usr/bin/systemctl", "stop", *units], logger, 45)
        for unit in units:
            state = _run(["/usr/bin/systemctl", "show", unit, "--property=ActiveState", "--value"], logger, 25).stdout.strip()
            if state != "inactive":
                raise CleanupError(f"No se detuvo {unit}; se conserva la caché.")
        fd = _trusted_cache_fd()
        try:
            for name in os.listdir(fd):
                try:
                    s = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    if stat.S_ISREG(s.st_mode) and s.st_uid == 0 and s.st_nlink == 1:
                        os.unlink(name, dir_fd=fd)
                        count += 1
                        estimated += s.st_blocks * 512
                except FileNotFoundError:
                    continue
        finally:
            os.close(fd)
        logger.emit("progress", "Caché de Snap regenerable eliminada.", files=count, bytes=estimated)
    finally:
        # Finish restoration even when the caller closes/cancels the window.
        for sig in old_handlers:
            signal.signal(sig, signal.SIG_IGN)
        failures = []
        try:
            for unit in units:
                if states[unit] == "active":
                    try:
                        if _run(["/usr/bin/systemctl", "start", unit], logger, 45, check=False).returncode:
                            failures.append(unit)
                    except BaseException:
                        failures.append(unit)
            if failures:
                raise CleanupError("No se pudieron restaurar estos servicios: " + ", ".join(failures))
        finally:
            for sig, handler in old_handlers.items():
                signal.signal(sig, handler)
    active_after, _ = _snap_state(logger)
    if active_after != active_before:
        raise CleanupError("Cambió una revisión activa durante la limpieza de caché.")
    for unit in units:
        value = _run(["/usr/bin/systemctl", "show", unit, "--property=ActiveState", "--value"], logger, 25).stdout.strip()
        if value != states[unit]:
            raise CleanupError(f"No coincide el estado final de {unit}.")
    return {"deleted_files": count, "estimated_bytes": estimated, "services_restored": True}


def perform_action(action: str, logger: Logger) -> dict[str, Any]:
    if action not in ACTIONS:
        raise CleanupError("Acción no permitida.")
    if os.geteuid() != 0:
        raise CleanupError("Esta acción necesita autenticación de administrador.")
    if action == "apt_clean":
        _run(["/usr/bin/apt-get", "clean"], logger, 120)
        return {}
    if action == "journal_trim":
        _run(["/usr/bin/journalctl", "--vacuum-size=150M"], logger, 90)
        return {"target_bytes": 150 * 1024 * 1024}
    if action == "snap_old":
        return _remove_old_snaps(logger)
    return _clear_snap_cache(logger)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Limpieza limitada del sistema para Orbit.")
    parser.add_argument("--action", choices=ACTIONS, action="append", required=True)
    parser.add_argument("--log", help="Archivo nuevo .jsonl en un directorio outputs, o - para stdout.")
    args = parser.parse_args(argv)
    logger = None
    try:
        if os.geteuid() != 0:
            raise CleanupError("Se necesita autenticación de administrador.")
        logger = Logger(args.log)
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, _interrupt)
        actions = list(dict.fromkeys(args.action))
        before = _available()
        logger.emit("start", "Comienza la limpieza autorizada.", actions=actions, available_before=before)
        packages_before = _package_digest(logger)
        active_before = _snap_state(logger)[0] if any(a.startswith("snap_") for a in actions) else None
        results = []
        for action in actions:
            logger.emit("action_start", action=action)
            action_before = _available()
            detail = perform_action(action, logger)
            action_after = _available()
            row = {"action": action, "status": "success", "available_before": action_before,
                   "available_after": action_after, "recovered_bytes": action_after-action_before,
                   "detail": detail}
            results.append(row)
            logger.emit("action_result", **row)
        if _package_digest(logger) != packages_before:
            raise CleanupError("El inventario de paquetes cambió durante la ejecución; requiere revisión.")
        if active_before is not None and _snap_state(logger)[0] != active_before:
            raise CleanupError("Cambió la lista de revisiones activas; requiere revisión.")
        audit = _run(["/usr/bin/dpkg", "--audit"], logger, 45)
        if audit.stdout.strip():
            raise CleanupError("dpkg informa de una anomalía; revisa el registro.")
        after = _available()
        logger.emit("result", "Limpieza completada; inventarios comprobados.", status="success",
                    actions=results, available_before=before, available_after=after,
                    recovered_bytes=after-before, packages_unchanged=True,
                    active_snaps_unchanged=active_before is not None)
        return 0
    except (CleanupError, OSError, ValueError) as exc:
        if logger is None:
            logger = Logger()
        logger.emit("result", str(exc), status="error")
        return 1
    finally:
        if logger:
            logger.close()


if __name__ == "__main__":
    raise SystemExit(main())
