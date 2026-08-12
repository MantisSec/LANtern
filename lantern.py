"""
LANtern — 📡 · who's on your network?   (desktop GUI, PySide6)

Maps your local WiFi/LAN in real time on a cinematic network radar: the router
at the centre, every device orbiting it, colour-coded by trust
(green known / amber new / red unknown). Baseline allowlist, continuous
scanning and alerts when a stranger appears.

Run:  python lantern.py

Cross-platform (Windows + Linux). Requires: PySide6 (engine is pure stdlib).
Responsible use: scan only networks you own or are authorised to test.
"""

from __future__ import annotations

import os
import sys
import math
import random
import webbrowser

from PySide6.QtCore import Qt, QThread, QObject, Signal, Slot, QTimer, QPointF
from PySide6.QtGui import (QFont, QColor, QPainter, QPen, QBrush, QLinearGradient,
                           QRadialGradient, QPixmap, QIcon)
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QProgressBar, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QMessageBox, QCheckBox, QInputDialog,
)

import scanner
import store
import graph

# ---- palette --------------------------------------------------------------
BG0, BG1 = "#04070f", "#0a1526"
PAPER, MUTED = "#dbe4f0", "#6b7688"
CYAN = "#35e0ff"
GREEN, AMBER, RED, GOLD = "#3ad07f", "#ffb020", "#ff2b3d", "#c9a227"
TRUST_C = {"known": GREEN, "new": AMBER, "unknown": RED}
ICON = {"router": "📡", "pc": "🖥️", "laptop": "💻", "mobile": "📱",
        "printer": "🖨️", "tv": "📺", "camera": "📷", "iot": "💡", "unknown": "❓"}
MONO = "'Cascadia Code','JetBrains Mono',Consolas,monospace"

_ICON_SVG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.svg")


def _logo_pixmap(size):
    try:
        from PySide6.QtSvg import QSvgRenderer
        r = QSvgRenderer(_ICON_SVG)
        if not r.isValid():
            return None
        pm = QPixmap(size, size); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); r.render(p); p.end()
        return pm
    except Exception:
        return None


def app_icon():
    pm = _logo_pixmap(128)
    return QIcon(pm) if pm else QIcon()


QSS = f"""
QWidget {{ background:transparent; color:{PAPER}; font-family:'Segoe UI',sans-serif; font-size:14px; }}
#glass {{ background:rgba(10,18,34,0.55); border:1px solid rgba(120,160,220,0.18); border-radius:18px; }}
QPushButton {{ background:#123; background:rgba(20,40,64,0.7); border:1px solid {CYAN};
               border-radius:10px; padding:10px 18px; color:{PAPER}; font-weight:700; letter-spacing:1px; }}
QPushButton:hover {{ background:rgba(30,70,100,0.8); }}
QPushButton:disabled {{ background:rgba(20,28,46,0.6); border:1px solid #24314c; color:{MUTED}; }}
QPushButton#go {{ background:rgba(53,224,255,0.14); }}
QCheckBox {{ color:{MUTED}; font-family:{MONO}; font-size:12px; }}
QProgressBar {{ background:rgba(6,11,22,0.7); border:1px solid rgba(120,160,220,0.18); border-radius:7px; height:9px; text-align:center; }}
QProgressBar::chunk {{ background:{CYAN}; border-radius:6px; }}
QTableWidget {{ background:rgba(6,10,20,0.45); border:1px solid rgba(120,160,220,0.14); border-radius:12px; gridline-color:rgba(30,45,70,0.5); }}
QHeaderView::section {{ background:transparent; color:{MUTED}; border:none; padding:8px; font-family:{MONO}; font-size:11px; letter-spacing:1px; }}
QTableWidget::item {{ padding:6px; }}
QTableWidget::item:selected {{ background:rgba(20,40,64,0.8); }}
QScrollBar:vertical {{ background:transparent; width:10px; }}
QScrollBar::handle:vertical {{ background:#24314c; border-radius:5px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height:0; }}
"""


class Worker(QObject):
    device = Signal(object)
    progress = Signal(int, int)
    finished = Signal(dict)

    @Slot()
    def run(self):
        res = scanner.scan(on_device=lambda d: self.device.emit(d),
                           on_progress=lambda d, t: self.progress.emit(d, t))
        self.finished.emit(res)


class LanternWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.data = store.load()
        self.result = {"devices": [], "gateway": "", "local_ip": ""}
        self.thread = None
        self.worker = None
        self._phase = 0.0
        self._blips = [(random.uniform(0, 2 * math.pi), random.uniform(0.2, 0.95),
                        random.choice([GREEN, AMBER, RED, CYAN])) for _ in range(10)]

        self.setWindowTitle("LANtern — who's on your network?")
        self.setWindowIcon(app_icon())
        self.resize(940, 660)
        self.setStyleSheet(QSS)
        self._build()

        self._timer = QTimer(self); self._timer.timeout.connect(self._anim); self._timer.start(45)
        self._watch = QTimer(self); self._watch.timeout.connect(self.start_scan)

    # ---- radar background --------------------------------------------------

    def _anim(self):
        self._phase += 1.0
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor(BG0)); g.setColorAt(.5, QColor(BG1)); g.setColorAt(1, QColor(BG0))
        p.fillRect(self.rect(), g)
        p.setPen(QPen(QColor(22, 40, 64, 60), 1))
        for x in range(0, w, 44): p.drawLine(x, 0, x, h)
        for y in range(0, h, 44): p.drawLine(0, y, w, y)
        self._draw_radar(p, w, h)
        vg = QRadialGradient(w * .5, h * .45, max(w, h) * .75)
        vg.setColorAt(0, QColor(0, 0, 0, 0)); vg.setColorAt(.72, QColor(0, 0, 0, 0)); vg.setColorAt(1, QColor(0, 0, 0, 165))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(vg)); p.drawRect(self.rect())
        p.setPen(QPen(QColor(120, 160, 220, 55), 1))
        for cx, cy, dx, dy in [(16, 16, 1, 1), (w-16, 16, -1, 1), (16, h-16, 1, -1), (w-16, h-16, -1, -1)]:
            p.drawLine(cx, cy, cx+16*dx, cy); p.drawLine(cx, cy, cx, cy+16*dy)
        p.end()

    def _draw_radar(self, p, w, h):
        cx, cy = w * 0.72, h * 0.42
        R = min(w, h) * 0.34
        p.setBrush(Qt.NoBrush)
        for i in range(1, 5):
            p.setPen(QPen(QColor(53, 224, 255, 26), 1))
            p.drawEllipse(QPointF(cx, cy), R*i/4, R*i/4)
        p.setPen(QPen(QColor(53, 224, 255, 30), 1))
        p.drawLine(QPointF(cx-R, cy), QPointF(cx+R, cy)); p.drawLine(QPointF(cx, cy-R), QPointF(cx, cy+R))
        # rotating sweep wedge
        ang = self._phase * 0.03
        for k in range(14):
            a = ang - k * 0.05
            alpha = int(60 * (1 - k / 14))
            p.setPen(QPen(QColor(53, 224, 255, alpha), 2))
            p.drawLine(QPointF(cx, cy), QPointF(cx + math.cos(a)*R, cy + math.sin(a)*R))
        # discovery pulse
        pr = (self._phase * 2) % (R)
        p.setPen(QPen(QColor(53, 224, 255, max(0, int(60 * (1 - pr/R)))), 1))
        p.drawEllipse(QPointF(cx, cy), pr, pr)
        # blips
        for a, rr, col in self._blips:
            bx, by = cx + math.cos(a)*R*rr, cy + math.sin(a)*R*rr
            p.setPen(Qt.NoPen); p.setBrush(QColor(col)); p.drawEllipse(QPointF(bx, by), 3, 3)
        # gateway core
        rg = QRadialGradient(cx, cy, 22)
        rg.setColorAt(0, QColor(201, 162, 39, 120)); rg.setColorAt(1, QColor(201, 162, 39, 0))
        p.setBrush(QBrush(rg)); p.drawEllipse(QPointF(cx, cy), 22, 22)
        p.setBrush(QColor(18, 16, 10)); p.setPen(QPen(QColor(GOLD), 2)); p.drawEllipse(QPointF(cx, cy), 9, 9)

    # ---- UI ----------------------------------------------------------------

    def _build(self):
        outer = QVBoxLayout(self); outer.setContentsMargins(20, 18, 20, 18)
        glass = QFrame(); glass.setObjectName("glass")
        root = QVBoxLayout(glass); root.setContentsMargins(22, 18, 22, 16); root.setSpacing(12)
        outer.addWidget(glass)

        head = QHBoxLayout()
        logo = QLabel(); lp = _logo_pixmap(38)
        if lp: logo.setPixmap(lp)
        else: logo.setText("📡"); logo.setStyleSheet("font-size:28px;")
        box = QVBoxLayout(); box.setSpacing(0)
        t = QLabel("LANtern"); t.setStyleSheet(f"color:{PAPER}; font-size:25px; font-weight:800; letter-spacing:4px;")
        s = QLabel("who's on your network?"); s.setStyleSheet(f"color:{CYAN}; font-family:{MONO}; font-size:12px; letter-spacing:2px;")
        box.addWidget(t); box.addWidget(s)
        head.addWidget(logo); head.addSpacing(12); head.addLayout(box); head.addStretch(1)
        self.rec = QLabel("● IDLE"); self.rec.setStyleSheet(f"color:{MUTED}; font-family:{MONO}; font-size:12px;")
        head.addWidget(self.rec)
        root.addLayout(head)

        row = QHBoxLayout()
        self.btn = QPushButton("◎  SCAN NETWORK"); self.btn.setObjectName("go"); self.btn.clicked.connect(self.start_scan)
        self.watch_cb = QCheckBox("watch (rescan every 60s)"); self.watch_cb.stateChanged.connect(self._toggle_watch)
        row.addWidget(self.btn); row.addWidget(self.watch_cb); row.addStretch(1)
        self.btn_trust = QPushButton("✓ Trust selected"); self.btn_trust.clicked.connect(self.trust_selected); self.btn_trust.setEnabled(False)
        self.btn_map = QPushButton("🕸  OPEN MAP"); self.btn_map.clicked.connect(self.open_map); self.btn_map.setEnabled(False)
        row.addWidget(self.btn_trust); row.addWidget(self.btn_map)
        root.addLayout(row)

        self.bar = QProgressBar(); self.bar.setTextVisible(False); root.addWidget(self.bar)
        self.summary = QLabel(">> ready — hit SCAN to sweep your subnet")
        self.summary.setStyleSheet(f"color:{MUTED}; font-family:{MONO}; font-size:12px;")
        root.addWidget(self.summary)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["", "DEVICE", "TYPE", "IP", "MAC / VENDOR", "PORTS"])
        self.table.verticalHeader().setVisible(False); self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        for c in (2, 3, 4, 5): hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(lambda: self.btn_trust.setEnabled(bool(self.table.selectedItems())))
        root.addWidget(self.table, 1)

        legend = QLabel(f"<span style='color:{GREEN}'>●</span> known&nbsp;&nbsp;"
                        f"<span style='color:{AMBER}'>●</span> new&nbsp;&nbsp;"
                        f"<span style='color:{RED}'>●</span> unknown")
        legend.setTextFormat(Qt.RichText)
        legend.setStyleSheet(f"font-family:{MONO}; font-size:11px; color:{MUTED};")
        root.addWidget(legend)

    # ---- scan lifecycle ----------------------------------------------------

    def start_scan(self):
        if self.thread and self.thread.isRunning():
            return
        self.result = {"devices": [], "gateway": "", "local_ip": ""}
        self.table.setRowCount(0); self.bar.setValue(0)
        self.btn.setEnabled(False); self.btn_map.setEnabled(False)
        self.summary.setText(">> sweeping subnet …")
        self.summary.setStyleSheet(f"color:{AMBER}; font-family:{MONO}; font-size:12px;")
        self.rec.setText("● SCANNING"); self.rec.setStyleSheet(f"color:{CYAN}; font-family:{MONO}; font-size:12px; font-weight:700;")

        self.thread = QThread(); self.worker = Worker(); self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.finished.connect(self.thread.quit)
        self.thread.start()

    @Slot(int, int)
    def on_progress(self, done, total):
        self.bar.setMaximum(total); self.bar.setValue(done)

    @Slot(dict)
    def on_finished(self, res):
        self.result = res
        devs = res["devices"]
        alerts = store.update_seen(self.data, devs)
        for d in devs:
            d.trust = store.trust_of(self.data, d)
            d.first_seen, d.last_seen = store.seen_times(self.data, d)
            d.friendly = store.friendly_name(self.data, d)
        store.save(self.data)

        self.table.setRowCount(0)
        for d in devs:
            self._add_row(d)

        k = sum(1 for d in devs if d.trust == "known")
        n = sum(1 for d in devs if d.trust == "new")
        u = sum(1 for d in devs if d.trust == "unknown")
        self.btn.setEnabled(True); self.btn_map.setEnabled(bool(devs))
        self.rec.setText("● DONE"); self.rec.setStyleSheet(f"color:{CYAN}; font-family:{MONO}; font-size:12px;")
        strangers = [d for _, d in alerts if not d.is_gateway]
        if u or (n and self.data["allow"]):
            self.summary.setText(f">> {len(devs)} devices · {k} trusted · {n} new · "
                                 f"{u} UNKNOWN — review the red nodes")
            self.summary.setStyleSheet(f"color:{RED}; font-family:{MONO}; font-size:12px;")
        else:
            self.summary.setText(f">> {len(devs)} devices · {k} trusted · {n} new · {u} unknown")
            self.summary.setStyleSheet(f"color:{GREEN if not n else CYAN}; font-family:{MONO}; font-size:12px;")

    def _add_row(self, d):
        row = self.table.rowCount(); self.table.insertRow(row)
        dot = QTableWidgetItem("●"); dot.setForeground(QColor(TRUST_C.get(d.trust, AMBER)))
        dot.setTextAlignment(Qt.AlignCenter); self.table.setItem(row, 0, dot)
        disp = d.friendly or (d.hostname if d.hostname else d.ip)
        name = QTableWidgetItem(f"{ICON.get(d.dtype,'❓')}  {disp}" + ("   ⟨gateway⟩" if d.is_gateway else ""))
        name.setFont(QFont("Segoe UI", 11, QFont.DemiBold)); self.table.setItem(row, 1, name)
        self.table.setItem(row, 2, QTableWidgetItem(d.dtype))
        self.table.setItem(row, 3, QTableWidgetItem(d.ip))
        vend = d.vendor or ("randomized" if store.is_randomized(d.mac) else "—")
        self.table.setItem(row, 4, QTableWidgetItem(f"{d.mac or '—'}  {vend}"))
        pi = QTableWidgetItem(", ".join(str(p) for p in d.ports) or "—")
        pi.setForeground(QColor(MUTED)); self.table.setItem(row, 5, pi)
        self.table.item(row, 3).setData(Qt.UserRole, store.key_of(d))

    # ---- actions -----------------------------------------------------------

    def trust_selected(self):
        rows = {i.row() for i in self.table.selectedItems()}
        if not rows:
            return
        for r in rows:
            key = self.table.item(r, 3).data(Qt.UserRole)
            disp = self.table.item(r, 1).text()
            name, ok = QInputDialog.getText(self, "Trust device",
                                            f"Friendly name for:\n{disp}", text=disp.split("  ")[-1][:30])
            store.allow(self.data, key, name.strip() if ok else "")
        store.save(self.data)
        # refresh trust of current devices
        for d in self.result["devices"]:
            d.trust = store.trust_of(self.data, d)
            d.friendly = store.friendly_name(self.data, d)
        self.table.setRowCount(0)
        for d in self.result["devices"]:
            self._add_row(d)
        self.summary.setText(">> allowlist updated")
        self.summary.setStyleSheet(f"color:{GREEN}; font-family:{MONO}; font-size:12px;")

    def open_map(self):
        try:
            path = graph.build_html(self.result["devices"], self.result["gateway"], self.result["local_ip"])
            webbrowser.open("file://" + os.path.abspath(path))
            self.summary.setText(f">> network map opened → {os.path.basename(path)}")
            self.summary.setStyleSheet(f"color:{CYAN}; font-family:{MONO}; font-size:12px;")
        except Exception as exc:
            QMessageBox.critical(self, "LANtern", f"Could not build map:\n{exc}")

    def _toggle_watch(self, state):
        if state:
            self._watch.start(60000)
            if not (self.thread and self.thread.isRunning()):
                self.start_scan()
        else:
            self._watch.stop()


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(app_icon())
    win = LanternWindow(); win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
