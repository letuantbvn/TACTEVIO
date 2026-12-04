"""Professional real-time dashboard widgets for TACTEVIO V2.7."""
import json
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame,
    QPushButton, QFileDialog, QWidget
)

import dashboard_metrics as DM

BG = "#111216"
PANEL = "#1d1f24"
EDGE = "#363940"
FG = "#f4f5f7"
MUTED = "#9ca3af"
ACCENT = "#f1a85d"
GREEN = "#77cba0"
BLUE = "#68bbda"
PURPLE = "#a394eb"

def _rate(value, suffix="B/s"):
    value = max(0.0, float(value or 0))
    units = ("B/s", "KB/s", "MB/s", "GB/s")
    index = 0
    while value >= 1024 and index < len(units)-1:
        value /= 1024.0
        index += 1
    return f"{value:.1f} {units[index]}"

def _uptime(seconds):
    seconds = max(0, int(seconds or 0))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    return f"{days}d {hours:02d}h {minutes:02d}m" if days else f"{hours:02d}h {minutes:02d}m"

class MetricCard(QFrame):
    def __init__(self, title, accent=ACCENT):
        super().__init__()
        self.setObjectName("metricCard")
        self.setStyleSheet(
            "QFrame#metricCard{background:%s;border:1px solid %s;border-radius:9px;}" % (PANEL, EDGE)
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(13, 10, 13, 10)
        layout.setSpacing(3)
        self.heading = QLabel(title.upper())
        self.heading.setStyleSheet("color:%s;font-size:10px;font-weight:700;letter-spacing:1px;" % MUTED)
        self.value = QLabel("—")
        self.value.setStyleSheet("color:%s;font-size:23px;font-weight:700;" % FG)
        self.detail = QLabel("")
        self.detail.setStyleSheet("color:%s;font-size:10px;" % accent)
        layout.addWidget(self.heading)
        layout.addWidget(self.value)
        layout.addWidget(self.detail)

    def update_value(self, value, detail=""):
        self.value.setText(str(value))
        self.detail.setText(str(detail))

class TrendChart(QWidget):
    def __init__(self, title, series, fixed_max=None):
        super().__init__()
        self.title = title
        self.series = series
        self.fixed_max = fixed_max
        self.history = []
        self.setMinimumHeight(190)
        self.setStyleSheet("background:%s;border:1px solid %s;border-radius:9px;" % (PANEL, EDGE))

    def set_history(self, rows):
        self.history = list(rows)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(PANEL))
        p.setPen(QColor(FG))
        p.drawText(14, 20, self.title)
        left, top, right, bottom = 48, 34, self.width()-14, self.height()-27
        plot = QRectF(left, top, max(1, right-left), max(1, bottom-top))
        values = [float(row.get(key) or 0) for row in self.history for key, _, _ in self.series
                  if row.get(key) is not None]
        maximum = self.fixed_max or max(1.0, max(values, default=1.0) * 1.15)
        p.setPen(QPen(QColor("#30343b"), 1))
        for i in range(5):
            y = top + (bottom-top)*i/4
            p.drawLine(int(left), int(y), int(right), int(y))
            p.setPen(QColor(MUTED))
            p.drawText(5, int(y)+4, f"{maximum*(4-i)/4:.0f}")
            p.setPen(QPen(QColor("#30343b"), 1))
        if not self.history:
            p.setPen(QColor(MUTED))
            p.drawText(plot, Qt.AlignmentFlag.AlignCenter, "Collecting live samples…")
            return
        count = len(self.history)
        for key, name, color in self.series:
            path = QPainterPath()
            started = False
            for index, row in enumerate(self.history):
                value = row.get(key)
                if value is None:
                    started = False
                    continue
                x = left + (right-left) * (index / max(1, count-1))
                y = bottom - (bottom-top) * max(0.0, min(maximum, float(value))) / maximum
                if not started:
                    path.moveTo(x, y)
                    started = True
                else:
                    path.lineTo(x, y)
            p.setPen(QPen(QColor(color), 2))
            p.drawPath(path)
        x = left
        for key, name, color in self.series:
            p.setPen(QColor(color))
            p.drawText(x, self.height()-8, "● " + name)
            x += 105

class DashboardDialog(QDialog):
    def __init__(self, parent=None, provider=None):
        super().__init__(parent)
        self.setWindowTitle("TACTEVIO 2.7 — Professional Dashboard")
        self.resize(1180, 790)
        self.provider = provider or DM.snapshot
        self.history = deque(maxlen=120)
        root = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel("PROFESSIONAL DASHBOARD")
        title.setStyleSheet("font-size:18px;font-weight:700;color:%s;" % FG)
        self.live = QLabel("STARTING")
        self.live.setStyleSheet("color:%s;font-size:10px;font-weight:700;" % GREEN)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.live)
        root.addLayout(header)

        cards = QGridLayout()
        self.cards = {
            "cpu": MetricCard("CPU", GREEN),
            "ram": MetricCard("Memory", BLUE),
            "gpu": MetricCard("GPU", PURPLE),
            "disk": MetricCard("System disk", ACCENT),
            "rx": MetricCard("Network download", BLUE),
            "tx": MetricCard("Network upload", GREEN),
        }
        for index, key in enumerate(self.cards):
            cards.addWidget(self.cards[key], index//3, index%3)
        root.addLayout(cards)

        self.cpu_chart = TrendChart("SYSTEM LOAD  /  LAST 120 SECONDS",
                                    [("cpu", "CPU", GREEN), ("ram", "RAM", BLUE), ("gpu", "GPU", PURPLE)], 100)
        self.net_chart = TrendChart("NETWORK THROUGHPUT  /  Mbps",
                                    [("rx_mbps", "RX", BLUE), ("tx_mbps", "TX", GREEN)])
        self.disk_chart = TrendChart("DISK I/O  /  MB/s",
                                     [("read_mbps", "READ", PURPLE), ("write_mbps", "WRITE", ACCENT)])
        charts = QGridLayout()
        charts.addWidget(self.cpu_chart, 0, 0, 1, 2)
        charts.addWidget(self.net_chart, 1, 0)
        charts.addWidget(self.disk_chart, 1, 1)
        root.addLayout(charts, 1)

        self.details = QLabel("Waiting for telemetry…")
        self.details.setWordWrap(True)
        self.details.setStyleSheet("color:%s;font-size:11px;padding:6px;" % MUTED)
        root.addWidget(self.details)
        footer = QHBoxLayout()
        footer.addWidget(QLabel("Local-only telemetry • 1-second sampler • 120-point history"))
        footer.addStretch()
        export = QPushButton("Export snapshot")
        close = QPushButton("Close")
        export.clicked.connect(self.export_snapshot)
        close.clicked.connect(self.accept)
        footer.addWidget(export)
        footer.addWidget(close)
        root.addLayout(footer)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()

    def refresh(self):
        try:
            d = self.provider() or {}
        except Exception as exc:
            self.live.setText("DEGRADED")
            self.details.setText("Telemetry unavailable: " + type(exc).__name__)
            return
        cpu = d.get("cpu")
        ram = d.get("ram")
        gpu = d.get("gpu")
        disk = d.get("disk")
        self.cards["cpu"].update_value(f"{cpu:.1f}%" if isinstance(cpu, (int, float)) else "—",
                                       f"{d.get('cpu_count', '—')} logical cores • {d.get('cpu_freq_mhz') or '—'} MHz")
        self.cards["ram"].update_value(f"{ram:.1f}%" if isinstance(ram, (int, float)) else "—",
                                       f"{d.get('ram_used_gb', '—')} / {d.get('ram_total_gb', '—')} GB")
        gpu_text = f"{gpu:.1f}%" if isinstance(gpu, (int, float)) else "Unavailable"
        gpu_detail = d.get("gpu_name") or d.get("gpu_status", "not detected")
        if d.get("gpu_memory_total_mb"):
            gpu_detail += f" • {d.get('gpu_memory_used_mb', 0):.0f}/{d['gpu_memory_total_mb']:.0f} MB"
        if d.get("gpu_temp_c") is not None:
            gpu_detail += f" • {d['gpu_temp_c']:.0f}°C"
        self.cards["gpu"].update_value(gpu_text, gpu_detail)
        self.cards["disk"].update_value(f"{disk:.1f}%" if isinstance(disk, (int, float)) else "—",
                                        f"{d.get('disk_free_gb', '—')} GB free")
        rx = float(d.get("network_rx_bps") or 0) * 8 / 1_000_000
        tx = float(d.get("network_tx_bps") or 0) * 8 / 1_000_000
        self.cards["rx"].update_value(f"{rx:.2f} Mbps", _rate(d.get("network_rx_bps")))
        self.cards["tx"].update_value(f"{tx:.2f} Mbps", _rate(d.get("network_tx_bps")))
        self.history.append({
            "cpu": cpu, "ram": ram, "gpu": gpu,
            "rx_mbps": rx, "tx_mbps": tx,
            "read_mbps": float(d.get("disk_read_bps") or 0) / 1_000_000,
            "write_mbps": float(d.get("disk_write_bps") or 0) / 1_000_000,
        })
        rows = list(self.history)
        self.cpu_chart.set_history(rows)
        self.net_chart.set_history(rows)
        self.disk_chart.set_history(rows)
        interfaces = d.get("interfaces") or []
        iface_text = " • ".join(
            f"{x.get('name')} ({', '.join(x.get('ipv4') or []) or 'no IPv4'} / {x.get('speed_mbps', 0)} Mbps)"
            for x in interfaces[:4]
        ) or "No active network interface"
        gateway = d.get("gateway") or "not detected"
        latency = d.get("network_latency_ms")
        rtt = f"{latency:.1f} ms" if isinstance(latency, (int, float)) else "unavailable"
        self.details.setText(
            f"Network: {d.get('network_state', 'unknown').upper()} • {d.get('active_interface') or '—'} • "
            f"Gateway {gateway} • RTT {rtt}\n{iface_text}\n"
            f"Disk I/O  Read {_rate(d.get('disk_read_bps'))} / Write {_rate(d.get('disk_write_bps'))}  •  "
            f"Uptime {_uptime(d.get('uptime_s'))}  •  Processes {d.get('process_count', '—')}  •  "
            f"Sample {d.get('sample_interval_ms', 1000)} ms"
        )
        self.live.setText("LIVE  •  1s" if d.get("status") == "ready" else str(d.get("status", "warming_up")).upper())

    def export_snapshot(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export dashboard snapshot", "streamdesk_dashboard.json", "JSON (*.json)")
        if not path:
            return
        payload = {"exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "snapshot": self.provider(), "history": list(self.history)}
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)
