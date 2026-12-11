"""Orbit's native, lightweight glass appearance.

The window backdrop is painted into a pixmap only when its size changes.  No
blur pass, animation loop, network asset, or GPU shader is involved.  The rest
of the interface uses Qt's native style engine and static translucent fills.
"""
from __future__ import annotations

from PyQt5 import QtCore as C, QtGui as G, QtWidgets as W


PALETTE = {
    "background": "#121212",
    "surface": "#262626",
    "surface_high": "#363636",
    "text": "#f4f4f4",
    "muted": "#a6a6a6",
    "subtle": "#888888",
    "silver": "#e0e0e0",
    "petrol": "#7a7a7a",
    "lavender": "#8a8a8a",
}


STYLE = r"""
QWidget {
    color: #f4f4f4;
    font-family: 'Inter';
    font-size: 13px;
}
QMainWindow { background: transparent; }
QDialog { background: #1d1d1d; }
QFrame#shell { background: transparent; border: none; }
QWidget#topbar, QFrame#topbar { background: transparent; border: none; }

/* A single shallow island replaces a permanent sidebar. */
QFrame#navIsland, QFrame#navContainer, QWidget#navIsland {
    background: rgba(12, 12, 12, 148);
    border: 1px solid rgba(220, 220, 220, 26);
    border-radius: 20px;
}
QPushButton#nav {
    color: #acacac;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 15px;
    padding: 8px 15px;
    min-height: 17px;
    font-size: 12px;
    font-weight: 500;
}
QPushButton#nav:hover {
    color: #f3f3f3;
    background: rgba(231, 231, 231, 12);
    border-color: rgba(234, 234, 234, 13);
}
QPushButton#nav:checked {
    color: #fbfbfb;
    background: qlineargradient(x1:0, y1:0, x2:0.3, y2:1,
        stop:0 rgba(125, 125, 125, 98), stop:0.55 rgba(90, 90, 90, 88),
        stop:1 rgba(73, 73, 73, 108));
    border: 1px solid rgba(223, 223, 223, 53);
}
QPushButton#nav:focus { border-color: rgba(233, 233, 233, 133); }

QFrame#card, QFrame#volumeCard, QFrame#cardSystem, QFrame#cardHome {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(90, 90, 90, 210), stop:0.42 rgba(57, 57, 57, 222),
        stop:1 rgba(38, 38, 38, 235));
    border: 1px solid rgba(223, 223, 223, 42);
    border-radius: 23px;
}
QFrame#cardHome, QFrame#card[volume="home"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(90, 90, 90, 207), stop:0.45 rgba(55, 55, 55, 223),
        stop:1 rgba(38, 38, 38, 235));
}
QFrame#panel {
    background: qlineargradient(x1:0, y1:0, x2:0.2, y2:1,
        stop:0 rgba(40, 40, 40, 210), stop:1 rgba(18, 18, 18, 224));
    border: 1px solid rgba(215, 215, 215, 29);
    border-radius: 21px;
}
QFrame#suggestion {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(70, 70, 70, 145), stop:1 rgba(35, 35, 35, 190));
    border: 1px solid rgba(223, 223, 223, 28);
    border-radius: 16px;
}
QFrame#suggestion:hover {
    background: rgba(88, 88, 88, 155);
    border-color: rgba(229, 229, 229, 61);
}
QFrame#divider {
    background: rgba(223, 223, 223, 25);
    max-height: 1px;
    border: none;
}
QWidget#footer, QFrame#floatingBar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(68, 68, 68, 235), stop:0.45 rgba(42, 42, 42, 239),
        stop:1 rgba(36, 36, 36, 242));
    border: 1px solid rgba(227, 227, 227, 47);
    border-radius: 20px;
}

QLabel { background: transparent; border: none; }
QLabel#muted { color: #a6a6a6; }
QLabel#eyebrow {
    color: #999999;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.45px;
}
QLabel#title {
    color: #f6f6f6;
    font-family: 'SF Pro Display';
    font-size: 34px;
    font-weight: 600;
    letter-spacing: -0.7px;
}
QLabel#sectionTitle {
    color: #efefef;
    font-size: 15px;
    font-weight: 600;
    letter-spacing: -0.15px;
}
QLabel#metric {
    font-family: 'SF Pro Display';
    font-size: 46px;
    font-weight: 500;
    letter-spacing: -1.1px;
}
QLabel#badge {
    color: #d3d3d3;
    background: rgba(159, 159, 159, 22);
    border: 1px solid rgba(199, 199, 199, 48);
    border-radius: 9px;
    padding: 4px 9px;
    font-size: 10px;
    font-weight: 500;
}
QLabel#criticalBadge {
    color: #e6e6e6;
    background: rgba(155, 155, 155, 20);
    border: 1px solid rgba(183, 183, 183, 53);
    border-radius: 9px;
    padding: 4px 9px;
    font-size: 10px;
    font-weight: 600;
}

QPushButton {
    color: #ededed;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(118, 118, 118, 80), stop:1 rgba(76, 76, 76, 95));
    border: 1px solid rgba(229, 229, 229, 42);
    border-radius: 11px;
    padding: 9px 15px;
    min-height: 18px;
    font-weight: 500;
}
QPushButton:hover {
    background: rgba(131, 131, 131, 89);
    border-color: rgba(229, 229, 229, 88);
}
QPushButton:pressed {
    background: rgba(66, 66, 66, 172);
    border-color: rgba(226, 226, 226, 115);
}
QPushButton:focus { border-color: #c3c3c3; }
QPushButton:disabled {
    color: #7f7f7f;
    background: rgba(71, 71, 71, 55);
    border-color: rgba(171, 171, 171, 25);
}
QPushButton#primary {
    color: #252525;
    background: qlineargradient(x1:0, y1:0, x2:0.35, y2:1,
        stop:0 #f2f2f2, stop:0.45 #e0e0e0, stop:1 #c4c4c4);
    border: 1px solid rgba(251, 251, 251, 224);
    border-radius: 12px;
    font-weight: 600;
    padding: 10px 19px;
}
QPushButton#primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:1 #e7e7e7);
    border-color: #ffffff;
}
QPushButton#primary:pressed { background: #c7c7c7; }
QPushButton#primary:disabled {
    color: #909090;
    background: rgba(121, 121, 121, 60);
    border-color: rgba(202, 202, 202, 38);
}
QPushButton#quiet {
    color: #c3c3c3;
    background: transparent;
    border: 1px solid transparent;
    padding: 5px 2px;
    min-height: 17px;
    text-align: left;
}
QPushButton#quiet:hover {
    color: #f9f9f9;
    background: rgba(202, 202, 202, 10);
}
QPushButton#quiet:focus { border-color: #b6b6b6; }
QToolButton {
    border: 1px solid transparent;
    border-radius: 10px;
    background: transparent;
    padding: 8px;
}
QToolButton:hover { background: rgba(187, 187, 187, 19); border-color: rgba(221, 221, 221, 31); }
QToolButton:focus { border-color: #b6b6b6; }

QCheckBox { spacing: 9px; background: transparent; }
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1px solid #868686;
    border-radius: 6px;
    background: rgba(22, 22, 22, 143);
}
QCheckBox::indicator:hover { border-color: #dedede; background: rgba(116, 116, 116, 71); }
QCheckBox::indicator:checked {
    background: #e3e3e3;
    border: 4px solid #8c8c8c;
}
QCheckBox:focus { color: #ffffff; }

QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 5px 1px; }
QScrollBar::handle:vertical { background: rgba(193, 193, 193, 70); min-height: 34px; border-radius: 3px; }
QScrollBar::handle:vertical:hover { background: rgba(213, 213, 213, 119); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QProgressBar {
    background: rgba(174, 174, 174, 19);
    border: none;
    border-radius: 3px;
    max-height: 5px;
    text-align: center;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #9d9d9d, stop:1 #dedede);
    border-radius: 3px;
}
QLineEdit, QComboBox {
    color: #f1f1f1;
    background: rgba(18, 18, 18, 125);
    border: 1px solid rgba(198, 198, 198, 43);
    border-radius: 11px;
    padding: 10px 13px;
    selection-background-color: #676767;
}
QLineEdit:focus, QComboBox:focus { border-color: #ababab; background: rgba(35, 35, 35, 181); }
QComboBox::drop-down { border: none; width: 23px; }
QComboBox QAbstractItemView {
    color: #f2f2f2;
    background: #2e2e2e;
    selection-background-color: #555555;
    border: 1px solid #656565;
    border-radius: 8px;
    padding: 5px;
}

QTableWidget {
    color: #e9e9e9;
    background: transparent;
    alternate-background-color: rgba(131, 131, 131, 12);
    border: none;
    gridline-color: rgba(194, 194, 194, 24);
    selection-background-color: rgba(147, 147, 147, 72);
    selection-color: #ffffff;
}
QTableWidget::item { padding: 9px; border: none; }
QTableWidget::item:selected { background: rgba(146, 146, 146, 72); }
QHeaderView { background: transparent; }
QHeaderView::section {
    color: #a6a6a6;
    background: rgba(141, 141, 141, 18);
    border: none;
    border-bottom: 1px solid rgba(213, 213, 213, 34);
    padding: 11px 10px;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.6px;
}
QTableCornerButton::section { background: transparent; border: none; }
QPlainTextEdit {
    color: #d5d5d5;
    background: rgba(16, 16, 16, 164);
    border: 1px solid rgba(207, 207, 207, 35);
    border-radius: 12px;
    padding: 13px;
    font-family: 'DejaVu Sans Mono';
    font-size: 11px;
    selection-background-color: #5c5c5c;
}
QToolTip {
    color: #f5f5f5;
    background: #3d3d3d;
    border: 1px solid #7c7c7c;
    border-radius: 7px;
    padding: 8px;
}
QMessageBox { background: #262626; }
QSizeGrip { background: transparent; }
QMenu {
    color: #ececec;
    background: rgba(33, 33, 33, 250);
    border: 1px solid rgba(212, 212, 212, 65);
    border-radius: 11px;
    padding: 5px;
}
QMenu::item { padding: 9px 26px 9px 18px; margin: 2px; border-radius: 6px; }
QMenu::item:selected { background: rgba(146, 146, 146, 75); }
QMenu::separator { height: 1px; background: rgba(212, 212, 212, 30); margin: 5px 9px; }
"""


class GlassShell(W.QFrame):
    """Neutral graphite and silver light, rasterized once per resize."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("shell")
        self.setAutoFillBackground(False)
        self.setAttribute(C.Qt.WA_OpaquePaintEvent, False)
        self._backdrop = None
        self._cache_key = None

    def resizeEvent(self, event):
        self._backdrop = None
        self._cache_key = None
        super().resizeEvent(event)

    def event(self, event):
        if (event.type() == C.QEvent.DynamicPropertyChange
                and bytes(event.propertyName()) == b"reduceTransparency"):
            self._backdrop = None
            self._cache_key = None
            self.update()
        return super().event(event)

    def _make_backdrop(self):
        width, height = max(1, self.width()), max(1, self.height())
        dpr = self.devicePixelRatioF()
        reduce_transparency = bool(self.property("reduceTransparency"))
        pixmap = G.QPixmap(max(1, round(width * dpr)), max(1, round(height * dpr)))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(C.Qt.transparent)
        p = G.QPainter(pixmap)
        p.setRenderHint(G.QPainter.Antialiasing)

        rect = C.QRectF(0.6, 0.6, width - 1.2, height - 1.2)
        shape = G.QPainterPath()
        shape.addRoundedRect(rect, 22.0, 22.0)
        p.setClipPath(shape)

        base = G.QLinearGradient(0, 0, width * 0.8, height)
        base.setColorAt(0, G.QColor(65, 65, 65, 255 if reduce_transparency else 238))
        base.setColorAt(0.4, G.QColor(35, 35, 35, 255 if reduce_transparency else 240))
        base.setColorAt(1, G.QColor(17, 17, 17, 255 if reduce_transparency else 242))
        p.fillPath(shape, base)

        # These low-alpha light pools are static and keep the surface graphite.
        def light(cx, cy, radius, color):
            gradient = G.QRadialGradient(C.QPointF(cx, cy), radius)
            gradient.setColorAt(0, color)
            gradient.setColorAt(0.52, G.QColor(color.red(), color.green(), color.blue(), max(0, color.alpha() // 3)))
            gradient.setColorAt(1, G.QColor(color.red(), color.green(), color.blue(), 0))
            p.fillRect(C.QRectF(0, 0, width, height), gradient)

        light(width * 0.10, -height * 0.12, width * 0.72, G.QColor(156, 156, 156, 34))
        light(width * 0.94, height * 0.28, width * 0.47, G.QColor(141, 141, 141, 20))
        light(width * 0.52, height * 1.15, width * 0.55, G.QColor(102, 102, 102, 15))

        p.setClipping(False)
        rim = G.QLinearGradient(0, 0, width, height)
        rim.setColorAt(0, G.QColor(236, 236, 236, 79))
        rim.setColorAt(0.35, G.QColor(195, 195, 195, 31))
        rim.setColorAt(0.78, G.QColor(179, 179, 179, 16))
        rim.setColorAt(1, G.QColor(216, 216, 216, 40))
        p.setPen(G.QPen(G.QBrush(rim), 1.0))
        p.setBrush(C.Qt.NoBrush)
        p.drawPath(shape)
        p.end()

        self._backdrop = pixmap
        self._cache_key = (width, height, dpr, reduce_transparency)

    def paintEvent(self, event):
        key = (max(1, self.width()), max(1, self.height()), self.devicePixelRatioF(),
               bool(self.property("reduceTransparency")))
        if self._backdrop is None or self._cache_key != key:
            self._make_backdrop()
        painter = G.QPainter(self)
        painter.drawPixmap(0, 0, self._backdrop)
        painter.end()
