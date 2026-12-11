"""Small, explicit English/Spanish presentation catalog.

Scanning results, commands and persisted history stay in their original form.
The UI translates a copy when rendering. Importing this module never imports Qt.
"""
from __future__ import annotations

from copy import deepcopy
import os
import re
from typing import Any, Mapping


def _locale_language(value: str) -> str | None:
    """Recognize supported locales, ignoring the process-only C/POSIX locale."""
    base = re.split(r"[_.@-]", value.strip().casefold(), maxsplit=1)[0]
    return base if base in {"en", "es"} else None


def detect_language(env: Mapping[str, str] | None = None) -> str:
    """Use an explicit preference, LANGUAGE, then locale variables; default to en.

    LANGUAGE deliberately precedes LC_ALL. Worker commands use LC_ALL=C/C.UTF8
    for stable parsing; that must not override the desktop's language preference.
    Unsupported language entries are skipped rather than guessed.
    """
    values = os.environ if env is None else env
    preference = values.get("ORBITA_LANGUAGE", "auto").strip().casefold()
    if preference in {"en", "es"}:
        return preference
    for item in values.get("LANGUAGE", "").split(":"):
        language = _locale_language(item)
        if language:
            return language
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        language = _locale_language(values.get(name, ""))
        if language:
            return language
    return "en"


_language = detect_language()


def set_language(code: str) -> str:
    """Set the UI language; auto re-reads the environment, without changing it."""
    global _language
    value = code.strip().casefold()
    if value not in {"auto", "en", "es"}:
        raise ValueError("Unsupported language: " + code)
    _language = detect_language() if value == "auto" else value
    return _language


def get_language() -> str:
    return _language


# Spanish is the source language in app.py, engine.py and privileged.py.
# Full phrases are intentional: global word replacement could alter filenames,
# executable names or user-provided error details.
CATALOG_EN = {
    "El sistema y la carpeta personal comparten un volumen; sus cifras de espacio libre se refieren al mismo disco.": "The system and home folder share a volume; their free-space figures refer to the same disk.",
    "Sin medir": "Not measured",
    "Ahora": "Now",
    "Cerrar": "Close",
    "Minimizar": "Minimize",
    "Maximizar": "Maximize",
    "Volver": "Back",
    "Revisar limpieza": "Review cleanup",
    "Tú decides qué se limpia.": "You choose what to clean.",
    "Revisa los elementos seleccionados y los comandos. El sistema pedirá autenticación para las acciones de /. Las estimaciones pueden compartir bloques de disco.": "Review the selected items and commands. System actions for / require authentication. Estimates may share disk blocks.",
    "Se eliminan los elementos elegidos. Las cachés pueden descargarse de nuevo; los registros y revisiones antiguas se retiran definitivamente.": "Selected items will be deleted. Caches can be downloaded again; old logs and revisions are removed permanently.",
    "Orbit · Espacio en tu equipo": "Orbit · Storage on your computer",
    "ESPACIO EN CLARO": "STORAGE, MADE CLEAR",
    "EXPLORAR": "EXPLORE",
    "Resumen": "Overview",
    "Sistema /": "System /",
    "Carpeta personal": "Home folder",
    "Archivos grandes": "Large files",
    "Actividad": "Activity",
    "Sistema": "System",
    "Personal": "Personal",
    "Sistema, Personal": "System, Personal",
    "Personal, Sistema": "Personal, System",
    "TUS VOLÚMENES": "YOUR VOLUMES",
    "Acerca de Orbit  ↗": "About Orbit  ↗",
    "TU EQUIPO  /  RESUMEN": "YOUR COMPUTER  /  OVERVIEW",
    "TU EQUIPO  /  ": "YOUR COMPUTER  /  ",
    "RESUMEN": "OVERVIEW",
    "SISTEMA /": "SYSTEM /",
    "CARPETA PERSONAL": "HOME FOLDER",
    "ARCHIVOS GRANDES": "LARGE FILES",
    "ACTIVIDAD": "ACTIVITY",
    "Listo para explorar": "Ready to explore",
    "Analizar equipo": "Scan computer",
    "Detener análisis": "Stop scan",
    "Analizando…": "Scanning…",
    "Midiendo carpetas sin modificar archivos…": "Measuring folders without changing files…",
    "Deteniendo el análisis…": "Stopping the scan…",
    "Elige qué quieres limpiar": "Choose what to clean",
    "El análisis no modifica tus archivos.": "Scanning does not change your files.",
    "Limpiar selección": "Clean selection",
    "Espacio crítico": "Critically low space",
    "Poco espacio": "Low space",
    "Disponible": "Available",
    "disponibles": "available",
    "ocupado": "used",
    " disponibles": " available",
    "disponibles de ": "available of ",
    "Revisar volumen  →": "Review volume  →",
    "Tu espacio, en claro.": "Your storage, made clear.",
    "Comprende qué ocupa tu equipo. Recupera espacio con cada decisión.": "Understand what fills your computer. Free up space with every decision.",
    "Oportunidades de limpieza": "Cleanup opportunities",
    " detectadas": " found",
    "Selecciona un elemento para preparar su limpieza.": "Select an item to prepare its cleanup.",
    "El análisis encontrará las cachés y versiones antiguas que puedes revisar.": "The scan will find caches and old versions for you to review.",
    "Ver todas en Sistema y Carpeta personal  →": "View all in System and Home folder  →",
    "Por qué vuelve a llenarse": "Why storage fills up again",
    "Las actualizaciones dejan restos": "Updates leave files behind",
    "APT conserva instaladores y Snap guarda revisiones anteriores. Puedes revisar ambos en Sistema /.": "APT keeps installers and Snap keeps previous revisions. Review both under System /.",
    "Tus aplicaciones tienen peso": "Applications take up space",
    "Los entornos científicos y las aplicaciones de escritorio ocupan varios gigabytes. Revisa sus carpetas antes de decidir.": "Scientific environments and desktop applications use several gigabytes. Review their folders before deciding.",
    "Las cachés crecen con el uso": "Caches grow with use",
    "Navegadores, música y herramientas de desarrollo vuelven a generar datos temporales.": "Browsers, music apps and development tools keep generating temporary data.",
    "/ y /home están en particiones distintas. Cada limpieza recupera espacio solo en su volumen.": "/ and /home are on separate partitions. Each cleanup frees space only on its own volume.",
    "Seleccionar ": "Select ",
    "Ver alcance y comandos": "View scope and commands",
    "Ver detalles de ": "View details of ",
    "Revisión recomendada": "Review recommended",
    "Caché o versión anterior": "Cache or previous version",
    " seleccionados · hasta ": " selected · up to ",
    "Tu carpeta personal.": "Your home folder.",
    "Aplicaciones del sistema, versiones anteriores y cachés de actualización.": "System applications, previous versions and update caches.",
    " · Descargas, aplicaciones, entornos y cachés personales.": " · Downloads, applications, environments and personal caches.",
    "UNA MEDICIÓN, CADA VEZ MÁS ÚTIL": "EVERY SCAN TELLS YOU MORE",
    "El crecimiento empieza aquí.": "Track growth from here.",
    "Orbit comparará los próximos análisis para mostrar qué categorías están creciendo.": "Orbit will compare future scans to show which categories are growing.",
    "de cambio frente al análisis anterior del volumen.": "change since the previous scan of this volume.",
    "Último análisis: ": "Last scan: ",
    "Dónde está el espacio": "Where your space goes",
    "CATEGORÍA": "CATEGORY",
    "UBICACIÓN": "LOCATION",
    "TAMAÑO": "SIZE",
    "CAMBIO": "CHANGE",
    "REVISAR": "REVIEW",
    "Carpeta": "Folder",
    "Abrir  ↗": "Open  ↗",
    "Las filas con ↳ desglosan su carpeta superior. ≥ indica una medida parcial; los tamaños desconocidos aparecen como sin medir.": "Rows marked ↳ break down their parent folder. ≥ indicates a partial measurement; unknown sizes are shown as not measured.",
    "Analiza este volumen para ver sus carpetas y tamaños.": "Scan this volume to see its folders and sizes.",
    "Analizar volumen": "Scan volume",
    "Puedes recuperar espacio aquí": "You can free up space here",
    "Ver rutas no medidas y detalles del análisis  →": "View unmeasured paths and scan details  →",
    "Detalles del análisis": "Scan details",
    "Un tamaño desconocido no equivale a cero.": "An unknown size does not mean zero.",
    "Revisión personal": "Personal review",
    "Estas ubicaciones contienen datos que conviene gestionar desde su aplicación.": "Manage the data in these locations from their respective applications.",
    "Papelera": "Trash",
    "Revisa el contenido antes de vaciarla. El espacio se recupera al vaciar la papelera.": "Review the contents before emptying the Trash. Space is freed when the Trash is emptied.",
    "Revisar papelera": "Review Trash",
    "Esta carpeta mezcla caché y perfiles. Usa Configuración → Almacenamiento → Borrar caché en Spotify.": "This folder contains caches and profiles. Use Settings → Storage → Clear cache in Spotify.",
    "Ver cómo gestionar": "See how to manage",
    "Gestionar almacenamiento de Spotify": "Manage Spotify storage",
    "Limpia desde Spotify.": "Clean up from Spotify.",
    "En Spotify, abre Configuración → Almacenamiento → Borrar caché. Spotify distingue esa caché de las descargas. La carpeta local también contiene datos de perfil y de sesión.": "In Spotify, open Settings → Storage → Clear cache. Spotify distinguishes this cache from downloads. The local folder also contains profile and session data.",
    "El tamaño mostrado corresponde a la carpeta completa; la aplicación decide cuánto puede recuperar.": "The size shown is for the whole folder; the application determines how much space it can free.",
    "Ver ayuda oficial": "View official help",
    "Abrir Spotify": "Open Spotify",
    "Lo grande, a la vista.": "Large files, in plain sight.",
    "Explora archivos de tus análisis y ábrelos en su carpeta para decidir qué conservar.": "Explore files found in your scans and open their folders to decide what to keep.",
    "Buscar por nombre o ubicación…": "Search by name or location…",
    "Desde 200 MB": "From 200 MB",
    "Desde 500 MB": "From 500 MB",
    "Desde 1 GB": "From 1 GB",
    "ARCHIVO Y UBICACIÓN": "FILE AND LOCATION",
    "MODIFICADO": "MODIFIED",
    "Mostrar en carpeta  ↗": "Show in folder  ↗",
    "Los archivos personales se revisan individualmente.": "Review personal files individually.",
    "Todavía no hay archivos medidos con este filtro.": "No measured files match this filter yet.",
    "Cada decisión cuenta.": "Every decision counts.",
    "Un registro local de tus limpiezas, los comandos y el espacio recuperado.": "A local record of your cleanups, commands and recovered space.",
    "Tu historial se guarda únicamente en este equipo.": "Your history is stored only on this computer.",
    "Aún no has realizado una limpieza con Orbit. Al hacerlo verás aquí el resultado y sus comandos.": "You have not run a cleanup with Orbit yet. Its results and commands will appear here.",
    "Limpieza completada": "Cleanup completed",
    "Limpieza con detalles por revisar": "Cleanup needs review",
    " recuperados": " recovered",
    "Ver registro": "View log",
    "Abrir carpeta del historial  ↗": "Open history folder  ↗",
    "El espacio recuperado se mide por volumen. La actividad de otras aplicaciones puede influir en el resultado.": "Recovered space is measured per volume. Other applications' activity may affect the result.",
    "Registro de limpieza": "Cleanup log",
    "Análisis en curso": "Scan in progress",
    "Espera a que termine el análisis o detenlo antes de limpiar.": "Wait for the scan to finish or stop it before cleaning.",
    "Análisis detenido. Los resultados parciales siguen disponibles.": "Scan stopped. Partial results remain available.",
    "Análisis finalizado. Revisa el alcance antes de limpiar.": "Scan finished. Review the scope before cleaning.",
    "Espacio recuperado": "Recovered space",
    "Limpieza en curso": "Cleanup in progress",
    "Espera a que termine la limpieza para cerrar Orbit.": "Wait for the cleanup to finish before closing Orbit.",
    "Finalizando el análisis para cerrar…": "Finishing the scan before closing…",
    "Tu espacio, en claro.\n\nAplicación nativa instalada en tu carpeta personal. El análisis no elimina datos. Cada limpieza requiere selección y revisión; las acciones del sistema piden autenticación.\n\nLos tamaños se muestran en unidades de 1024 bytes. Las cachés volverán a crecer con el uso y las actualizaciones.": "Your storage, made clear.\n\nA native application installed in your home folder. Scanning does not delete data. Every cleanup requires selection and review; system actions require authentication.\n\nSizes use units of 1024 bytes. Caches will grow again with use and updates.",
    "Autoriza la limpieza en la ventana del sistema…": "Authorize the cleanup in the system dialog…",
    "Análisis parcial: ": "Partial scan: ",
    "Análisis · ": "Scan · ",
    "Actualizado · ": "Updated · ",
    "Limpieza terminada · ": "Cleanup finished · ",
    "Limpiando ": "Cleaning ",
    "Limpiar ": "Clean ",
    " elementos": " items",
    ". Revisa el registro.": ". Review the log.",
    "Orbit · Analiza / y tu carpeta personal": "Orbit · Scan / and your home folder",
    "Abrir sin iniciar un análisis": "Open without starting a scan",
    "Guardar una captura de la ventana de la aplicación": "Save a screenshot of the application window",
    "No se pudo guardar el registro: ": "Could not save the log: ",
    "La limpieza administrativa terminó con código ": "Administrative cleanup exited with code ",
    "Algunas rutas no se pudieron medir por permisos o tiempo. Consulta los detalles del volumen: ": "Some paths could not be measured due to permissions or time limits. Check the volume details: ",
    # Engine categories and suggestions.
    "Arranque": "Boot",
    "Kernels y archivos necesarios para arrancar.": "Kernels and files required to boot.",
    "Configuración": "Configuration",
    "Configuración de Ubuntu y sus servicios.": "Ubuntu and service configuration.",
    "Datos de servicios": "Service data",
    "Contenido gestionado por servicios locales.": "Content managed by local services.",
    "Carpeta de administrador": "Administrator folder",
    "Puede requerir permisos para medirla.": "Measuring this folder may require additional permissions.",
    "Temporales": "Temporary files",
    "Archivos temporales; pueden estar en uso.": "Temporary files; some may be in use.",
    "Aplicaciones adicionales": "Additional applications",
    "Aplicaciones instaladas fuera de /usr.": "Applications installed outside /usr.",
    "Datos del sistema": "System data",
    "Cachés, registros y datos de servicios.": "Caches, logs and service data.",
    "Software del sistema": "System software",
    "Programas y bibliotecas instalados.": "Installed programs and libraries.",
    "Cachés": "Caches",
    "Datos regenerables; algunas aplicaciones los usan mientras están abiertas.": "Regenerable data; some applications use it while open.",
    "Datos de aplicaciones": "Application data",
    "Incluye datos persistentes, perfiles y aplicaciones.": "Includes persistent data, profiles and applications.",
    "Historial, complementos y datos de Codex.": "Codex history, plugins and data.",
    "Aplicaciones personales": "Personal applications",
    "AppImages y aplicaciones personales.": "AppImages and personal applications.",
    "Descargas": "Downloads",
    "Archivos descargados; requieren revisión personal.": "Downloaded files; review them individually.",
    "Aplicaciones Flatpak": "Flatpak applications",
    "Perfiles y datos de aplicaciones Flatpak.": "Flatpak application profiles and data.",
    "Datos de Snap": "Snap data",
    "Configuración y datos de las aplicaciones Snap.": "Snap application settings and data.",
    "Documentos": "Documents",
    "Documentos y proyectos personales.": "Personal documents and projects.",
    "Datos de npm": "npm data",
    "Incluye caché de paquetes y registros de npm.": "Includes the npm package cache and logs.",
    "Entornos y paquetes de Anaconda.": "Anaconda environments and packages.",
    "Caché de pip": "pip cache",
    "Miniaturas": "Thumbnails",
    "Caché de uv": "uv cache",
    "Caché de descargas de npm": "npm download cache",
    "Desglose incluido en la carpeta superior; no se suma de nuevo.": "Included in the parent folder; not counted again.",
    "Midiendo directorios de la partición del sistema…": "Measuring folders on the system partition…",
    "Revisando cachés y revisiones antiguas de Snap…": "Checking caches and old Snap revisions…",
    "Buscando archivos grandes sin salir de esta partición…": "Looking for large files on this partition…",
    "El análisis excluye /home, /proc, /sys, /dev y los montajes de /snap. Los permisos pueden limitar los tamaños.": "The scan excludes /home, /proc, /sys, /dev and /snap mounts. Permissions may limit size measurements.",
    "Análisis del sistema completado.": "System scan completed.",
    "Midiendo cachés, aplicaciones y carpetas personales…": "Measuring caches, applications and personal folders…",
    "Desglosando las carpetas principales…": "Breaking down the main folders…",
    "Identificando cachés que se pueden regenerar…": "Finding regenerable caches…",
    "Buscando archivos personales grandes para revisar…": "Looking for large personal files to review…",
    "Análisis de la carpeta personal completado.": "Home folder scan completed.",
    "La medición alcanzó el límite de tiempo; se muestran resultados parciales.": "Measurement reached its time limit; partial results are shown.",
    "Medición cancelada; se muestran los resultados completados.": "Measurement cancelled; completed results are shown.",
    "Medición parcial por permisos o archivos cambiantes: ": "Partial measurement due to permissions or changing files: ",
    "límite de tiempo": "time limit",
    "cancelación": "cancellation",
    "No se pudo consultar Snap": "Could not query Snap",
    "No se completó la medición de ": "Measurement was not completed for ",
    "Se omitió el enlace simbólico: ": "Skipped symbolic link: ",
    "Se omitió una ruta que atraviesa enlaces simbólicos: ": "Skipped a path through symbolic links: ",
    "Se omitió otro sistema de archivos: ": "Skipped another filesystem: ",
    "Se omitió por propietario o montaje: ": "Skipped due to owner or mount point: ",
    "No se permiten enlaces simbólicos: ": "Symbolic links are not allowed: ",
    "No se pudo examinar ": "Could not inspect ",
    "No se pudo listar ": "Could not list ",
    "No se pudo guardar o comparar el historial: ": "Could not save or compare history: ",
    "El desglose de ": "The breakdown of ",
    " se limita a 2000 carpetas.": " is limited to 2000 folders.",
    "Procesados ": "Processed ",
    " archivos de caché…": " cache files…",
    "Hay ": "There are ",
    " revisiones deshabilitadas con otra revisión activa. Se pierde la vuelta a esas versiones.": " disabled revisions with another active revision. You will no longer be able to revert to those versions.",
    "Otros · ": "Other · ",
    "La búsqueda de archivos grandes es parcial para mantener ágil el análisis.": "The large-file search is partial to keep the scan responsive.",
    "Algunos archivos grandes no pudieron revisarse por permisos.": "Some large files could not be checked due to permissions.",
    "El desglose alcanzó su límite de tiempo; se mantienen las categorías principales.": "The breakdown reached its time limit; the main categories remain available.",
    "No se pudieron revisar todos los archivos sueltos de /.": "Not all loose files in / could be checked.",
    "Archivos de la raíz": "Root-level files",
    "Archivos sueltos, incluidos posibles archivos de intercambio (swap).": "Loose files, including possible swap files.",
    "Paquetes descargados de APT": "Downloaded APT packages",
    "Registros del sistema": "System logs",
    "Aplicaciones Snap instaladas": "Installed Snap applications",
    "Aplicaciones Flatpak instaladas": "Installed Flatpak applications",
    "Borra archivos de instalación ya descargados. Los programas instalados se conservan.": "Deletes downloaded installation files. Installed programs are kept.",
    "Versiones anteriores de Snap": "Previous Snap versions",
    "Registros archivados del sistema": "Archived system logs",
    "Reduce los registros archivados a 150 MiB. Los registros activos se conservan; la cifra es una estimación.": "Reduces archived logs to 150 MiB. Active logs are kept; the size is an estimate.",
    "Caché de descargas de Snap": "Snap download cache",
    "Requiere administrador para medir y limpiar archivos sin otros enlaces. Solo se ejecuta con Snap sin operaciones pendientes; las aplicaciones siguen abiertas. Tamaño pendiente de verificar.": "Requires administrator access to measure and clean files with no other links. Runs only when Snap has no pending operations; applications remain open. Size has not yet been verified.",
    "Datos personales o de aplicaciones. Revisión manual; no eliminable automáticamente.": "Personal or application data. Review manually; automatic deletion is not available.",
    "Archivos sueltos de la carpeta personal": "Loose files in your home folder",
    "Archivos de nivel superior, incluidos los ocultos. Revisión manual; no eliminable automáticamente.": "Top-level files, including hidden files. Review manually; automatic deletion is not available.",
    "La carpeta personal debe ser un directorio real, no un enlace.": "The home folder must be a real directory, not a link.",
    "El análisis personal alcanzó el límite de 80 segundos; los resultados incompletos se indican como parciales.": "The home scan reached its 80-second limit; incomplete results are marked as partial.",
    "/home está en una partición distinta: liberar espacio aquí no aumenta el disponible de /.": "/home is on a separate partition: freeing space here does not increase free space on /.",
    "Formato de historial inesperado.": "Unexpected history format.",
    "Directorio de historial inseguro.": "Unsafe history directory.",
    "El historial excede el límite de lectura.": "History exceeds the read limit.",
    "Elimina solo el contenido de esta caché. Puede descargarse o generarse de nuevo; cierra primero la herramienta que la usa.": "Deletes only this cache's contents. They can be downloaded or generated again; close the tool that uses the cache first.",
    "Acción de limpieza personal no permitida.": "Home cleanup action is not allowed.",
    "La raíz no es una carpeta personal permitida.": "The filesystem root cannot be used as a home folder.",
    "No se pudieron comprobar los puntos de montaje; no se limpia la caché.": "Mount points could not be verified; the cache will not be cleaned.",
    "La carpeta personal no pertenece al usuario actual.": "The home folder does not belong to the current user.",
    "La caché es un punto de montaje; no se limpia.": "The cache is a mount point; it will not be cleaned.",
    "Propietario o sistema de archivos inesperado en la caché.": "Unexpected cache owner or filesystem.",
    # Privileged helper messages. Command/output/transcript records are preserved.
    "--log debe ser un archivo nuevo .jsonl absoluto dentro de un directorio outputs.": "--log must be a new absolute .jsonl file inside an outputs directory.",
    "Ruta de log no permitida.": "Log path is not allowed.",
    "El directorio de logs permite escritura a terceros.": "The log directory allows other users to write.",
    "El comando alcanzó su límite de tiempo.": "The command reached its time limit.",
    "Tiempo agotado. Si era una operación Snap, consulta snap changes antes de repetir.": "Time limit reached. For a Snap operation, check snap changes before trying again.",
    "No se reconoce la tabla de aplicaciones Snap.": "The Snap application table is not recognized.",
    "Fila de Snap incompleta; no se elimina nada.": "Incomplete Snap row; nothing will be deleted.",
    "Nombre o revisión de Snap inesperados.": "Unexpected Snap name or revision.",
    "Hay varias revisiones activas para una aplicación; no se elimina nada.": "An application has multiple active revisions; nothing will be deleted.",
    "Snap tiene operaciones pendientes. Espera a que terminen.": "Snap has pending operations. Wait for them to finish.",
    "No se pueden comprobar las revisiones activas.": "Active revisions could not be verified.",
    "Cambió una revisión activa durante la limpieza. Se detiene Snap.": "An active revision changed during cleanup. Snap cleanup is stopping.",
    "La revisión ya no es candidata.": "The revision is no longer a cleanup candidate.",
    "Cambió la lista de revisiones activas; requiere revisión.": "The active revision list changed; review is required.",
    "Propietario o permisos inesperados en la caché de Snap.": "Unexpected Snap cache owner or permissions.",
    "Caché de Snap regenerable eliminada.": "Regenerable Snap cache removed.",
    "Cambió una revisión activa durante la limpieza de caché.": "An active revision changed during cache cleanup.",
    "Acción no permitida.": "Action is not allowed.",
    "Esta acción necesita autenticación de administrador.": "This action requires administrator authentication.",
    "Se necesita autenticación de administrador.": "Administrator authentication is required.",
    "Limpieza limitada del sistema para Orbit.": "Limited system cleanup for Orbit.",
    "Archivo nuevo .jsonl en un directorio outputs, o - para stdout.": "A new .jsonl file in an outputs directory, or - for stdout.",
    "Comienza la limpieza autorizada.": "Authorized cleanup is starting.",
    "El inventario de paquetes cambió durante la ejecución; requiere revisión.": "The package inventory changed during execution; review is required.",
    "dpkg informa de una anomalía; revisa el registro.": "dpkg reports an issue; review the log.",
    "Limpieza completada; inventarios comprobados.": "Cleanup completed; inventories verified.",
    "Limpieza interrumpida por señal ": "Cleanup interrupted by signal ",
    "Falló ": "Failed: ",
    " (código ": " (exit code ",
    "Estado inesperado de ": "Unexpected state for ",
    "No se detuvo ": "Did not stop: ",
    "; se conserva la caché.": "; the cache is being kept.",
    "No coincide el estado final de ": "The final state does not match for ",
    "No se pudieron restaurar estos servicios: ": "These services could not be restored: ",
    # Preferences and revised interface labels.
    "Idioma": "Language",
    "Automático · idioma del sistema": "Automatic · system language",
    "Inglés": "English",
    "Español": "Español",
    "Preferencias": "Preferences",
    "Transparencia sutil": "Subtle transparency",
    "Reducir transparencia": "Reduce transparency",
    "Solo en este equipo": "On this device",
    "ALMACENAMIENTO LOCAL": "LOCAL STORAGE",
    "TU ESPACIO": "YOUR STORAGE",
    "Volver a analizar": "Scan again",
    "Ver todas las oportunidades": "View all opportunities",
    "Archivos": "Files",
    "Detectado del sistema": "Detected from your system",
    "Cambiar el idioma reinicia solo la interfaz; las mediciones se conservan.": "Changing the language only reloads the interface; your measurements are preserved.",

}


def _rule(pattern: str, template: str, *translated_fields: str):
    def render(match: re.Match[str]) -> str:
        values = match.groupdict()
        for field in translated_fields:
            values[field] = tr(values[field])
        return template.format_map(values)
    return re.compile(pattern, re.DOTALL), render


_SIZE = r"(?:[+−-]?[\d.,]+\s*(?:B|KB|MB|GB|TB|KiB|MiB|GiB|TiB)|Sin medir|Not measured)"
_RULES = (
    _rule(r"Limpiar (?P<count>\d+) elementos", "Clean {count} items"),
    _rule(r"(?P<count>\d+) detectadas", "{count} found"),
    _rule(r"(?P<count>\d+) seleccionados · hasta (?P<size>" + _SIZE + r")", "{count} selected · up to {size}", "size"),
    _rule(r"(?P<size>" + _SIZE + r") disponibles", "{size} available", "size"),
    _rule(r"disponibles de (?P<size>" + _SIZE + r")", "available of {size}", "size"),
    _rule(r"Limpieza terminada · (?P<size>" + _SIZE + r") recuperados", "Cleanup finished · {size} recovered", "size"),
    _rule(r"(?P<size>" + _SIZE + r") recuperados\.\n\nPuedes consultar los comandos y los resultados en Actividad\.", "{size} recovered.\n\nYou can view the commands and results in Activity.", "size"),
    _rule(r"(?P<prefix>[^\n]+ · )(?P<size>" + _SIZE + r") recuperados", "{prefix}{size} recovered", "size"),
    _rule(r"(?P<size>" + _SIZE + r") recuperados", "{size} recovered", "size"),
    _rule(r"Hay (?P<count>\d+) revisiones deshabilitadas con otra revisión activa\. Se pierde la vuelta a esas versiones\.", "There are {count} disabled revisions with another active revision. You will no longer be able to revert to those versions."),
    _rule(r"Otros · (?P<relative>.+)", "Other · {relative}"),
    _rule(r"El desglose de (?P<path>.+) se limita a (?P<count>\d+) carpetas\.", "The breakdown of {path} is limited to {count} folders."),
    _rule(r"Procesados (?P<count>\d+) archivos de caché…", "Processed {count} cache files…"),
    _rule(r"Se omitió el enlace simbólico: (?P<path>.+)", "Skipped symbolic link: {path}"),
    _rule(r"Se omitió una ruta que atraviesa enlaces simbólicos: (?P<path>.+)", "Skipped a path through symbolic links: {path}"),
    _rule(r"Se omitió otro sistema de archivos: (?P<path>.+)", "Skipped another filesystem: {path}"),
    _rule(r"Se omitió por propietario o montaje: (?P<path>.+)", "Skipped due to owner or mount point: {path}"),
    _rule(r"No se permiten enlaces simbólicos: (?P<path>.+)", "Symbolic links are not allowed: {path}"),
    _rule(r"No se completó la medición de (?P<path>.+)\.", "Measurement of {path} was not completed."),
    _rule(r"No se pudo examinar (?P<path>.+): (?P<error>.+)", "Could not inspect {path}: {error}"),
    _rule(r"No se pudo listar (?P<path>.+): (?P<error>.+)", "Could not list {path}: {error}"),
    _rule(r"Medición parcial por permisos o archivos cambiantes: (?P<detail>.+)", "Partial measurement due to permissions or changing files: {detail}"),
    _rule(r"No se pudo consultar Snap: (?P<reason>.+)", "Could not query Snap: {reason}", "reason"),
    _rule(r"No se pudo consultar Snap\.", "Could not query Snap."),
    _rule(r"No se pudo guardar o comparar el historial: (?P<error>.+)", "Could not save or compare history: {error}"),
    _rule(r"No se pudo guardar el registro: (?P<error>.+)", "Could not save the log: {error}"),
    _rule(r"La limpieza administrativa terminó con código (?P<code>\d+)\. Revisa el registro\.", "Administrative cleanup exited with code {code}. Review the log."),
    _rule(r"Limpieza interrumpida por señal (?P<signal>\d+)\.", "Cleanup interrupted by signal {signal}."),
    _rule(r"Falló (?P<command>.+) \(código (?P<code>-?\d+)\)\.", "{command} failed (exit code {code})."),
    _rule(r"Estado inesperado de (?P<unit>[^:\n]+): (?P<state>.+)\.", "Unexpected state for {unit}: {state}."),
    _rule(r"No se detuvo (?P<unit>[^;\n]+); se conserva la caché\.", "{unit} did not stop; the cache is being kept."),
    _rule(r"No coincide el estado final de (?P<unit>.+)\.", "The final state of {unit} does not match."),
    _rule(r"No se pudieron restaurar estos servicios: (?P<units>.+)", "These services could not be restored: {units}"),
    _rule(r"Limpiando (?P<title>.+)…", "Cleaning {title}…", "title"),
    _rule(r"Seleccionar (?P<title>.+)", "Select {title}", "title"),
    _rule(r"Ver detalles de (?P<title>.+)", "View details of {title}", "title"),
    _rule(r"(?P<scope>Sistema /|Carpeta personal) · (?P<risk>Revisión recomendada|Caché o versión anterior)", "{scope} · {risk}", "scope", "risk"),
    _rule(r"TU EQUIPO  /  (?P<title>RESUMEN|SISTEMA /|CARPETA PERSONAL|ARCHIVOS GRANDES|ACTIVIDAD)", "YOUR COMPUTER  /  {title}", "title"),
    _rule(r"Análisis · (?P<stamp>.+)", "Scan · {stamp}"),
    _rule(r"Último análisis: (?P<stamp>.+)", "Last scan: {stamp}"),
    _rule(r"Actualizado · (?P<stamp>.+)", "Updated · {stamp}"),
    _rule(r"Análisis parcial: (?P<detail>.+)", "Partial scan: {detail}", "detail"),
    _rule(r"El espacio recuperado se mide por volumen\. La actividad de otras aplicaciones puede influir en el resultado\.(?P<details>\n\n.*)", "Recovered space is measured per volume. Other applications' activity may affect the result.{details}"),
    _rule(r"(?P<path>.+) · Descargas, aplicaciones, entornos y cachés personales\.", "{path} · Downloads, applications, environments and personal caches."),
    _rule(r"Algunas rutas no se pudieron medir por permisos o tiempo\. Consulta los detalles del volumen: (?P<volumes>Sistema|Personal|Sistema, Personal|Personal, Sistema)\.", "Some paths could not be measured due to permissions or time limits. Check the volume details: {volumes}.", "volumes"),
    _rule(r"(?P<title>.+) · (?P<size>" + _SIZE + r")", "{title} · {size}", "title", "size"),
    _rule(r"↳  (?P<title>.+)", "↳  {title}", "title"),
)


def tr(text: str) -> str:
    """Translate known presentation text only; unknown text is unchanged."""
    if get_language() == "es" or not isinstance(text, str):
        return text
    if text in CATALOG_EN:
        return CATALOG_EN[text]
    for pattern, render in _RULES:
        match = pattern.fullmatch(text)
        if match:
            return render(match)
    return text


_PRESENTATION_KEYS = frozenset({"title", "description", "warnings", "messages", "message"})
_PROTECTED_KEYS = frozenset({
    "path", "paths", "root_path", "target_path", "source_path", "destination_path",
    "action", "actions", "id", "ids", "key", "keys", "identifier", "identifiers",
    "command", "commands", "argv", "args", "transcript", "transcripts",
    "history", "history_id", "history_ids", "scan_history", "name", "filename",
    "revision", "active_revision", "scanned_at", "at", "time", "timestamp",
    "scope", "volume", "scan_kind", "kind", "status", "event", "url", "uri",
    "inventory", "inventories", "package_inventory", "snap_inventory",
    "installed_packages", "active_snaps", "disabled_snaps",
})


def localize_data(dict_or_list: dict | list) -> dict | list:
    """Return a presentation copy without mutating data or machine identifiers.

    Lists under warnings/messages contain presentation strings. Bare lists of
    strings have no presentation context and remain unchanged. Protected fields
    also protect nested values, so transcripts/commands are never translated.
    """
    def visit(value: Any, presentation: bool = False) -> Any:
        if isinstance(value, dict):
            # Helper command output is an audit record, not a UI message, even
            # when a command happens to print a catalog entry verbatim.
            if value.get("event") in ("command", "output", "transcript"):
                return deepcopy(value)
            return {
                key: deepcopy(item) if key in _PROTECTED_KEYS
                else visit(item, key in _PRESENTATION_KEYS)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [visit(item, presentation) for item in value]
        if isinstance(value, tuple):
            return tuple(visit(item, presentation) for item in value)
        if presentation and isinstance(value, str):
            return tr(value)
        return deepcopy(value)

    return visit(dict_or_list)


_QT_BUTTONS_ES = {
    "OK": "Aceptar", "Cancel": "Cancelar", "Close": "Cerrar",
    "Yes": "Sí", "No": "No", "Yes to All": "Sí a todo", "No to All": "No a todo",
    "Open": "Abrir", "Save": "Guardar", "Save All": "Guardar todo",
    "Apply": "Aplicar", "Reset": "Restablecer", "Restore Defaults": "Restaurar valores predeterminados",
    "Help": "Ayuda", "Discard": "Descartar", "Abort": "Abortar",
    "Retry": "Reintentar", "Ignore": "Omitir",
}


def qt_translator(parent=None):
    """Create a lazy Qt translator for standard buttons; keep it alive in the UI.

    Install on QApplication. The translator consults get_language() on each call.
    Unknown Qt text falls back to Qt's own translators and source messages.
    """
    from PyQt5.QtCore import QTranslator

    class ButtonTranslator(QTranslator):
        def isEmpty(self):
            return False

        def translate(self, context, sourceText, disambiguation=None, n=-1):
            if context not in {"QPlatformTheme", "QDialogButtonBox", "QMessageBox", "QFileDialog"}:
                return ""
            source = sourceText.replace("&", "")
            if source not in _QT_BUTTONS_ES:
                return ""
            if get_language() == "en":
                return sourceText
            translated = _QT_BUTTONS_ES[source]
            return "&" + translated if "&" in sourceText else translated

    return ButtonTranslator(parent)
