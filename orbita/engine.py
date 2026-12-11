"""Read-only disk scans and narrowly allowlisted user-cache cleanup.

All public results are JSON-compatible dictionaries. No Qt or third-party modules
are imported here: scans belong in the application's worker thread.
"""
from __future__ import annotations

import datetime as _dt
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import tempfile
import time
from typing import Any, Callable, TypedDict


class DiskSnapshot(TypedDict, total=False):
    volume: str
    total: int
    used: int
    free: int
    percent: float
    reserved_bytes: int
    actual_used: int


class ScanResult(DiskSnapshot, total=False):
    categories: list[dict[str, Any]]
    suggestions: list[dict[str, Any]]
    large_files: list[dict[str, Any]]
    warnings: list[str]
    scanned_at: str
    growth_bytes: int | None
    cancelled: bool


_DU = "/usr/bin/du"
_SNAP = "/usr/bin/snap"
_MIB = 1024 ** 2
_GIB = 1024 ** 3
_CACHE_ACTIONS = {
    "pip_cache": (".cache", "pip"),
    "thumbnails_cache": (".cache", "thumbnails"),
    "npm_cache": (".npm", "_cacache"),
}
_CACHE_TITLES = {
    "pip_cache": "Caché de pip",
    "thumbnails_cache": "Miniaturas",
    "npm_cache": "Caché de descargas de npm",
}
_SYSTEM_PATHS = [
    ("boot", "Arranque", "/boot", "system", "Kernels y archivos necesarios para arrancar."),
    ("etc", "Configuración", "/etc", "system", "Configuración de Ubuntu y sus servicios."),
    ("srv", "Datos de servicios", "/srv", "data", "Contenido gestionado por servicios locales."),
    ("root", "Carpeta de administrador", "/root", "data", "Puede requerir permisos para medirla."),
    ("tmp", "Temporales", "/tmp", "temporary", "Archivos temporales; pueden estar en uso."),
    ("opt", "Aplicaciones adicionales", "/opt", "applications", "Aplicaciones instaladas fuera de /usr."),
    ("var", "Datos del sistema", "/var", "system", "Cachés, registros y datos de servicios."),
    ("usr", "Software del sistema", "/usr", "applications", "Programas y bibliotecas instalados."),
]
_HOME_PATHS = [
    ("cache", "Cachés", ".cache", "cache", "Datos regenerables; algunas aplicaciones los usan mientras están abiertas."),
    ("local_share", "Datos de aplicaciones", ".local/share", "data", "Incluye datos persistentes, perfiles y aplicaciones."),
    ("codex", "Codex", ".codex", "data", "Historial, complementos y datos de Codex."),
    ("applications", "Aplicaciones personales", "Applications", "applications", "AppImages y aplicaciones personales."),
    ("downloads", "Descargas", "Downloads", "documents", "Archivos descargados; requieren revisión personal."),
    ("flatpak", "Aplicaciones Flatpak", ".var/app", "data", "Perfiles y datos de aplicaciones Flatpak."),
    ("snap", "Datos de Snap", "snap", "data", "Configuración y datos de las aplicaciones Snap."),
    ("documents", "Documentos", "Documents", "documents", "Documentos y proyectos personales."),
    ("npm", "Datos de npm", ".npm", "cache", "Incluye caché de paquetes y registros de npm."),
    ("anaconda", "Anaconda", "anaconda3", "applications", "Entornos y paquetes de Anaconda."),
]


def _cancelled(event: Any) -> bool:
    return bool(event is not None and event.is_set())


def _progress(callback: Callable[[str], Any] | None, message: str) -> None:
    if callback:
        callback(message)


def _run_readonly(args: list[str], timeout: float = 30,
                  cancel_event: Any = None) -> tuple[int, str, str, bool, bool]:
    """Run a bounded read-only command, terminating its own process group only."""
    if _cancelled(cancel_event):
        return 0, "", "", False, True
    env = dict(os.environ, LC_ALL="C", PATH="/usr/sbin:/usr/bin:/sbin:/bin")
    try:
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, errors="replace", env=env, start_new_session=True)
    except OSError as exc:
        return 127, "", str(exc), False, False
    deadline = time.monotonic() + timeout
    stopped = timed_out = False
    while True:
        try:
            out, err = proc.communicate(timeout=0.15)
            return proc.returncode, out, err, timed_out, stopped
        except subprocess.TimeoutExpired:
            stopped = _cancelled(cancel_event)
            timed_out = time.monotonic() >= deadline
            if not stopped and not timed_out:
                continue
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                out, err = proc.communicate(timeout=0.8)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                out, err = proc.communicate()
            return proc.returncode, out, err, timed_out, stopped


def _mount_point(path: Path) -> str:
    current = path.absolute()
    while not current.exists() and current != current.parent:
        current = current.parent
    current = current.resolve()
    try:
        dev = current.stat().st_dev
        while current != current.parent and current.parent.stat().st_dev == dev:
            current = current.parent
    except OSError:
        pass
    return str(current)


def disk_usage(path: str | Path) -> DiskSnapshot:
    """Use user-available blocks, consistently including reserved blocks in used."""
    path = Path(path)
    s = os.statvfs(path)
    unit = s.f_frsize or s.f_bsize
    total = s.f_blocks * unit
    free = max(0, s.f_bavail * unit)
    actual_used = max(0, (s.f_blocks - s.f_bfree) * unit)
    used = max(0, total - free)
    return {"volume": _mount_point(path), "total": total, "used": used,
            "free": free, "percent": round(used * 100 / total, 1) if total else 0.0,
            "reserved_bytes": max(0, (s.f_bfree - s.f_bavail) * unit),
            "actual_used": actual_used}


class _DuSizes(dict):
    def __init__(self):
        super().__init__()
        self.partial_paths: set[str] = set()


def _du_batch(paths: list[Path], warnings: list[str], cancel_event: Any = None,
              timeout: float = 40, max_depth: int | None = None) -> dict[str, int]:
    """One du invocation counts hard links once across disjoint category paths.

    GNU du's default is no symlink dereferencing. -x excludes other filesystems.
    Inaccessible/time-limited measurements remain explicitly partial.
    """
    existing: list[Path] = []
    result = _DuSizes()
    for path in paths:
        try:
            _assert_no_symlink_ancestors(path.absolute())
            s = path.lstat()
            if stat.S_ISLNK(s.st_mode):
                warnings.append(f"Se omitió el enlace simbólico: {path}")
                continue
            existing.append(path)
        except FileNotFoundError:
            result[str(path)] = 0
        except ValueError:
            warnings.append(f"Se omitió una ruta que atraviesa enlaces simbólicos: {path}")
        except OSError as exc:
            warnings.append(f"No se pudo examinar {path}: {exc.strerror or exc}")
    if not existing or _cancelled(cancel_event):
        return result
    options = ["-s"] if max_depth is None else ["--max-depth=" + str(max_depth)]
    code, out, err, timeout_hit, cancelled = _run_readonly(
        [_DU, "-x", "-B1", *options, "--", *map(str, existing)], timeout, cancel_event)
    for line in out.splitlines():
        fields = line.split("\t", 1)
        if len(fields) == 2 and fields[0].isdigit():
            result[fields[1]] = int(fields[0])
    if timeout_hit:
        warnings.append("La medición alcanzó el límite de tiempo; se muestran resultados parciales.")
    elif cancelled:
        warnings.append("Medición cancelada; se muestran los resultados completados.")
    if code and err.strip():
        lines = err.strip().splitlines()
        warnings.append("Medición parcial por permisos o archivos cambiantes: " + "; ".join(lines[:3])[:700])
        for path in existing:
            if str(path) in err:
                result.partial_paths.add(str(path))
    for path in existing:
        if str(path) not in result:
            warnings.append(f"No se completó la medición de {path}.")
    return result


def _parse_snap_list(text: str) -> list[dict[str, Any]]:
    """Only disabled revisions with a different active revision are candidates."""
    rows: list[tuple[str, str, bool]] = []
    for line in text.splitlines()[1:]:
        c = line.split()
        if len(c) < 6:
            continue
        name, revision = c[0], c[2]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
            continue
        if not re.fullmatch(r"(?:[1-9][0-9]*|x[1-9][0-9]*)", revision):
            continue
        rows.append((name, revision, "disabled" in c[-1].split(",")))
    active: dict[str, list[str]] = {}
    for name, revision, disabled in rows:
        if not disabled:
            active.setdefault(name, []).append(revision)
    result = []
    for name, revision, disabled in rows:
        revisions = active.get(name, [])
        if disabled and len(revisions) == 1 and revision != revisions[0]:
            result.append({"name": name, "revision": revision,
                           "active_revision": revisions[0]})
    return result


def _disabled_snaps(cancel_event: Any = None) -> tuple[list[dict[str, Any]], list[str]]:
    code, out, err, timed_out, cancelled = _run_readonly(
        [_SNAP, "list", "--all"], 10, cancel_event)
    if code or timed_out or cancelled:
        reason = "límite de tiempo" if timed_out else "cancelación" if cancelled else err.strip()[:200]
        return [], ["No se pudo consultar Snap" + (": " + reason if reason else ".")]
    result = _parse_snap_list(out)
    for row in result:
        path = Path("/var/lib/snapd/snaps") / (row["name"] + "_" + row["revision"] + ".snap")
        try:
            s = path.lstat()
            row["bytes"] = s.st_blocks * 512 if stat.S_ISREG(s.st_mode) else 0
        except OSError:
            row["bytes"] = 0
    return result, []


def get_disabled_snaps() -> list[dict[str, Any]]:
    return _disabled_snaps()[0]


def _large_files(paths: list[Path], device: int, warnings: list[str],
                 cancel_event: Any = None, seconds: float = 6,
                 max_entries: int = 50000) -> list[dict[str, Any]]:
    deadline = time.monotonic() + seconds
    safe_paths = []
    for path in paths:
        try:
            _assert_no_symlink_ancestors(path.absolute())
            safe_paths.append(path)
        except (OSError, ValueError):
            continue
    stack = list(reversed(safe_paths))
    seen: set[tuple[int, int]] = set()
    found = []
    entries = 0
    denied = False
    while stack and not _cancelled(cancel_event):
        path = stack.pop()
        if time.monotonic() > deadline or entries >= max_entries:
            warnings.append("La búsqueda de archivos grandes es parcial para mantener ágil el análisis.")
            break
        try:
            s = path.lstat()
            if s.st_dev != device or stat.S_ISLNK(s.st_mode):
                continue
            key = (s.st_dev, s.st_ino)
            if key in seen:
                continue
            seen.add(key)
            entries += 1
            if stat.S_ISDIR(s.st_mode):
                with os.scandir(path) as scan:
                    for entry in scan:
                        stack.append(Path(entry.path))
                        if len(stack) > max_entries:
                            break
            elif stat.S_ISREG(s.st_mode) and s.st_size >= 200 * _MIB:
                found.append({"path": str(path), "bytes": s.st_size,
                              "allocated_bytes": s.st_blocks * 512, "mtime": s.st_mtime})
        except FileNotFoundError:
            continue
        except OSError:
            denied = True
    if denied:
        warnings.append("Algunos archivos grandes no pudieron revisarse por permisos.")
    return sorted(found, key=lambda row: row["bytes"], reverse=True)[:30]


def _suggestion(action: str, title: str, description: str, size: int | None,
                scope: str, command: str, risk: str = "low") -> dict[str, Any]:
    return {"id": action, "action": action, "title": title, "description": description,
            "bytes": size, "scope": scope, "risk": risk, "command": command}


def _add_nested(result: dict[str, Any], parent_id: str, path: str,
                title: str, size: int | None, partial: bool = False) -> None:
    parents = {c["id"]: c for c in result["categories"] if not c.get("nested")}
    parent = parents.get(parent_id)
    row = {"id": parent_id + ":" + path, "parent_id": parent_id, "nested": True,
           "title": title, "path": path, "bytes": size, "kind": "detail",
           "description": "Desglose incluido en la carpeta superior; no se suma de nuevo.",
           "partial": partial or size is None, "growth_bytes": None}
    result["categories"].append(row)
    if parent is not None:
        parent.setdefault("details", []).append(dict(row))


def _home_details(result: dict[str, Any], home: Path, cancel_event: Any,
                  timeout: float = 8) -> None:
    deadline = time.monotonic() + timeout
    specs = [("downloads", home / "Downloads"), ("local_share", home / ".local/share"),
             ("cache", home / ".cache"), ("documents", home / "Documents"),
             ("applications", home / "Applications")]
    paths = []
    device = home.stat().st_dev
    for _, path in specs:
        try:
            _assert_no_symlink_ancestors(path)
            with os.scandir(path) as entries:
                count = 0
                for entry in entries:
                    if _cancelled(cancel_event) or time.monotonic() >= deadline:
                        break
                    s = entry.stat(follow_symlinks=False)
                    if stat.S_ISDIR(s.st_mode) and s.st_dev == device:
                        paths.append(Path(entry.path))
                        count += 1
                    if count >= 2000:
                        result["warnings"].append(f"El desglose de {path} se limita a 2000 carpetas.")
                        break
        except (OSError, ValueError):
            continue
    # Frequently useful cache/data folders first; each value is still measured,
    # never inferred from an application's name. Other folders follow normally.
    priority = {"spotify": 0, "trash": 1, "codex-runtimes": 2, "tracker3": 3}
    paths.sort(key=lambda p: (priority.get(p.name.lower(), 10), str(p)))
    if time.monotonic() >= deadline:
        result["warnings"].append("El desglose alcanzó su límite de tiempo; se mantienen las categorías principales.")
        return
    sizes = _du_batch(paths, result["warnings"], cancel_event, timeout=deadline-time.monotonic())
    for parent_id, parent_path in specs:
        children = [(path, size) for path, size in sizes.items()
                    if Path(path).parent == parent_path and path != str(parent_path)]
        for path, size in sorted(children, key=lambda row: row[1], reverse=True)[:12]:
            _add_nested(result, parent_id, path, Path(path).name, size,
                        path in sizes.partial_paths)


def _finish(result: dict[str, Any], cancel_event: Any) -> ScanResult:
    result["cancelled"] = _cancelled(cancel_event)
    result["growth_bytes"] = None
    result["previous_scanned_at"] = None
    try:
        for previous in reversed(get_history()):
            if (previous.get("scan_kind") == result.get("scan_kind")
                    and previous.get("root_path") == result.get("root_path")
                    and previous.get("total") == result.get("total")
                    and not previous.get("cancelled")):
                result["growth_bytes"] = result["used"] - previous.get("used", result["used"])
                result["previous_scanned_at"] = previous.get("scanned_at")
                old_categories = {c.get("id"): c for c in previous.get("categories", [])}
                for category in result["categories"]:
                    old = old_categories.get(category["id"])
                    category["growth_bytes"] = (category["bytes"] - old["bytes"]
                                                if old and isinstance(old.get("bytes"), int)
                                                and isinstance(category.get("bytes"), int) and not old.get("partial")
                                                and not category.get("partial") else None)
                break
        if not result["cancelled"]:
            save_history(result)
    except (OSError, ValueError, TypeError) as exc:
        result["warnings"].append(f"No se pudo guardar o comparar el historial: {exc}")
    return result


def scan_system(cancel_event: Any = None, progress: Callable[[str], Any] | None = None) -> ScanResult:
    result: dict[str, Any] = dict(disk_usage("/"))
    result.update(scan_kind="system", root_path="/", categories=[], suggestions=[],
                  large_files=[], warnings=[], scanned_at=_dt.datetime.now(_dt.timezone.utc).isoformat())
    warnings = result["warnings"]
    root_device = os.stat("/").st_dev
    paths = []
    specs = []
    for spec in _SYSTEM_PATHS:
        path = Path(spec[2])
        try:
            if path.lstat().st_dev != root_device:
                continue
        except OSError:
            pass
        paths.append(path)
        specs.append(spec)
    root_files = []
    try:
        with os.scandir("/") as entries:
            for entry in entries:
                s = entry.stat(follow_symlinks=False)
                if stat.S_ISREG(s.st_mode) and s.st_dev == root_device:
                    root_files.append(Path(entry.path))
        paths = root_files + paths  # Cheap root files (including swap) before /usr.
    except OSError:
        warnings.append("No se pudieron revisar todos los archivos sueltos de /.")
    _progress(progress, "Midiendo directorios de la partición del sistema…")
    sizes = _du_batch(paths, warnings, cancel_event, timeout=55)
    for cid, title, path, kind, description in specs:
        result["categories"].append({"id": cid, "title": title, "path": path,
                                     "bytes": sizes.get(path), "kind": kind,
                                     "description": description,
                                     "partial": path not in sizes or path in sizes.partial_paths,
                                     "growth_bytes": None})
    if root_files:
        result["categories"].append({"id": "root_files", "title": "Archivos de la raíz", "path": "/",
            "bytes": (sum(sizes[str(p)] for p in root_files)
                      if all(str(p) in sizes for p in root_files) else None), "kind": "system",
            "description": "Archivos sueltos, incluidos posibles archivos de intercambio (swap).",
            "partial": any(str(p) not in sizes or str(p) in sizes.partial_paths for p in root_files),
            "growth_bytes": None})
    if not _cancelled(cancel_event):
        _progress(progress, "Revisando cachés y revisiones antiguas de Snap…")
        cache_paths = [Path("/var/cache/apt/archives"), Path("/var/log/journal"),
                       Path("/var/lib/snapd/snaps"), Path("/var/lib/flatpak")]
        cache_sizes = _du_batch(cache_paths, warnings, cancel_event, timeout=6)
        apt_bytes = cache_sizes.get(str(cache_paths[0]), 0)
        journal_bytes = max(0, cache_sizes.get(str(cache_paths[1]), 0) - 150 * _MIB)
        for path, title in zip(cache_paths, ("Paquetes descargados de APT", "Registros del sistema",
                                            "Aplicaciones Snap instaladas", "Aplicaciones Flatpak instaladas")):
            _add_nested(result, "var", str(path), title, cache_sizes.get(str(path)),
                        str(path) in cache_sizes.partial_paths)
        snaps, snap_warnings = _disabled_snaps(cancel_event)
        warnings.extend(snap_warnings)
        if apt_bytes > _MIB:
            result["suggestions"].append(_suggestion("apt_clean", "Paquetes descargados de APT",
                "Borra archivos de instalación ya descargados. Los programas instalados se conservan.",
                apt_bytes, "system", "sudo apt-get clean"))
        if snaps:
            size = sum(row["bytes"] for row in snaps)
            result["suggestions"].append(_suggestion("snap_old", "Versiones anteriores de Snap",
                f"Hay {len(snaps)} revisiones deshabilitadas con otra revisión activa. Se pierde la vuelta a esas versiones.",
                size, "system", "snap list --all; sudo snap remove NOMBRE --revision=REVISION", "moderate"))
        if journal_bytes:
            result["suggestions"].append(_suggestion("journal_trim", "Registros archivados del sistema",
                "Reduce los registros archivados a 150 MiB. Los registros activos se conservan; la cifra es una estimación.",
                journal_bytes, "system", "sudo journalctl --vacuum-size=150M"))
        if Path(_SNAP).is_file() and not snap_warnings:
            result["suggestions"].append(_suggestion("snap_cache", "Caché de descargas de Snap",
                "Requiere administrador para medir y limpiar archivos sin otros enlaces. Solo se ejecuta con Snap sin operaciones pendientes; las aplicaciones siguen abiertas. Tamaño pendiente de verificar.",
                None, "system", "Detener snapd.socket y snapd.service; borrar solo caché regular con 1 enlace; restaurar servicios"))
        result["disabled_snaps"] = snaps
    if not _cancelled(cancel_event):
        _progress(progress, "Buscando archivos grandes sin salir de esta partición…")
        result["large_files"] = _large_files([*root_files, Path("/var"), Path("/opt"), Path("/tmp")],
                                                 root_device, warnings, cancel_event)
    warnings.append("El análisis excluye /home, /proc, /sys, /dev y los montajes de /snap. Los permisos pueden limitar los tamaños.")
    _progress(progress, "Análisis del sistema completado.")
    return _finish(result, cancel_event)


def _home_extras(home: Path, known_paths: set[str], device: int,
                 warnings: list[str], cancel_event: Any,
                 deadline: float | None = None) -> tuple[list[tuple], list[Path]]:
    """Partition the unlisted part of home into disjoint measurement targets.

    .local/share and .var/app already have named categories. For those parents
    only their other immediate children are added, so no parent is counted twice.
    Loose top-level files are grouped by inode without reading their contents.
    """
    extras = []
    loose_files = []
    loose_inodes = set()

    def inspect_directory(directory: Path, top_level: bool) -> None:
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if _cancelled(cancel_event) or (deadline is not None and time.monotonic() >= deadline):
                        return
                    path = Path(entry.path)
                    if str(path) in known_paths:
                        continue
                    try:
                        s = entry.stat(follow_symlinks=False)
                    except OSError as exc:
                        warnings.append(f"No se pudo examinar {path}: {exc.strerror or exc}")
                        continue
                    if stat.S_ISLNK(s.st_mode):
                        continue
                    if s.st_dev != device:
                        warnings.append(f"Se omitió otro sistema de archivos: {path}")
                        continue
                    if stat.S_ISDIR(s.st_mode):
                        # Split only an ancestor of an already named child.
                        if any(Path(known).is_relative_to(path) for known in known_paths):
                            inspect_directory(path, False)
                            continue
                    elif stat.S_ISREG(s.st_mode):
                        if top_level:
                            inode = (s.st_dev, s.st_ino)
                            if inode not in loose_inodes:
                                loose_inodes.add(inode)
                                loose_files.append(path)
                            continue
                    else:
                        continue
                    relative = str(path.relative_to(home))
                    extras.append(("other:" + relative, "Otros · " + relative, str(path), "data",
                        "Datos personales o de aplicaciones. Revisión manual; no eliminable automáticamente."))
        except OSError as exc:
            warnings.append(f"No se pudo listar {directory}: {exc.strerror or exc}")

    inspect_directory(home, True)
    extras.sort(key=lambda row: row[2])
    return extras, loose_files


def scan_home(home: Path | str = Path.home(), cancel_event: Any = None,
              progress: Callable[[str], Any] | None = None) -> ScanResult:
    home = Path(home).absolute()
    if home.is_symlink() or not home.is_dir():
        raise ValueError("La carpeta personal debe ser un directorio real, no un enlace.")
    result: dict[str, Any] = dict(disk_usage(home))
    result.update(scan_kind="home", root_path=str(home), categories=[], suggestions=[],
                  large_files=[], warnings=[], scanned_at=_dt.datetime.now(_dt.timezone.utc).isoformat())
    warnings = result["warnings"]
    deadline = time.monotonic() + 80
    device = home.stat().st_dev
    # Identify actionable caches before a large application/environment tree can
    # consume the scan budget. These six seconds are part of the same 80-second
    # deadline; results are kept even if the subsequent category scan is partial.
    if not _cancelled(cancel_event):
        _progress(progress, "Identificando cachés que se pueden regenerar…")
        cache_deadline = min(deadline, time.monotonic() + 6)
        cache_actions = []
        cache_paths = []
        for action, parts in _CACHE_ACTIONS.items():
            if _cancelled(cancel_event) or time.monotonic() >= cache_deadline:
                break
            try:
                active = _active_cache_users(action, deadline=cache_deadline, cancel_event=cancel_event)
            except ValueError as exc:
                warnings.append(str(exc))
                continue
            if active:
                warnings.append(f"Se omitió {_CACHE_TITLES[action]} porque hay un instalador activo.")
                continue
            cache_actions.append((action, parts))
            cache_paths.append(home.joinpath(*parts))
        cache_sizes = (_du_batch(cache_paths, warnings, cancel_event,
                                timeout=cache_deadline-time.monotonic())
                       if time.monotonic() < cache_deadline else _DuSizes())
        for action, parts in cache_actions:
            path = home.joinpath(*parts)
            size = cache_sizes.get(str(path), 0)
            if size > 0:
                result["suggestions"].append(_suggestion(action, _CACHE_TITLES[action],
                    "Elimina solo el contenido de esta caché. Puede descargarse o generarse de nuevo; cierra primero la herramienta que la usa.",
                    size, "home", f"Orbit: limpiar contenido de {path}"))
    specs = []
    for cid, title, relative, kind, description in _HOME_PATHS:
        path = home / relative
        try:
            if path.lstat().st_dev != device:
                warnings.append(f"Se omitió otro sistema de archivos: {path}")
                continue
        except FileNotFoundError:
            continue
        except OSError:
            pass
        specs.append((cid, title, str(path), kind, description))
    extras, loose_files = _home_extras(home, {spec[2] for spec in specs}, device, warnings, cancel_event, deadline)
    # The expensive environment tree remains last, after all other home entries.
    specs = [spec for spec in specs if spec[0] != "anaconda"] + extras + [spec for spec in specs if spec[0] == "anaconda"]
    _progress(progress, "Midiendo cachés, aplicaciones y carpetas personales…")
    sizes = (_du_batch([*loose_files, *(Path(s[2]) for s in specs)], warnings, cancel_event,
                       timeout=deadline-time.monotonic()) if time.monotonic() < deadline else _DuSizes())
    for cid, title, path, kind, description in specs:
        result["categories"].append({"id": cid, "title": title, "path": path,
                                     "bytes": sizes.get(path), "kind": kind,
                                     "description": description,
                                     "partial": path not in sizes or path in sizes.partial_paths,
                                     "growth_bytes": None})
    if loose_files:
        result["categories"].append({"id": "home_files", "title": "Archivos sueltos de la carpeta personal",
            "path": str(home), "kind": "data",
            "description": "Archivos de nivel superior, incluidos los ocultos. Revisión manual; no eliminable automáticamente.",
            "bytes": sum(sizes[str(p)] for p in loose_files) if all(str(p) in sizes for p in loose_files) else None,
            "partial": any(str(p) not in sizes or str(p) in sizes.partial_paths for p in loose_files),
            "growth_bytes": None})
    if not _cancelled(cancel_event) and time.monotonic() < deadline:
        _progress(progress, "Desglosando las carpetas principales…")
        _home_details(result, home, cancel_event, timeout=min(8, deadline-time.monotonic()))
    if not _cancelled(cancel_event) and time.monotonic() < deadline:
        _progress(progress, "Buscando archivos personales grandes para revisar…")
        result["large_files"] = _large_files([home / p for p in
            ("Downloads", "Applications", "Documents", ".codex", ".local/share")], device, warnings, cancel_event,
            seconds=min(6, deadline-time.monotonic()))
    if time.monotonic() >= deadline:
        warnings.append("El análisis personal alcanzó el límite de 80 segundos; los resultados incompletos se indican como parciales.")
    if home.stat().st_dev != os.stat("/").st_dev:
        warnings.append("/home está en una partición distinta: liberar espacio aquí no aumenta el disponible de /.")
    _progress(progress, "Análisis de la carpeta personal completado.")
    return _finish(result, cancel_event)


def _state_directory(state_dir: Path | str | None = None) -> Path:
    value = state_dir if state_dir is not None else os.environ.get("ORBITA_STATE_DIR")
    return Path(value) if value is not None else Path.home() / ".local/state/orbita"


def get_history(state_dir: Path | str | None = None) -> list[dict[str, Any]]:
    path = _state_directory(state_dir) / "history.json"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return []
    with os.fdopen(fd, "r", encoding="utf-8") as stream:
        if os.fstat(stream.fileno()).st_size > 16 * _MIB:
            raise ValueError("El historial excede el límite de lectura.")
        data = json.load(stream)
    if not isinstance(data, list):
        raise ValueError("Formato de historial inesperado.")
    return [row for row in data[-80:] if isinstance(row, dict)]


def save_history(snapshot: dict[str, Any], state_dir: Path | str | None = None) -> None:
    directory = _state_directory(state_dir)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    s = directory.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid():
        raise ValueError("Directorio de historial inseguro.")
    lock_fd = os.open(directory / ".history.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        try:
            history = get_history(directory)
        except (ValueError, json.JSONDecodeError):
            history = []
        history.append(snapshot)
        # Serialize before replacing so a malformed caller cannot destroy history.
        encoded = json.dumps(history[-80:], ensure_ascii=False, allow_nan=False).encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=".history-", dir=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, directory / "history.json")
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
    finally:
        os.close(lock_fd)


def _mount_paths() -> set[str]:
    mounts = set()
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as stream:
            for line in stream:
                c = line.split()
                if len(c) > 4:
                    path = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), c[4])
                    mounts.add(os.path.normpath(path))
    except OSError as exc:
        raise ValueError("No se pudieron comprobar los puntos de montaje; no se limpia la caché.") from exc
    return mounts


def _assert_no_symlink_ancestors(path: Path) -> None:
    for part in reversed([path, *path.parents]):
        if stat.S_ISLNK(part.lstat().st_mode):
            raise ValueError(f"No se permiten enlaces simbólicos: {part}")


def _cache_process_role(action_id: str, argv: list[str], executable_name: str = "") -> str | None:
    """Recognise real CLI entry points, never grep arbitrary argument text."""
    if not argv:
        return None
    program = Path(argv[0]).name
    pip_name = lambda value: bool(re.fullmatch(r"pip(?:[0-9]+(?:\.[0-9]+)*)?", value))
    if action_id == "pip_cache":
        if pip_name(program):
            return "pip"
        if not re.fullmatch(r"python(?:[0-9]+(?:\.[0-9]+)*)?", program):
            return None
        index = 1
        while index < len(argv):
            arg = argv[index]
            if arg == "-m":
                return "python -m pip" if index + 1 < len(argv) and argv[index+1] in {"pip", "pip.__main__"} else None
            if arg in {"-c", "--help", "-h", "--version", "-V"}:
                return None
            if arg in {"-X", "-W"}:
                index += 2
                continue
            if not arg.startswith("-"):
                return "pip" if pip_name(Path(arg).name) else None
            index += 1
    elif action_id == "npm_cache":
        if program in {"npm", "npx"}:
            return program
        # npm rewrites its process title, while its real executable stays node.
        if program.split(" ", 1)[0] in {"npm", "npx"} and executable_name in {"node", "nodejs"}:
            return program.split(" ", 1)[0]
        if program not in {"node", "nodejs"}:
            return None
        index = 1
        while index < len(argv):
            arg = argv[index]
            if arg in {"-e", "--eval", "-p", "--print"}:
                return None
            if arg in {"-r", "--require", "--import", "--loader"}:
                index += 2
                continue
            if not arg.startswith("-"):
                return "npm/npx" if Path(arg).name in {"npm", "npx", "npm-cli.js", "npx-cli.js"} else None
            index += 1
    return None


def _active_cache_users(action_id: str, deadline: float | None = None,
                        cancel_event: Any = None) -> list[dict[str, Any]]:
    """Best-effort concurrency guard; an active installer is never terminated."""
    if action_id not in {"pip_cache", "npm_cache"}:
        return []
    found = []
    owner = os.getuid()
    try:
        with os.scandir("/proc") as entries:
            for entry in entries:
                if _cancelled(cancel_event) or (deadline is not None and time.monotonic() >= deadline):
                    raise ValueError("No se completó la comprobación de instaladores; se omite esta caché.")
                if not entry.name.isdigit() or int(entry.name) == os.getpid():
                    continue
                directory = Path(entry.path)
                try:
                    if entry.stat(follow_symlinks=False).st_uid != owner:
                        continue
                    argv = [part.decode(errors="replace") for part in (directory / "cmdline").read_bytes().split(b"\0") if part]
                    try:
                        executable_name = Path(os.readlink(directory / "exe")).name
                    except OSError:
                        executable_name = ""
                    role = _cache_process_role(action_id, argv, executable_name)
                    if role:
                        found.append({"pid": int(entry.name), "program": role})
                except (FileNotFoundError, ProcessLookupError):
                    continue
                except PermissionError as exc:
                    raise ValueError("No se pudo comprobar si la caché está en uso; no se limpia.") from exc
    except OSError as exc:
        raise ValueError("No se pudo consultar la actividad de instaladores; no se limpia la caché.") from exc
    return found


def clean_home_action(action_id: str, home: Path | str | None = None,
                      dry_run: bool = False, cancel_event: Any = None,
                      progress: Callable[[str], Any] | None = None) -> dict[str, Any]:
    """Delete contents of three allowlisted caches using directory FDs.

    Never follows symlinks, crosses mounts, deletes other owners' files, or
    accepts a caller-supplied target path. Cache directories themselves remain.
    uv is intentionally excluded: its cache has locking rules and may be the
    live source of packages installed with symlink link mode.
    """
    if action_id not in _CACHE_ACTIONS:
        raise ValueError("Acción de limpieza personal no permitida.")
    home = Path.home() if home is None else Path(home)
    home = home.absolute()
    if str(home) == "/":
        raise ValueError("La raíz no es una carpeta personal permitida.")
    _assert_no_symlink_ancestors(home)
    owner = os.getuid()
    root_fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    target_fd = None
    result: dict[str, Any] = {"action": action_id, "path": str(home.joinpath(*_CACHE_ACTIONS[action_id])),
        "deleted_files": 0, "candidate_files": 0, "bytes": 0, "errors": [], "dry_run": bool(dry_run), "cancelled": False}
    before = os.statvfs(home)
    mounts = _mount_paths()
    try:
        root_s = os.fstat(root_fd)
        if root_s.st_uid != owner:
            raise ValueError("La carpeta personal no pertenece al usuario actual.")
        device = root_s.st_dev
        current_fd = root_fd
        opened = []
        current_path = home
        try:
            for part in _CACHE_ACTIONS[action_id]:
                current_path /= part
                if str(current_path) in mounts:
                    raise ValueError("La caché es un punto de montaje; no se limpia.")
                try:
                    fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current_fd)
                except FileNotFoundError:
                    return result
                opened.append(fd)
                s = os.fstat(fd)
                if s.st_uid != owner or s.st_dev != device:
                    raise ValueError("Propietario o sistema de archivos inesperado en la caché.")
                current_fd = fd
            target_fd = current_fd
            active = _active_cache_users(action_id)
            if active:
                processes = ", ".join(f"{row['program']} (PID {row['pid']})" for row in active)
                raise ValueError("Hay operaciones activas que pueden usar esta caché: " + processes + ". Espera a que terminen.")

            def walk(directory_fd: int, directory_path: Path) -> None:
                if _cancelled(cancel_event):
                    return
                try:
                    names = os.listdir(directory_fd)
                except OSError as exc:
                    result["errors"].append(str(exc))
                    return
                for name in names:
                    if _cancelled(cancel_event):
                        return
                    path = directory_path / name
                    try:
                        s = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                        if s.st_uid != owner or s.st_dev != device or str(path) in mounts:
                            result["errors"].append(f"Se omitió por propietario o montaje: {path}")
                            continue
                        if stat.S_ISLNK(s.st_mode):
                            result["errors"].append(f"Se omitió el enlace simbólico: {path}")
                        elif stat.S_ISDIR(s.st_mode):
                            child_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory_fd)
                            try:
                                child = os.fstat(child_fd)
                                if child.st_dev != device or child.st_uid != owner:
                                    continue
                                walk(child_fd, path)
                            finally:
                                os.close(child_fd)
                            if not dry_run and not _cancelled(cancel_event):
                                try:
                                    os.rmdir(name, dir_fd=directory_fd)
                                except OSError:
                                    pass  # A skipped file or active writer can keep the directory.
                        elif stat.S_ISREG(s.st_mode):
                            if not dry_run:
                                os.unlink(name, dir_fd=directory_fd)
                                result["deleted_files"] += 1
                            result["candidate_files"] += 1
                            result["bytes"] += s.st_blocks * 512 if s.st_nlink == 1 else 0
                        # Sockets, devices, FIFOs and all other special files are left alone.
                    except FileNotFoundError:
                        continue
                    except OSError as exc:
                        result["errors"].append(f"{path}: {exc.strerror or exc}")
                    if result["candidate_files"] and result["candidate_files"] % 500 == 0:
                        _progress(progress, f"Procesados {result['candidate_files']} archivos de caché…")

            walk(target_fd, current_path)
        finally:
            for fd in reversed(opened):
                os.close(fd)
        result["cancelled"] = _cancelled(cancel_event)
        after = os.statvfs(home)
        result["recovered_bytes"] = 0 if dry_run else (after.f_bavail - before.f_bavail) * after.f_frsize
        return result
    finally:
        os.close(root_fd)
