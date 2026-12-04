"""V2.7 local system/network telemetry. No external telemetry upload."""
import copy
import csv
import ipaddress
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import psutil

PUBLIC_FIELDS = (
    "status", "sample_interval_ms",
    "cpu", "cpu_count", "cpu_per_core", "cpu_freq_mhz",
    "ram", "ram_used_gb", "ram_total_gb", "ram_available_gb",
    "gpu", "gpu_name", "gpu_status", "gpu_memory_used_mb",
    "gpu_memory_total_mb", "gpu_temp_c",
    "disk", "disk_used_gb", "disk_total_gb", "disk_free_gb",
    "disk_read_bps", "disk_write_bps",
    "network_rx_bps", "network_tx_bps", "network_latency_ms",
    "network_state", "uptime_s", "process_count", "timestamp_ms",
)

def bytes_per_second(before, after, elapsed):
    if elapsed <= 0 or before is None or after is None:
        return 0.0
    return round(max(0.0, float(after) - float(before)) / elapsed, 1)

def parse_ping_output(output):
    if not output:
        return None
    if re.search(r"(?:time|thời gian)\s*<\s*1\s*ms", output, re.I):
        return 0.5
    match = re.search(r"(?:time|thời gian)\s*[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", output, re.I)
    if not match:
        return None
    try:
        return round(float(match.group(1).replace(",", ".")), 1)
    except ValueError:
        return None

def public_view(data):
    """Allowlist only aggregate metrics; never send interface names, IPs or gateway."""
    return {key: copy.deepcopy(data[key]) for key in PUBLIC_FIELDS if key in data}

class TelemetrySampler:
    def __init__(self):
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._data = {
            "status": "warming_up", "sample_interval_ms": 0,
            "cpu": None, "cpu_count": 0, "cpu_per_core": [], "cpu_freq_mhz": None,
            "ram": None, "ram_used_gb": None, "ram_total_gb": None, "ram_available_gb": None,
            "gpu": None, "gpu_name": None, "gpu_status": "detecting",
            "gpu_memory_used_mb": None, "gpu_memory_total_mb": None, "gpu_temp_c": None,
            "disk": None, "disk_used_gb": None, "disk_total_gb": None, "disk_free_gb": None,
            "network_rx_bps": 0.0, "network_tx_bps": 0.0, "network_latency_ms": None,
            "network_state": "detecting", "disk_read_bps": 0.0, "disk_write_bps": 0.0,
            "uptime_s": None, "process_count": None, "timestamp_ms": 0,
            "interfaces": [], "active_interface": None, "gateway": None,
        }
        self._net_prev = {}
        self._disk_prev = None
        self._prev_at = None
        self._gateway = None
        _now = time.monotonic()
        self._last_gateway = _now - 25.0
        self._last_ping = _now - 4.0
        self._last_gpu = _now - 4.0
        self._last_process_count = 0.0
        self._latency = None
        self._process_count = None
        self._gpu_cache = {"gpu": None, "gpu_name": None, "gpu_status": "unavailable",
                           "gpu_memory_used_mb": None, "gpu_memory_total_mb": None, "gpu_temp_c": None}
        try:
            psutil.cpu_percent(interval=None)
            psutil.cpu_percent(interval=None, percpu=True)
        except Exception:
            pass
        self._thread = threading.Thread(target=self._run, name="StreamDeskTelemetry", daemon=True)
        self._thread.start()

    def snapshot(self):
        with self._lock:
            return copy.deepcopy(self._data)

    def stop(self):
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _run(self):
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                sample = self._sample(started)
                with self._lock:
                    self._data = sample
            except Exception as exc:
                with self._lock:
                    self._data = dict(self._data, status="degraded", sample_error=type(exc).__name__)
            self._stop.wait(max(0.05, 1.0 - (time.monotonic() - started)))

    @staticmethod
    def _gateway_from_routes():
        if os.name != "nt":
            return None
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            result = subprocess.run(["route", "print", "-4"], capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=2, creationflags=flags)
            choices = []
            for line in result.stdout.splitlines():
                parts = line.split()
                if len(parts) < 5 or parts[0] != "0.0.0.0" or parts[1] != "0.0.0.0":
                    continue
                try:
                    gateway = ipaddress.ip_address(parts[2])
                    metric = int(parts[4])
                    if gateway.version == 4 and not gateway.is_unspecified:
                        choices.append((metric, str(gateway)))
                except (ValueError, IndexError):
                    continue
            return min(choices)[1] if choices else None
        except Exception:
            return None

    @staticmethod
    def _ping(gateway):
        if not gateway:
            return None
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            result = subprocess.run(["ping", "-n", "1", "-w", "650", gateway],
                                    capture_output=True, text=True, encoding="utf-8",
                                    errors="replace", timeout=1.3, creationflags=flags)
            return parse_ping_output(result.stdout + "\n" + result.stderr)
        except Exception:
            return None

    @staticmethod
    def _gpu_sample():
        exe = shutil.which("nvidia-smi")
        if exe:
            try:
                result = subprocess.run(
                    [exe, "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=1.5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                rows = list(csv.reader(result.stdout.splitlines()))
                if result.returncode == 0 and rows and len(rows[0]) >= 5:
                    row = rows[0]
                    return {"gpu": float(row[1].strip()), "gpu_name": row[0].strip()[:80],
                            "gpu_status": "available", "gpu_memory_used_mb": float(row[2].strip()),
                            "gpu_memory_total_mb": float(row[3].strip()), "gpu_temp_c": float(row[4].strip())}
            except Exception:
                pass
        if os.name == "nt":
            powershell = shutil.which("powershell.exe") or shutil.which("powershell")
            if powershell:
                script = "$s=Get-Counter '\\GPU Engine(*)\\Utilization Percentage' -ErrorAction SilentlyContinue; if($s){$v=($s.CounterSamples | Measure-Object -Property CookedValue -Sum).Sum; [math]::Round([math]::Min(100,$v),1)}"
                try:
                    result = subprocess.run([powershell, "-NoProfile", "-Command", script],
                                            capture_output=True, text=True, encoding="utf-8",
                                            errors="replace", timeout=2.0,
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    value = float(result.stdout.strip().replace(",", ".")) if result.stdout.strip() else None
                    if result.returncode == 0 and value is not None:
                        return {"gpu": max(0.0, min(100.0, value)), "gpu_name": "Windows GPU Engine",
                                "gpu_status": "aggregate", "gpu_memory_used_mb": None,
                                "gpu_memory_total_mb": None, "gpu_temp_c": None}
                except Exception:
                    pass
        return {"gpu": None, "gpu_name": None, "gpu_status": "unavailable",
                "gpu_memory_used_mb": None, "gpu_memory_total_mb": None, "gpu_temp_c": None}

    @staticmethod
    def _interfaces():
        stats = psutil.net_if_stats()
        addresses = psutil.net_if_addrs()
        rows = []
        excluded = ("loopback", "teredo", "isatap")
        for name, state in stats.items():
            if not state.isup or any(part in name.lower() for part in excluded):
                continue
            ipv4 = []
            for address in addresses.get(name, []):
                if address.family == socket.AF_INET:
                    value = address.address
                    if not value.startswith(("127.", "169.254.")):
                        ipv4.append(value)
            rows.append({"name": name[:80], "ipv4": ipv4[:4], "speed_mbps": int(state.speed or 0),
                         "mtu": int(state.mtu or 0), "is_up": bool(state.isup)})
        return rows

    def _sample(self, now):
        per_core = psutil.cpu_percent(interval=None, percpu=True)
        cpu = round(sum(per_core) / len(per_core), 1) if per_core else round(psutil.cpu_percent(None), 1)
        memory = psutil.virtual_memory()
        drive = os.environ.get("SystemDrive", "C:") + "\\"
        try:
            disk = psutil.disk_usage(drive)
        except Exception:
            disk = psutil.disk_usage(Path.home().anchor or "C:\\")
        disk_io = psutil.disk_io_counters()
        counters = psutil.net_io_counters(pernic=True) or {}
        interfaces = self._interfaces()
        active_names = {row["name"] for row in interfaces}
        net_rx = sum(counters[n].bytes_recv for n in counters if n in active_names)
        net_tx = sum(counters[n].bytes_sent for n in counters if n in active_names)
        elapsed = max(0.25, now - self._prev_at) if self._prev_at is not None else 1.0
        rx_rate = bytes_per_second(self._net_prev.get("rx"), net_rx, elapsed)
        tx_rate = bytes_per_second(self._net_prev.get("tx"), net_tx, elapsed)
        interface_rates = {}
        next_net_prev = {"rx": net_rx, "tx": net_tx}
        for name in active_names:
            counter = counters.get(name)
            if counter is None:
                continue
            previous = self._net_prev.get("if:" + name)
            if previous:
                interface_rates[name] = (bytes_per_second(previous[0], counter.bytes_recv, elapsed) +
                                         bytes_per_second(previous[1], counter.bytes_sent, elapsed))
            else:
                interface_rates[name] = 0.0
            next_net_prev["if:" + name] = (counter.bytes_recv, counter.bytes_sent)
        read_rate = bytes_per_second(self._disk_prev[0], disk_io.read_bytes, elapsed) if self._disk_prev and disk_io else 0.0
        write_rate = bytes_per_second(self._disk_prev[1], disk_io.write_bytes, elapsed) if self._disk_prev and disk_io else 0.0
        self._net_prev = next_net_prev
        self._disk_prev = (disk_io.read_bytes, disk_io.write_bytes) if disk_io else None
        self._prev_at = now

        if now - self._last_gateway >= 30:
            self._gateway = self._gateway_from_routes()
            self._last_gateway = now
        if now - self._last_ping >= 5:
            self._latency = self._ping(self._gateway)
            self._last_ping = now
        if now - self._last_gpu >= 5:
            self._gpu_cache = self._gpu_sample()
            self._last_gpu = now
        if now - self._last_process_count >= 5:
            try:
                self._process_count = len(psutil.pids())
            except Exception:
                self._process_count = None
            self._last_process_count = now

        try:
            frequency = psutil.cpu_freq()
            cpu_freq = round(frequency.current, 0) if frequency else None
        except Exception:
            cpu_freq = None
        active = max(interfaces, key=lambda row: interface_rates.get(row["name"], 0.0), default=None) if interfaces else None
        state = "online" if self._latency is not None else ("local" if interfaces else "offline")
        result = {
            "status": "ready", "cpu": cpu, "cpu_count": psutil.cpu_count() or 0,
            "cpu_per_core": [round(float(x), 1) for x in per_core[:64]],
            "cpu_freq_mhz": cpu_freq,
            "ram": round(memory.percent, 1), "ram_used_gb": round(memory.used / 2**30, 2),
            "ram_total_gb": round(memory.total / 2**30, 2), "ram_available_gb": round(memory.available / 2**30, 2),
            "disk": round(disk.percent, 1), "disk_used_gb": round(disk.used / 2**30, 2),
            "disk_total_gb": round(disk.total / 2**30, 2), "disk_free_gb": round(disk.free / 2**30, 2),
            "disk_read_bps": read_rate, "disk_write_bps": write_rate,
            "network_rx_bps": rx_rate, "network_tx_bps": tx_rate,
            "network_latency_ms": self._latency, "network_state": state,
            "active_interface": active["name"] if active else None, "interfaces": interfaces,
            "gateway": self._gateway, "uptime_s": int(time.time() - psutil.boot_time()),
            "process_count": self._process_count, "timestamp_ms": int(time.time() * 1000),
            "sample_interval_ms": int(elapsed * 1000),
        }
        result.update(self._gpu_cache)
        return result

_SAMPLER = None
_SAMPLER_LOCK = threading.Lock()

def sampler():
    global _SAMPLER
    with _SAMPLER_LOCK:
        if _SAMPLER is None:
            _SAMPLER = TelemetrySampler()
        return _SAMPLER

def snapshot():
    return sampler().snapshot()

def public_snapshot(data=None):
    return public_view(snapshot() if data is None else data)

def shutdown():
    global _SAMPLER
    with _SAMPLER_LOCK:
        current = _SAMPLER
        _SAMPLER = None
    if current:
        current.stop()
