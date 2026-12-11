"""Native Qt desktop UI. All scanning and cleaning happens away from the UI thread."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid

from PyQt5 import QtCore as C, QtGui as G, QtWidgets as W, QtNetwork as N

from . import __version__, engine

BASE = Path(__file__).resolve().parents[1]
ASSETS = BASE / "assets"
HOME = Path.home()
STATE = Path(os.environ.get("ORBITA_STATE_DIR", str(HOME / ".local/state/orbita")))
SILVER = "#cccccc"
INK = "#f3f3f3"
MUTED = "#999999"
SWATCHES = ["#d2d2d2", "#aeaeae", "#929292", "#777777", "#5c5c5c", "#444444", "#303030"]

from .appearance import STYLE, GlassShell
from .i18n import tr, set_language, get_language, detect_language, localize_data


class LocalLabel(W.QLabel):
    def __init__(self, text="", parent=None):
        super().__init__(tr(str(text)), parent)

    def setText(self, text):
        super().setText(tr(str(text)))


class LocalButton(W.QPushButton):
    def __init__(self, text="", parent=None):
        super().__init__(tr(str(text)), parent)

    def setText(self, text):
        super().setText(tr(str(text)))


def information(parent, title, text):
    return W.QMessageBox.information(parent, tr(title), tr(text))


def install_qt_language(app):
    previous=getattr(app,"qt_language_translator",None)
    if previous:app.removeTranslator(previous)
    C.QLocale.setDefault(C.QLocale("es_BO" if get_language()=="es" else "en_US"))
    translator=C.QTranslator(app)
    if get_language()=="es" and translator.load("qtbase_es",C.QLibraryInfo.location(C.QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    app.qt_language_translator=translator



def human(value, precision=1):
    if value is None:
        return tr("Sin medir")
    n = max(0, float(value))
    for suffix in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or suffix == "TB":
            places=precision if n >= 10 or suffix in ("GB","TB") else 0
            locale=C.QLocale("es_BO" if get_language()=="es" else "en_US")
            locale.setNumberOptions(C.QLocale.OmitGroupSeparator)
            return locale.toString(float(n),"f",places)+" "+suffix
        n /= 1024


def stamp(value):
    try:
        if isinstance(value, str):
            import datetime
            dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
            seconds=int(dt.timestamp())
        else:
            seconds=int(value)
        locale=C.QLocale("es_BO" if get_language()=="es" else "en_US")
        return locale.toString(C.QDateTime.fromSecsSinceEpoch(seconds).toLocalTime(),"dd MMM · HH:mm")
    except (ValueError, TypeError, OverflowError):
        return tr("Ahora")


def label(text="", role=None, wrap=False):
    obj = LocalLabel(str(text))
    if role:
        obj.setObjectName(role)
    obj.setWordWrap(wrap)
    obj.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
    return obj


def vbox(widget=None, margins=0, spacing=10):
    lay = W.QVBoxLayout(widget)
    lay.setContentsMargins(margins, margins, margins, margins)
    lay.setSpacing(spacing)
    return lay


def hbox(widget=None, margins=0, spacing=10):
    lay = W.QHBoxLayout(widget)
    lay.setContentsMargins(margins, margins, margins, margins)
    lay.setSpacing(spacing)
    return lay


def frame(name="panel"):
    obj = W.QFrame()
    obj.setObjectName(name)
    return obj


def button(text, callback=None, primary=False):
    obj = LocalButton(text)
    obj.setCursor(C.Qt.PointingHandCursor)
    if primary:
        obj.setObjectName("primary")
    if callback:
        obj.clicked.connect(callback)
    return obj


def icon(name, size=20, color="#bdbdbd"):
    px = G.QPixmap(size * 2, size * 2)
    px.fill(C.Qt.transparent)
    p = G.QPainter(px)
    p.setRenderHint(G.QPainter.Antialiasing)
    p.scale(size * 2 / 24, size * 2 / 24)
    p.setPen(G.QPen(G.QColor(color), 1.55, C.Qt.SolidLine, C.Qt.RoundCap, C.Qt.RoundJoin))
    p.setBrush(C.Qt.NoBrush)
    if name == "grid":
        for x, y in [(3, 3), (14, 3), (3, 14), (14, 14)]:
            p.drawRoundedRect(C.QRectF(x, y, 7, 7), 2, 2)
    elif name == "drive":
        p.drawRoundedRect(C.QRectF(3, 5, 18, 14), 3, 3)
        p.drawLine(3, 14, 21, 14)
        p.drawPoint(17, 16)
    elif name == "home":
        p.drawPolyline(G.QPolygonF([C.QPointF(3, 11), C.QPointF(12, 3), C.QPointF(21, 11)]))
        p.drawPolyline(G.QPolygonF([C.QPointF(5, 10), C.QPointF(5, 21), C.QPointF(19, 21), C.QPointF(19, 10)]))
        p.drawRect(C.QRectF(10, 14, 4, 7))
    elif name == "files":
        p.drawRoundedRect(C.QRectF(7, 3, 13, 17), 2, 2)
        p.drawPolyline(G.QPolygonF([C.QPointF(4, 7), C.QPointF(3, 7), C.QPointF(3, 22), C.QPointF(15, 22)]))
        p.drawLine(11, 8, 16, 8)
        p.drawLine(11, 12, 16, 12)
    elif name == "history":
        p.drawEllipse(C.QRectF(3, 3, 18, 18))
        p.drawPolyline(G.QPolygonF([C.QPointF(12, 7), C.QPointF(12, 12), C.QPointF(16, 14)]))
    elif name == "refresh":
        p.drawArc(C.QRectF(4, 4, 16, 16), 25 * 16, 285 * 16)
        p.drawPolyline(G.QPolygonF([C.QPointF(18, 3), C.QPointF(20, 8), C.QPointF(15, 8)]))
    elif name == "spark":
        p.drawPolygon(G.QPolygonF([C.QPointF(12, 2), C.QPointF(15, 9), C.QPointF(22, 12), C.QPointF(15, 15), C.QPointF(12, 22), C.QPointF(9, 15), C.QPointF(2, 12), C.QPointF(9, 9)]))
    elif name == "folder":
        p.drawPolyline(G.QPolygonF([C.QPointF(3, 7), C.QPointF(3, 4), C.QPointF(10, 4), C.QPointF(13, 7), C.QPointF(21, 7), C.QPointF(21, 20), C.QPointF(3, 20), C.QPointF(3, 7), C.QPointF(21, 7)]))
    elif name == "chevron":
        p.drawPolyline(G.QPolygonF([C.QPointF(9, 6), C.QPointF(15, 12), C.QPointF(9, 18)]))
    elif name == "info":
        p.drawEllipse(C.QRectF(3, 3, 18, 18))
        p.drawLine(12, 11, 12, 17)
        p.drawPoint(12, 7)
    p.end()
    px.setDevicePixelRatio(2)
    return G.QIcon(px)


def usage(path):
    s = os.statvfs(str(path))
    total = s.f_blocks * s.f_frsize
    free = s.f_bavail * s.f_frsize
    return {"total": total, "free": free, "used": total - free, "percent": (1 - free / total) * 100 if total else 0}


class Ring(W.QWidget):
    def __init__(self, percent=0, parent=None):
        super().__init__(parent)
        self.percent = percent
        self.setFixedSize(112, 112)

    def paintEvent(self, _):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        r = C.QRectF(9, 9, self.width()-18, self.height()-18)
        p.setPen(G.QPen(G.QColor("#3a3a3a"), 8))
        p.drawEllipse(r)
        gradient = G.QConicalGradient(r.center(), 90)
        gradient.setColorAt(0, G.QColor("#f2f2f2"))
        gradient.setColorAt(.6, G.QColor("#9a9a9a"))
        gradient.setColorAt(1, G.QColor("#d9d9d9"))
        pen = G.QPen(G.QBrush(gradient), 8, C.Qt.SolidLine, C.Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 90*16, -int(min(100, self.percent)*3.6*16))
        p.setPen(G.QColor("#f2f2f2"))
        p.setFont(G.QFont("SF Pro Display", 23, G.QFont.DemiBold))
        p.drawText(self.rect().adjusted(0, -5, 0, 0), C.Qt.AlignCenter, f"{self.percent:.0f}%")
        p.setPen(G.QColor("#959595"))
        p.setFont(G.QFont("Inter", 8))
        p.drawText(self.rect().adjusted(0, 40, 0, 0), C.Qt.AlignCenter, "ocupado")


class StorageMeter(W.QWidget):
    """A static segmented meter: hover redraw only, no animation timer."""
    def __init__(self,percent,scope,parent=None):
        super().__init__(parent)
        self.percent=max(0,min(100,percent));self.scope=scope;self.hover=False
        self.setFixedHeight(13)
        self.setToolTip(f"{self.percent:.1f}% "+tr("ocupado"))

    def enterEvent(self,event):
        self.hover=True;self.update();super().enterEvent(event)

    def leaveEvent(self,event):
        self.hover=False;self.update();super().leaveEvent(event)

    def paintEvent(self,event):
        painter=G.QPainter(self);painter.setRenderHint(G.QPainter.Antialiasing)
        count=40;gap=3;w=(self.width()-gap*(count-1))/count
        full=self.percent/100*count
        for i in range(count):
            rect=C.QRectF(i*(w+gap),2,w,9)
            if i<full:
                shade=.86-.24*i/count
                color=G.QColor.fromRgbF(shade,shade,shade,.96 if self.hover else .87)
            else:
                color=G.QColor(185,185,185,45)
            painter.setPen(C.Qt.NoPen);painter.setBrush(color);painter.drawRoundedRect(rect,2,2)
        painter.end()


class CategoryBar(W.QWidget):
    def __init__(self, categories, total, parent=None):
        super().__init__(parent)
        self.categories, self.total = categories, max(1, total)
        self.setMinimumHeight(14)
        self.setMaximumHeight(14)

    def paintEvent(self, _):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        path = G.QPainterPath()
        path.addRoundedRect(C.QRectF(self.rect()), 6, 6)
        p.setClipPath(path)
        p.fillRect(self.rect(), G.QColor("#353535"))
        x = 0.
        for i, cat in enumerate(self.categories):
            val = max(0, cat.get("bytes") or 0)
            w = min(self.width()-x, self.width()*val/self.total)
            if w > 0:
                p.fillRect(C.QRectF(x, 0, max(0, w-2), self.height()), G.QColor(SWATCHES[i % len(SWATCHES)]))
                x += w


class Traffic(W.QPushButton):
    def __init__(self, role, callback):
        super().__init__()
        self.role = role
        self.setFixedSize(14, 14)
        colors={"close":("#ff625a","#e34841","#ff8b83"),"min":("#ffbd2f","#dfa11e","#ffd465"),"max":("#28c840","#18a92b","#5ade6c")}
        base,border,highlight=colors[role]
        self.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 "+highlight+",stop:0.35 "+base+",stop:1 "+base+");border:1px solid "+border+";border-radius:7px;padding:0;min-height:0;min-width:0;max-height:14px;max-width:14px;}QPushButton:hover{background:"+highlight+";}")
        self.setToolTip(tr({"close":"Cerrar", "min":"Minimizar", "max":"Maximizar"}[role]))
        self.setAccessibleName(self.toolTip())
        self.clicked.connect(callback)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.underMouse():
            p = G.QPainter(self)
            p.setPen(G.QPen(G.QColor("#2b2b2b"), 1))
            if self.role == "close":
                p.drawLine(5, 5, 9, 9); p.drawLine(9, 5, 5, 9)
            elif self.role == "min":
                p.drawLine(4, 7, 10, 7)
            else:
                p.drawLine(4, 10, 10, 4); p.drawPolyline(G.QPolygon([C.QPoint(6,4),C.QPoint(10,4),C.QPoint(10,8)])); p.drawPolyline(G.QPolygon([C.QPoint(4,6),C.QPoint(4,10),C.QPoint(8,10)]))


class DragArea(W.QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.pos = None
        self.setFixedHeight(31)
        l = hbox(self, 0, 8)
        for role, callback in [("close", window.close), ("min", window.showMinimized), ("max", window.toggle_max)]:
            l.addWidget(Traffic(role, callback))
        l.addStretch()

    def mousePressEvent(self, e):
        if e.button() == C.Qt.LeftButton:
            self.pos = e.globalPos()-self.window.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self.pos is not None and e.buttons() & C.Qt.LeftButton and not self.window.isMaximized():
            self.window.move(e.globalPos()-self.pos)

    def mouseReleaseEvent(self, _):
        self.pos = None

    def mouseDoubleClickEvent(self, _):
        self.window.toggle_max()


class ScanWorker(C.QThread):
    result = C.pyqtSignal(str, dict)
    message = C.pyqtSignal(str)
    failed = C.pyqtSignal(str)

    def __init__(self, scopes):
        super().__init__()
        self.scopes = scopes
        self.cancel_event = threading.Event()

    def run(self):
        try:
            for scope in self.scopes:
                if self.cancel_event.is_set():
                    break
                fn = engine.scan_system if scope == "system" else engine.scan_home
                data = fn(cancel_event=self.cancel_event, progress=self.message.emit)
                self.result.emit(scope, data)
        except Exception as e:
            self.failed.emit(str(e))


class CleanWorker(C.QThread):
    message = C.pyqtSignal(str)
    completed = C.pyqtSignal(dict)

    def __init__(self, suggestions):
        super().__init__()
        self.suggestions = suggestions

    def run(self):
        before = {"system": usage("/")["free"], "home": usage(HOME)["free"]}
        errors, transcript, cleaned, action_details = [], [], [], []
        system_step_home_change=0
        separate_volumes=os.stat("/").st_dev != os.stat(HOME).st_dev
        root_actions = list(dict.fromkeys(s["action"] for s in self.suggestions if s.get("scope") == "system"))
        if root_actions:
            cmd = ["/usr/bin/systemd-run", "--system", "--unit=orbit-clean-"+uuid.uuid4().hex[:12],
                   "--property=Type=exec", "--wait", "--collect", "--pipe", "--quiet",
                   "/usr/bin/python3", "-I", str(BASE/"orbita/privileged.py")]
            for action in root_actions:
                cmd += ["--action", action]
            self.message.emit("Autoriza la limpieza en la ventana del sistema…")
            try:
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, env={**os.environ, "LC_ALL":"C"})
                for line in p.stdout:
                    line = line.rstrip()
                    transcript.append(line)
                    try:
                        event = json.loads(line)
                        if event.get("event")=="action_result":
                            action_details.append({"scope":"system",**event})
                        msg = event.get("message") or event.get("command") or event.get("event") or line
                        if isinstance(msg, list):
                            msg = " ".join(str(v) for v in msg)
                        if event.get("level") == "error" or event.get("event") == "error" or event.get("status")=="error":
                            errors.append(str(msg))
                    except (ValueError, TypeError):
                        msg = line
                    self.message.emit(str(msg)[:300])
                code = p.wait()
                if code:
                    errors.append("La limpieza administrativa terminó con código " + str(code) + ". Revisa el registro.")
                else:
                    cleaned += root_actions
            except Exception as e:
                errors.append(str(e))
            # Snap also removes obsolete per-user revision data. Account for
            # that volume separately instead of counting only explicit home caches.
            if separate_volumes:
                system_step_home_change=usage(HOME)["free"]-before["home"]
        for item in self.suggestions:
            if item.get("scope") != "home":
                continue
            try:
                self.message.emit("Limpiando " + item["title"] + "…")
                result = engine.clean_home_action(item["action"])
                action_details.append({"scope":"home",**result})
                transcript.append(json.dumps(result, ensure_ascii=False))
                errors.extend(str(e) for e in result.get("errors", []))
                cleaned.append(item["action"])
            except Exception as e:
                errors.append(str(e))
        after = {"system": usage("/")["free"], "home": usage(HOME)["free"]}
        recovered={k:sum(max(0,row.get("recovered_bytes",0)) for row in action_details if row.get("scope")==k) for k in before}
        for k in before:
            if not any(row.get("scope")==k for row in action_details):
                recovered[k]=max(0,after[k]-before[k])
        if any(row.get("scope")=="home" for row in action_details):
            recovered["home"]+=max(0,system_step_home_change)
        if not separate_volumes:
            scopes={row.get("scope") for row in action_details}
            if scopes=={"system"}:recovered["home"]=0
            elif scopes=={"home"}:recovered["system"]=0
        self.completed.emit({"at":time.time(), "kind":"cleanup", "before":before, "after":after,
                             "recovered":recovered,
                             "system_step_home_change":system_step_home_change,
                             "net_change":{k:after[k]-before[k] for k in before},
                             "action_details":action_details,
                             "cleaned":cleaned, "errors":errors, "transcript":transcript})


class DetailDialog(W.QDialog):
    def __init__(self, title, description, commands=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr(title))
        self.resize(680, 420)
        l = vbox(self, 25, 16)
        l.addWidget(label(title, "sectionTitle"))
        l.addWidget(label(description, "muted", True))
        if commands:
            text = W.QPlainTextEdit("\n\n".join(tr(str(c)) for c in commands))
            text.setReadOnly(True)
            l.addWidget(text, 1)
        else:
            l.addStretch()
        b = button("Cerrar", self.accept)
        l.addWidget(b, 0, C.Qt.AlignRight)


class ConfirmDialog(W.QDialog):
    def __init__(self, suggestions, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Revisar limpieza"))
        self.resize(670, 560)
        l = vbox(self, 26, 16)
        l.addWidget(label("Tú decides qué se limpia.", "title"))
        l.addWidget(label("Revisa los elementos seleccionados y los comandos. El sistema pedirá autenticación para las acciones de /. Las estimaciones pueden compartir bloques de disco.", "muted", True))
        description = []
        for item in suggestions:
            description += [item["title"] + " · " + human(item.get("bytes")), item.get("description", ""), item.get("command", ""), ""]
        text = W.QPlainTextEdit("\n".join(tr(line) for line in description))
        text.setReadOnly(True)
        l.addWidget(text, 1)
        l.addWidget(label("Se eliminan los elementos elegidos. Las cachés pueden descargarse de nuevo; los registros y revisiones antiguas se retiran definitivamente.", "muted", True))
        row = hbox()
        row.addWidget(button("Volver", self.reject))
        row.addStretch()
        row.addWidget(button("Limpiar " + str(len(suggestions)) + " elementos", self.accept, True))
        l.addLayout(row)


class Window(W.QMainWindow):
    def __init__(self, auto_scan=True):
        super().__init__()
        self.setWindowTitle(tr("Orbit · Espacio en tu equipo"))
        self.setWindowIcon(G.QIcon(str(ASSETS/"orbita-256.png")))
        self.setWindowFlags(C.Qt.Window | C.Qt.FramelessWindowHint)
        self.setAttribute(C.Qt.WA_TranslucentBackground)
        available=W.QApplication.primaryScreen().availableGeometry()
        self.resize(min(1320,available.width()-32), min(870,available.height()-40))
        self.setMinimumSize(min(1020,available.width()-32), min(680,available.height()-40))
        self.snapshots, self.selected, self.nav_buttons = {}, set(), {}
        self.page = "overview"
        self.scan_worker = self.clean_worker = None
        self.pending_close = False
        settings=self.load_json(STATE/"settings.json",{})
        self.language_preference=getattr(W.QApplication.instance(),"language_preference",settings.get("language","auto"))
        self.reduce_transparency=bool(settings.get("reduce_transparency",False))
        self.activity = self.load_activity()
        self.profile = {}  # Public builds never load a machine-specific profile.
        try:
            for result in engine.get_history():
                v = str(result.get("volume", ""))
                scope = result.get("scan_kind") or ("system" if v in ("system", "/") else "home")
                self.snapshots[scope] = result
        except Exception:
            pass
        self.build_shell()
        if self.reduce_transparency:
            self.centralWidget().setProperty("reduceTransparency",True)
        self.render_page()
        C.QTimer.singleShot(700, self.analyze) if auto_scan and not self.snapshots else None

    def load_json(self, path, fallback):
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return fallback

    def load_activity(self):
        data = self.load_json(STATE/"activity.json", [])
        return data[-100:] if isinstance(data, list) else []

    def persist_activity(self, entry):
        self.activity.append(entry)
        self.activity = self.activity[-100:]
        try:
            STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
            target = STATE/"activity.json"
            tmp = STATE/("activity-"+uuid.uuid4().hex+".tmp")
            tmp.write_text(json.dumps(self.activity, ensure_ascii=False, indent=2))
            tmp.chmod(0o600)
            tmp.replace(target)
        except OSError as e:
            self.status.setText("No se pudo guardar el registro: " + str(e))

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def build_shell(self):
        shell = GlassShell()
        self.setCentralWidget(shell)
        root = vbox(shell, 0, 0)
        self.nav_buttons = {}
        self.toolbar = W.QWidget()
        self.toolbar.setObjectName("topbar")
        self.drag_anchor = None
        self.toolbar.installEventFilter(self)
        top = hbox(self.toolbar, 24, 14)
        top.setContentsMargins(24, 16, 24, 10)
        controls = DragArea(self)
        controls.setFixedWidth(66)
        top.addWidget(controls)
        mark = label()
        mark.setPixmap(G.QPixmap(str(ASSETS/"orbita-128.png")).scaled(34,34,C.Qt.KeepAspectRatio,C.Qt.SmoothTransformation))
        top.addWidget(mark)
        brand = vbox(None,0,2)
        name = label("Orbit")
        name.setStyleSheet("font-family:'SF Pro Display';font-size:21px;font-weight:600;letter-spacing:-0.3px;")
        brand.addWidget(name)
        sub=label("ALMACENAMIENTO LOCAL","eyebrow")
        sub.setStyleSheet("font-size:8px;letter-spacing:1.4px;color:#aaaaaa;")
        brand.addWidget(sub)
        top.addLayout(brand)
        top.addStretch()
        self.last_scan=label("Listo para explorar","muted")
        if self.snapshots:
            latest=max(self.snapshots.values(),key=lambda d:str(d.get("scanned_at","")))
            self.last_scan.setText("Análisis · "+stamp(latest.get("scanned_at")))
        self.last_scan.setStyleSheet("font-size:11px;")
        top.addWidget(self.last_scan)
        top.removeWidget(self.last_scan)
        self.last_scan.hide()
        self.language_button=W.QToolButton()
        self.language_button.setText(get_language().upper())
        self.language_button.setToolTip(tr("Idioma"))
        self.language_button.setAccessibleName(tr("Idioma"))
        self.language_button.setPopupMode(W.QToolButton.InstantPopup)
        self.language_button.setMenu(self.language_menu())
        top.addWidget(self.language_button)
        info=W.QToolButton()
        info.setIcon(icon("info",18));info.setToolTip(tr("Acerca de Orbit  ↗"));info.setAccessibleName(tr("Acerca de Orbit  ↗"))
        info.clicked.connect(self.about);top.addWidget(info)
        self.scan_button=button("Analizar equipo",self.analyze)
        self.scan_button.setIcon(icon("refresh",16))
        top.addWidget(self.scan_button)
        root.addWidget(self.toolbar)

        island=frame("navIsland")
        nav=hbox(island,5,4)
        self.nav_titles={}
        for key,title,symbol in [("overview","Resumen","grid"),("system","Sistema","drive"),("home","Personal","home"),("files","Archivos","files"),("activity","Actividad","history")]:
            b=button(title,lambda _,k=key:self.navigate(k))
            b.setObjectName("nav");b.setCheckable(True);b.setIcon(icon(symbol,17));b.setIconSize(C.QSize(17,17))
            b.setAccessibleName(tr(title));b.setToolTip(tr(title));nav.addWidget(b);self.nav_buttons[key]=b
            self.nav_titles[key]=title
        top.insertWidget(4,island)
        top.insertStretch(5,1)
        self.breadcrumb=label("TU EQUIPO  /  RESUMEN","eyebrow")
        self.breadcrumb.hide()
        self.scroll=W.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        root.addWidget(self.scroll,1)

        self.busy_bar=W.QProgressBar()
        self.busy_bar.setRange(0,0);self.busy_bar.setFixedHeight(3);self.busy_bar.hide()
        root.addWidget(self.busy_bar)
        dock_row=hbox(None,0,0)
        dock_row.setContentsMargins(28,8,28,22)
        foot=frame("footer")
        foot_l=hbox(foot,16,16)
        foot_l.setContentsMargins(20,14,16,14)
        texts=vbox(None,0,5)
        self.selection_label=label("Elige qué quieres limpiar","sectionTitle")
        self.status=label("El análisis no modifica tus archivos.","muted")
        self.status.setStyleSheet("font-size:11px;")
        self.status.setMaximumWidth(830)
        texts.addWidget(self.selection_label);texts.addWidget(self.status)
        foot_l.addLayout(texts,1)
        self.clean_button=button("Limpiar selección",self.clean_selected,True)
        self.clean_button.setIcon(icon("spark",17,"#363636"));self.clean_button.setEnabled(False)
        self.clean_button.setFixedWidth(220)
        foot_l.addWidget(self.clean_button)
        grip=W.QSizeGrip(foot);grip.setFixedSize(12,12);foot_l.addWidget(grip,0,C.Qt.AlignBottom)
        dock_row.addWidget(foot)
        root.addLayout(dock_row)

    def language_menu(self):
        menu=W.QMenu(self)
        choices=[("auto","Automático · idioma del sistema"),("en","English"),("es","Español")]
        current=getattr(self,"language_preference","auto")
        group=W.QActionGroup(menu);group.setExclusive(True)
        for code,title in choices:
            action=menu.addAction(tr(title));action.setCheckable(True);action.setChecked(current==code)
            group.addAction(action)
            action.triggered.connect(lambda _,c=code:self.change_language(c))
        menu.addSeparator()
        reduce=menu.addAction(tr("Reducir transparencia"));reduce.setCheckable(True)
        reduce.setChecked(getattr(self,"reduce_transparency",False))
        reduce.triggered.connect(self.toggle_transparency)
        return menu

    def toggle_transparency(self, enabled):
        self.reduce_transparency=bool(enabled)
        self.save_settings()
        self.reload_interface()

    def save_settings(self):
        try:
            STATE.mkdir(parents=True,exist_ok=True,mode=0o700)
            p=STATE/"settings.json";tmp=STATE/".settings.tmp"
            tmp.write_text(json.dumps({"language":self.language_preference,"reduce_transparency":self.reduce_transparency}))
            tmp.chmod(0o600);tmp.replace(p)
        except OSError as e:
            self.status.setText("No se pudo guardar el registro: "+str(e))

    def change_language(self,code):
        self.language_preference=code
        set_language(code)
        install_qt_language(W.QApplication.instance())
        self.save_settings()
        self.reload_interface()

    def reload_interface(self):
        old=self.takeCentralWidget()
        self.build_shell()
        if getattr(self,"reduce_transparency",False):
            self.centralWidget().setProperty("reduceTransparency",True)
            self.centralWidget().update()
        self.render_page()
        self.setWindowTitle(tr("Orbit · Espacio en tu equipo"))
        if self.scan_worker and self.scan_worker.isRunning():
            self.scan_button.setText("Detener análisis");self.busy_bar.show()
        if self.clean_worker and self.clean_worker.isRunning():
            self.scan_button.setEnabled(False);self.clean_button.setEnabled(False);self.busy_bar.show()
        if old:old.deleteLater()


    def eventFilter(self,obj,event):
        if obj is getattr(self,"toolbar",None):
            if event.type()==C.QEvent.MouseButtonDblClick and event.button()==C.Qt.LeftButton:
                self.toggle_max();return True
            if event.type()==C.QEvent.MouseButtonPress and event.button()==C.Qt.LeftButton:
                self.drag_anchor=event.globalPos()-self.frameGeometry().topLeft();return True
            if event.type()==C.QEvent.MouseMove and self.drag_anchor is not None and event.buttons() & C.Qt.LeftButton and not self.isMaximized():
                self.move(event.globalPos()-self.drag_anchor);return True
            if event.type()==C.QEvent.MouseButtonRelease:
                self.drag_anchor=None
        return super().eventFilter(obj,event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        compact=self.width()<1160
        for key,b in getattr(self,"nav_buttons",{}).items():
            b.setText("" if compact else self.nav_titles[key])

    def clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self.clear_layout(item.layout())

    def update_sidebar(self):
        pass  # Usage is refreshed by the volume cards on each result.

    def navigate(self, page):
        self.page=page
        self.render_page()

    def suggestions(self, scope=None):
        items=[]
        for s, result in self.snapshots.items():
            if scope and s != scope:
                continue
            for raw in result.get("suggestions", []):
                item = localize_data(raw)
                item["scope"] = s
                item["key"] = s+":"+item.get("action", item.get("id", ""))
                items.append(item)
        return sorted(items, key=lambda x:x.get("bytes") or 0, reverse=True)

    def render_page(self):
        for key, b in self.nav_buttons.items():
            b.setChecked(key == self.page)
        titles={"overview":"RESUMEN","system":"SISTEMA /","home":"CARPETA PERSONAL","files":"ARCHIVOS GRANDES","activity":"ACTIVIDAD"}
        self.breadcrumb.setText("TU EQUIPO  /  " + titles[self.page])
        body=W.QWidget()
        l=vbox(body, 32, 23)
        l.setContentsMargins(38,10,38,24)
        if self.page == "overview":
            self.render_overview(l)
        elif self.page in ("system","home"):
            self.render_volume(l, self.page)
        elif self.page == "files":
            self.render_files(l)
        else:
            self.render_activity(l)
        l.addStretch(1)
        old=self.scroll.takeWidget()
        if old:
            old.deleteLater()
        self.scroll.setWidget(body)
        self.update_selection()

    def heading(self, layout, title, subtitle):
        row=hbox(None,0,18)
        group=vbox(None,0,8)
        group.addWidget(label(title,"title"))
        group.addWidget(label(subtitle,"muted",True))
        row.addLayout(group,1)
        meta=label(self.last_scan.text(),"muted");meta.setStyleSheet("font-size:11px;")
        row.addWidget(meta,0,C.Qt.AlignTop)
        layout.addLayout(row)

    def volume_card(self, scope):
        path="/" if scope=="system" else str(HOME)
        data=usage(path)
        panel=frame("card")
        panel.setProperty("volume",scope)
        panel.setMinimumHeight(192)
        l=vbox(panel,22,11)
        top=hbox(None,0,9)
        im=label();im.setPixmap(icon("drive" if scope=="system" else "home",21,"#d0d0d0").pixmap(21,21))
        top.addWidget(im)
        top.addWidget(label("Sistema /" if scope=="system" else "Carpeta personal","sectionTitle"))
        top.addStretch()
        state="Espacio crítico" if data["free"]<1024**3 or data["percent"]>=98 else "Poco espacio" if data["percent"]>=90 else "Disponible"
        top.addWidget(label(state,"criticalBadge" if data["free"]<1024**3 else "badge"))
        l.addLayout(top)
        main=hbox(None,0,12)
        main.addWidget(label(human(data["free"]),"metric"),0,C.Qt.AlignBottom)
        available=label("disponibles","muted");available.setStyleSheet("font-size:12px;padding-bottom:7px;")
        main.addWidget(available,0,C.Qt.AlignBottom)
        main.addStretch()
        percent=label(f"{data['percent']:.1f}% "+tr("ocupado"),"sectionTitle");percent.setStyleSheet("font-size:14px;color:#bcbcbc;")
        main.addWidget(percent,0,C.Qt.AlignBottom)
        l.addLayout(main)
        l.addWidget(StorageMeter(data["percent"],scope))
        bottom=hbox(None,0,8)
        bottom.addWidget(label(human(data["total"])+" · "+("/" if scope=="system" else "~/"),"muted"))
        bottom.addStretch()
        b=button("Revisar volumen  →",lambda _,s=scope:self.navigate(s));b.setObjectName("quiet");bottom.addWidget(b)
        l.addLayout(bottom)
        return panel


    def render_overview(self, l):
        self.heading(l,"Tu espacio, en claro.","Comprende qué ocupa tu equipo. Recupera espacio con cada decisión.")
        cards=hbox(None,0,18)
        cards.addWidget(self.volume_card("system"),1)
        cards.addWidget(self.volume_card("home"),1)
        l.addLayout(cards)
        two=hbox(None,0,18)
        left=frame(); a=vbox(left,21,16)
        row=hbox(None,0,8)
        row.addWidget(label("Oportunidades de limpieza","sectionTitle"))
        row.addStretch()
        items=self.suggestions()
        if items:
            row.addWidget(label(str(len(items))+" detectadas","badge"))
        a.addLayout(row)
        a.addWidget(label("Selecciona un elemento para preparar su limpieza.","muted",True))
        if not items:
            a.addWidget(self.empty("El análisis encontrará las cachés y versiones antiguas que puedes revisar.","Analizar equipo",self.analyze))
        else:
            for item in items[:3]:
                a.addWidget(self.suggestion_row(item))
            if len(items)>3:
                b=button("Ver todas en Sistema y Carpeta personal  →",lambda:self.navigate("system"));b.setObjectName("quiet");a.addWidget(b)
        a.addStretch()
        two.addWidget(left,3)
        right=frame(); b=vbox(right,21,16)
        b.addWidget(label("Por qué vuelve a llenarse","sectionTitle"))
        self.cause(b,"01","Las actualizaciones dejan restos","APT conserva instaladores y Snap guarda revisiones anteriores. Puedes revisar ambos en Sistema /.")
        self.cause(b,"02","Tus aplicaciones tienen peso",self.profile.get("home_apps_reason","Los entornos científicos y las aplicaciones de escritorio ocupan varios gigabytes. Revisa sus carpetas antes de decidir."))
        self.cause(b,"03","Las cachés crecen con el uso",self.profile.get("cache_reason","Navegadores, música y herramientas de desarrollo vuelven a generar datos temporales."))
        b.addStretch()
        separate=os.stat("/").st_dev != os.stat(HOME).st_dev
        volume_note="/ y /home están en particiones distintas. Cada limpieza recupera espacio solo en su volumen." if separate else "El sistema y la carpeta personal comparten un volumen; sus cifras de espacio libre se refieren al mismo disco."
        note=label(volume_note,"muted",True)
        note.setStyleSheet("font-size:11px;color:#b0b0b0;padding-top:8px;")
        b.addWidget(note)
        two.addWidget(right,2)
        l.addLayout(two)
        if self.snapshots:
            incomplete=[]
            for s,data in self.snapshots.items():
                if data.get("warnings"):
                    incomplete.append("Sistema" if s=="system" else "Personal")
            if incomplete:
                l.addWidget(label("Algunas rutas no se pudieron medir por permisos o tiempo. Consulta los detalles del volumen: "+", ".join(incomplete)+".","muted",True))

    def cause(self, layout, number, title, text):
        row=hbox(None,0,12)
        num=label(number,"eyebrow");num.setFixedWidth(23);row.addWidget(num,0,C.Qt.AlignTop)
        col=vbox(None,0,6)
        t=label(title);t.setStyleSheet("font-size:12px;font-weight:600;");t.setWordWrap(True)
        col.addWidget(t)
        desc=label(text,"muted",True);desc.setStyleSheet("font-size:11px;line-height:1.4;");col.addWidget(desc)
        row.addLayout(col,1);layout.addLayout(row)

    def suggestion_row(self,item):
        box=frame("suggestion")
        row=hbox(box,13,10)
        chk=W.QCheckBox();chk.setChecked(item["key"] in self.selected)
        chk.setAccessibleName(tr("Seleccionar ")+item["title"])
        chk.toggled.connect(lambda checked,k=item["key"]:self.toggle_selection(k,checked))
        row.addWidget(chk,0,C.Qt.AlignVCenter)
        col=vbox(None,0,4)
        title=label(item["title"]);title.setStyleSheet("font-size:12px;font-weight:600;");title.setWordWrap(True)
        col.addWidget(title)
        scope="Sistema /" if item["scope"]=="system" else "Carpeta personal"
        desc=label(scope+" · "+("Revisión recomendada" if item.get("risk")=="moderate" else "Caché o versión anterior"),"muted")
        desc.setStyleSheet("font-size:10px");col.addWidget(desc)
        row.addLayout(col,1)
        size=label(human(item.get("bytes")));size.setStyleSheet("font-size:13px;font-weight:600;")
        row.addWidget(size)
        info=W.QToolButton();info.setIcon(icon("info",17));info.setToolTip(tr("Ver alcance y comandos"));info.setAccessibleName(tr("Ver detalles de ")+item["title"])
        info.clicked.connect(lambda _,i=item:self.suggestion_detail(i))
        row.addWidget(info)
        return box

    def suggestion_detail(self,item):
        DetailDialog(item["title"],item.get("description", ""),[item.get("command", "")],self).exec_()

    def toggle_selection(self,key,selected):
        self.selected.add(key) if selected else self.selected.discard(key)
        self.update_selection()

    def update_selection(self):
        items=[s for s in self.suggestions() if s["key"] in self.selected]
        busy=self.clean_worker is not None and self.clean_worker.isRunning()
        self.clean_button.setEnabled(bool(items) and not busy)
        if items:
            total=sum(s.get("bytes") or 0 for s in items)
            self.selection_label.setText(str(len(items))+" seleccionados · hasta "+human(total))
        else:
            self.selection_label.setText("Elige qué quieres limpiar")

    def empty(self,text,action=None,callback=None):
        box=W.QWidget();l=vbox(box,14,12)
        t=label(text,"muted",True);t.setAlignment(C.Qt.AlignCenter);l.addWidget(t)
        if action:
            l.addWidget(button(action,callback),0,C.Qt.AlignCenter)
        return box

    def render_volume(self,l,scope):
        is_sys=scope=="system";path="/" if is_sys else str(HOME)
        self.heading(l,"Sistema /" if is_sys else "Tu carpeta personal.","Aplicaciones del sistema, versiones anteriores y cachés de actualización." if is_sys else str(HOME)+" · Descargas, aplicaciones, entornos y cachés personales.")
        row=hbox(None,0,18)
        row.addWidget(self.volume_card(scope),1)
        other=frame();q=vbox(other,22,10)
        q.addWidget(label("UNA MEDICIÓN, CADA VEZ MÁS ÚTIL","eyebrow"))
        data=localize_data(self.snapshots.get(scope,{}))
        growth=data.get("growth_bytes")
        if growth is None:
            q.addWidget(label("El crecimiento empieza aquí.","sectionTitle"))
            q.addWidget(label("Orbit comparará los próximos análisis para mostrar qué categorías están creciendo.","muted",True))
        else:
            q.addWidget(label(("+" if growth>0 else "−")+human(abs(growth)),"metric"))
            q.addWidget(label("de cambio frente al análisis anterior del volumen.","muted",True))
        if data.get("scanned_at"):
            q.addWidget(label("Último análisis: "+stamp(data["scanned_at"]),"muted"))
        row.addWidget(other,1);l.addLayout(row)
        all_categories=data.get("categories",[])
        top_categories=sorted([c for c in all_categories if not c.get("nested")],key=lambda c:c.get("bytes") or 0,reverse=True)
        cats=[]
        for parent in top_categories:
            cats.append(parent)
            cats.extend(sorted([c for c in all_categories if c.get("nested") and c.get("parent_id")==parent.get("id")],key=lambda c:c.get("bytes") or 0,reverse=True))
        known_ids={c.get("id") for c in cats}
        cats.extend(c for c in all_categories if c.get("id") not in known_ids)
        panel=frame();p=vbox(panel,21,16)
        p.addWidget(label("Dónde está el espacio","sectionTitle"))
        if cats:
            p.addWidget(CategoryBar(top_categories,usage(path)["total"]))
            table=W.QTableWidget(0,5)
            table.setHorizontalHeaderLabels([tr(x) for x in ["CATEGORÍA","UBICACIÓN","TAMAÑO","CAMBIO","REVISAR"]])
            table.verticalHeader().hide();table.setShowGrid(False)
            table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
            table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
            table.horizontalHeader().setSectionResizeMode(0,W.QHeaderView.ResizeToContents)
            table.horizontalHeader().setSectionResizeMode(1,W.QHeaderView.Stretch)
            table.horizontalHeader().setSectionResizeMode(2,W.QHeaderView.ResizeToContents)
            table.horizontalHeader().setSectionResizeMode(3,W.QHeaderView.ResizeToContents)
            table.horizontalHeader().setSectionResizeMode(4,W.QHeaderView.ResizeToContents)
            for cat in cats:
                n=table.rowCount();table.insertRow(n);table.setRowHeight(n,47)
                size=human(cat.get("bytes"))
                if cat.get("partial") and cat.get("bytes") is not None:size="≥ "+size
                growth=cat.get("growth_bytes")
                delta="—" if growth is None else (("+" if growth>0 else "−" if growth<0 else "")+human(abs(growth)))
                title=("↳  " if cat.get("nested") else "")+cat.get("title", "Carpeta")
                display_path=str(cat.get("path", "")).replace(str(HOME),"~",1)
                for c,text in enumerate([title,display_path,size,delta]):
                    it=W.QTableWidgetItem(str(text));it.setToolTip(cat.get("description",str(text)));table.setItem(n,c,it)
                    if cat.get("nested"):it.setForeground(G.QColor("#aaaaaa"))
                b=button("Abrir  ↗",lambda _,c=cat:self.open_path(c.get("path","/")));b.setObjectName("quiet");table.setCellWidget(n,4,b)
            table.setMinimumHeight(200);table.setMaximumHeight(min(430,table.rowCount()*47+46))
            p.addWidget(table)
            p.addWidget(label("Las filas con ↳ desglosan su carpeta superior. ≥ indica una medida parcial; los tamaños desconocidos aparecen como sin medir.","muted",True))
        else:
            p.addWidget(self.empty("Analiza este volumen para ver sus carpetas y tamaños.","Analizar volumen",lambda:self.analyze([scope])))
        l.addWidget(panel)
        items=self.suggestions(scope)
        if items:
            l.addWidget(label("Puedes recuperar espacio aquí","sectionTitle"))
            for item in items:l.addWidget(self.suggestion_row(item))
        if not is_sys:
            self.manual_review(l,data)
        warnings=data.get("warnings",[])
        if warnings:
            b=button("Ver rutas no medidas y detalles del análisis  →",lambda:DetailDialog("Detalles del análisis","Un tamaño desconocido no equivale a cero.",[str(x) for x in warnings],self).exec_());b.setObjectName("quiet");l.addWidget(b)

    def manual_review(self,l,data):
        panel=frame();p=vbox(panel,21,15)
        p.addWidget(label("Revisión personal","sectionTitle"))
        p.addWidget(label("Estas ubicaciones contienen datos que conviene gestionar desde su aplicación.","muted",True))
        categories=data.get("categories",[])
        def measured(path):
            for cat in categories:
                if cat.get("path")==str(path):return cat.get("bytes")
            for item in self.profile.get("review_locations",[]):
                if item.get("path")==str(path):return item.get("bytes")
            return None
        entries=[("Papelera",measured(HOME/".local/share/Trash"),"Revisa el contenido antes de vaciarla. El espacio se recupera al vaciar la papelera.","Revisar papelera",lambda:G.QDesktopServices.openUrl(C.QUrl("trash:///"))),
                 ("Spotify",measured(HOME/".cache/spotify"),"Esta carpeta mezcla caché y perfiles. Usa Configuración → Almacenamiento → Borrar caché en Spotify.","Ver cómo gestionar",self.manage_spotify)]
        for title,size,desc,action,callback in entries:
            row=hbox(None,0,12);text=vbox(None,0,5)
            text.addWidget(label(title+(" · "+human(size) if size is not None else ""),"sectionTitle"))
            d=label(desc,"muted",True);d.setStyleSheet("font-size:11px");text.addWidget(d)
            row.addLayout(text,1);row.addWidget(button(action,callback));p.addLayout(row)
        l.addWidget(panel)

    def manage_spotify(self):
        dialog=W.QDialog(self);dialog.setWindowTitle(tr("Gestionar almacenamiento de Spotify"));dialog.resize(580,320)
        l=vbox(dialog,25,18)
        l.addWidget(label("Limpia desde Spotify.","title"))
        l.addWidget(label("En Spotify, abre Configuración → Almacenamiento → Borrar caché. Spotify distingue esa caché de las descargas. La carpeta local también contiene datos de perfil y de sesión.","muted",True))
        l.addWidget(label("El tamaño mostrado corresponde a la carpeta completa; la aplicación decide cuánto puede recuperar.","muted",True))
        row=hbox(None,0,10)
        row.addWidget(button("Ver ayuda oficial",lambda:G.QDesktopServices.openUrl(C.QUrl("https://support.spotify.com/us/article/storage-information/"))))
        row.addStretch();row.addWidget(button("Abrir Spotify",lambda:G.QDesktopServices.openUrl(C.QUrl("spotify:")),True))
        l.addLayout(row);l.addWidget(button("Cerrar",dialog.accept),0,C.Qt.AlignRight);dialog.exec_()

    def open_path(self,path):
        p=Path(path).expanduser()
        target=p if p.is_dir() else p.parent
        G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(target)))

    def render_files(self,l):
        self.heading(l,"Lo grande, a la vista.","Explora archivos de tus análisis y ábrelos en su carpeta para decidir qué conservar.")
        filters=hbox(None,0,12)
        self.file_search=W.QLineEdit();self.file_search.setPlaceholderText(tr("Buscar por nombre o ubicación…"))
        self.file_filter=W.QComboBox();self.file_filter.addItems([tr(x) for x in ["Desde 200 MB","Desde 500 MB","Desde 1 GB"]])
        filters.addWidget(self.file_search,1);filters.addWidget(self.file_filter)
        l.addLayout(filters)
        self.files_table=W.QTableWidget(0,3)
        self.files_table.setHorizontalHeaderLabels([tr(x) for x in ["ARCHIVO Y UBICACIÓN","TAMAÑO","MODIFICADO"]])
        self.files_table.verticalHeader().hide();self.files_table.setShowGrid(False)
        self.files_table.horizontalHeader().setSectionResizeMode(0,W.QHeaderView.Stretch)
        self.files_table.horizontalHeader().setSectionResizeMode(1,W.QHeaderView.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(2,W.QHeaderView.ResizeToContents)
        self.files_table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.files_table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.files_table.setSelectionMode(W.QAbstractItemView.SingleSelection)
        self.files_table.setMinimumHeight(350)
        self.files_table.itemDoubleClicked.connect(lambda _:self.open_selected_file())
        l.addWidget(self.files_table)
        row=hbox(None,0,10)
        row.addWidget(button("Mostrar en carpeta  ↗",self.open_selected_file))
        row.addStretch()
        row.addWidget(label("Los archivos personales se revisan individualmente.","muted"))
        l.addLayout(row)
        self.file_search.textChanged.connect(self.fill_files)
        self.file_filter.currentIndexChanged.connect(self.fill_files)
        self.fill_files()

    def fill_files(self):
        limit=[200*1024**2,500*1024**2,1024**3][self.file_filter.currentIndex()]
        query=self.file_search.text().casefold()
        seen={}
        for data in self.snapshots.values():
            for f in data.get("large_files",[]):
                seen[f["path"]]=f
        self.files_table.setRowCount(0)
        for f in sorted(seen.values(),key=lambda x:x.get("bytes",0),reverse=True):
            if f.get("bytes",0)<limit or query not in f["path"].casefold():continue
            n=self.files_table.rowCount();self.files_table.insertRow(n);self.files_table.setRowHeight(n,58)
            p=Path(f["path"])
            it=W.QTableWidgetItem(p.name+"\n"+str(p.parent));it.setData(C.Qt.UserRole,f["path"]);it.setToolTip(f["path"])
            self.files_table.setItem(n,0,it)
            self.files_table.setItem(n,1,W.QTableWidgetItem(human(f.get("bytes"))))
            self.files_table.setItem(n,2,W.QTableWidgetItem(stamp(f.get("mtime"))))
        if not self.files_table.rowCount():
            self.files_table.setRowCount(1)
            self.files_table.setItem(0,0,W.QTableWidgetItem(tr("Todavía no hay archivos medidos con este filtro.")))

    def open_selected_file(self):
        row=self.files_table.currentRow()
        item=self.files_table.item(row,0) if row>=0 else None
        if item and item.data(C.Qt.UserRole):self.open_path(item.data(C.Qt.UserRole))

    def render_activity(self,l):
        self.heading(l,"Cada decisión cuenta.","Un registro local de tus limpiezas, los comandos y el espacio recuperado.")
        l.addWidget(label("Tu historial se guarda únicamente en este equipo.","muted"))
        if not self.activity:
            l.addWidget(self.empty("Aún no has realizado una limpieza con Orbit. Al hacerlo verás aquí el resultado y sus comandos."))
        for entry in reversed(self.activity[-25:]):
            box=frame();r=hbox(box,19,18)
            txt=vbox(None,0,6)
            recovered=sum(entry.get("recovered",{}).values())
            txt.addWidget(label(("Limpieza completada" if not entry.get("errors") else "Limpieza con detalles por revisar"),"sectionTitle"))
            txt.addWidget(label(stamp(entry.get("at"))+" · "+human(recovered)+" recuperados","muted"))
            r.addLayout(txt,1)
            r.addWidget(button("Ver registro",lambda _,e=entry:self.show_log(e)))
            l.addWidget(box)
        b=button("Abrir carpeta del historial  ↗",lambda:self.open_path(STATE));b.setObjectName("quiet");l.addWidget(b)

    def show_log(self,entry):
        desc="El espacio recuperado se mide por volumen. La actividad de otras aplicaciones puede influir en el resultado."
        if entry.get("errors"):desc+="\n\n"+"\n".join(entry["errors"])
        DetailDialog("Registro de limpieza",desc,entry.get("transcript",[]),self).exec_()

    def analyze(self,scopes=None):
        if isinstance(scopes,bool):scopes=None
        if self.clean_worker and self.clean_worker.isRunning():return
        if self.scan_worker and self.scan_worker.isRunning():
            self.scan_worker.cancel_event.set();self.status.setText("Deteniendo el análisis…");return
        scopes=scopes or ["system","home"]
        self.scan_button.setText("Detener análisis")
        self.busy_bar.show()
        self.last_scan.setText("Analizando…")
        self.status.setText("Midiendo carpetas sin modificar archivos…")
        self.scan_worker=ScanWorker(scopes)
        self.scan_worker.message.connect(lambda m:self.status.setText(m[:160]))
        self.scan_worker.result.connect(self.scan_result)
        self.scan_worker.failed.connect(self.scan_failed)
        self.scan_worker.finished.connect(self.scan_finished)
        self.scan_worker.start()

    def scan_result(self,scope,data):
        self.snapshots[scope]=data
        self.update_sidebar()
        self.render_page()

    def scan_failed(self,message):
        self.status.setText("Análisis parcial: "+message[:160])

    def scan_finished(self):
        self.scan_button.setText("Analizar equipo")
        self.busy_bar.hide()
        self.last_scan.setText("Actualizado · "+time.strftime("%H:%M"))
        if self.scan_worker.cancel_event.is_set():self.status.setText("Análisis detenido. Los resultados parciales siguen disponibles.")
        else:self.status.setText("Análisis finalizado. Revisa el alcance antes de limpiar.")
        if self.pending_close:self.close()

    def clean_selected(self):
        if self.scan_worker and self.scan_worker.isRunning():
            information(self,"Análisis en curso","Espera a que termine el análisis o detenlo antes de limpiar.")
            return
        items=[s for s in self.suggestions() if s["key"] in self.selected]
        if not items or ConfirmDialog(items,self).exec_()!=W.QDialog.Accepted:return
        self.clean_worker=CleanWorker(items)
        self.clean_worker.message.connect(lambda m:self.status.setText(m[:160]))
        self.clean_worker.completed.connect(self.clean_complete)
        self.clean_worker.finished.connect(self.cleanup_worker_finished)
        self.busy_bar.show();self.scan_button.setEnabled(False);self.clean_button.setEnabled(False)
        self.clean_worker.start()

    def clean_complete(self,result):
        self.persist_activity(result)
        self.selected.clear()
        self.update_sidebar()
        self.render_page()
        total=sum(result.get("recovered",{}).values())
        self.status.setText("Limpieza terminada · "+human(total)+" recuperados")
        if result.get("errors"):
            self.show_log(result)
        else:
            information(self,"Espacio recuperado",human(total)+" recuperados.\n\nPuedes consultar los comandos y los resultados en Actividad.")

    def cleanup_worker_finished(self):
        self.busy_bar.hide();self.scan_button.setEnabled(True);self.update_selection()
        self.analyze()

    def about(self):
        DetailDialog("Orbit "+__version__,"Tu espacio, en claro.\n\nAplicación nativa instalada en tu carpeta personal. El análisis no elimina datos. Cada limpieza requiere selección y revisión; las acciones del sistema piden autenticación.\n\nLos tamaños se muestran en unidades de 1024 bytes. Las cachés volverán a crecer con el uso y las actualizaciones.",None,self).exec_()

    def closeEvent(self,event):
        if self.clean_worker and self.clean_worker.isRunning():
            information(self,"Limpieza en curso","Espera a que termine la limpieza para cerrar Orbit.")
            event.ignore();return
        if self.scan_worker and self.scan_worker.isRunning():
            self.scan_worker.cancel_event.set()
            self.pending_close=True
            self.status.setText("Finalizando el análisis para cerrar…")
            event.ignore();return
        event.accept()


def main():
    parser=argparse.ArgumentParser(description=tr("Orbit · Analiza / y tu carpeta personal"))
    parser.add_argument("--language",choices=["auto","en","es"],default=None,help=tr("Idioma")+": auto, English, Español")
    parser.add_argument("--no-scan",action="store_true",help=tr("Abrir sin iniciar un análisis"))
    parser.add_argument("--screenshot",type=Path,help=tr("Guardar una captura de la ventana de la aplicación"))
    parser.add_argument("--page",choices=["overview","system","home","files","activity"],default="overview")
    args=parser.parse_args()
    try:
        saved_settings=json.loads((STATE/"settings.json").read_text())
    except (OSError,ValueError):
        saved_settings={}
    preference=args.language or saved_settings.get("language","auto")
    set_language(preference)
    app=W.QApplication(["orbit"])
    app.language_preference=preference
    install_qt_language(app)
    app.setApplicationName("orbit")
    app.setApplicationDisplayName("Orbit")
    app.setDesktopFileName("local.orbit.Storage")
    app.setOrganizationName("Orbit")
    app.setStyle("Fusion")
    palette=G.QPalette()
    palette.setColor(G.QPalette.Window,G.QColor("#171717"))
    palette.setColor(G.QPalette.WindowText,G.QColor(INK))
    palette.setColor(G.QPalette.Base,G.QColor("#222222"))
    palette.setColor(G.QPalette.Text,G.QColor(INK))
    palette.setColor(G.QPalette.Button,G.QColor("#393939"))
    palette.setColor(G.QPalette.ButtonText,G.QColor(INK))
    palette.setColor(G.QPalette.Highlight,G.QColor("#707070"))
    app.setPalette(palette)
    app.setFont(G.QFont("Inter",10))
    app.setStyleSheet(STYLE)
    server=None
    if not args.screenshot:
        name="orbit-storage-"+str(os.getuid())
        socket=N.QLocalSocket()
        socket.connectToServer(name)
        if socket.waitForConnected(200):
            socket.write(args.page.encode("ascii"));socket.flush();socket.waitForBytesWritten(200)
            socket.disconnectFromServer()
            return 0
        N.QLocalServer.removeServer(name)
        server=N.QLocalServer()
        if not server.listen(name):
            server=None
    window=Window(auto_scan=not args.no_scan and not args.screenshot)
    if args.screenshot:
        window.resize(1320,870)
    window.navigate(args.page)
    window.show()
    if server:
        def activate():
            connection=server.nextPendingConnection()
            if not connection:return
            def receive():
                page=bytes(connection.readAll()).decode("ascii",errors="ignore")
                if page in ("overview","system","home","files","activity"):window.navigate(page)
                window.showNormal() if window.isMinimized() else window.show()
                window.raise_();window.activateWindow();connection.deleteLater()
            C.QTimer.singleShot(60,receive)
        server.newConnection.connect(activate)
    if args.screenshot:
        def capture():
            args.screenshot.parent.mkdir(parents=True,exist_ok=True)
            window.grab().save(str(args.screenshot))
            app.quit()
        C.QTimer.singleShot(700,capture)
    return app.exec_()


if __name__=="__main__":
    raise SystemExit(main())
