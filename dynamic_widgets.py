"""Safe, versioned configuration and formatting for live Dynamic Widgets."""
import math
import string

SCHEMA = 1
TYPES = ("metric", "progress", "gauge", "sparkline", "status", "clock", "text")

METRICS = {
    "cpu": {"label": "CPU usage", "unit": "%", "min": 0, "max": 100, "precision": 1, "warning": 70, "critical": 90},
    "ram": {"label": "Memory usage", "unit": "%", "min": 0, "max": 100, "precision": 1, "warning": 75, "critical": 90},
    "gpu": {"label": "GPU usage", "unit": "%", "min": 0, "max": 100, "precision": 1, "warning": 75, "critical": 90},
    "disk": {"label": "Disk usage", "unit": "%", "min": 0, "max": 100, "precision": 1, "warning": 80, "critical": 95},
    "cpu_freq_mhz": {"label": "CPU frequency", "unit": "MHz", "min": 0, "max": 10000, "precision": 0, "warning": None, "critical": None},
    "ram_used_gb": {"label": "RAM used", "unit": "GB", "min": 0, "max": 1024, "precision": 1, "warning": None, "critical": None},
    "ram_total_gb": {"label": "RAM total", "unit": "GB", "min": 0, "max": 1024, "precision": 1, "warning": None, "critical": None},
    "ram_available_gb": {"label": "RAM available", "unit": "GB", "min": 0, "max": 1024, "precision": 1, "warning": None, "critical": None},
    "gpu_memory_used_mb": {"label": "GPU memory used", "unit": "MB", "min": 0, "max": 131072, "precision": 0, "warning": None, "critical": None},
    "gpu_memory_total_mb": {"label": "GPU memory total", "unit": "MB", "min": 0, "max": 131072, "precision": 0, "warning": None, "critical": None},
    "gpu_temp_c": {"label": "GPU temperature", "unit": "°C", "min": 0, "max": 120, "precision": 0, "warning": 75, "critical": 90},
    "disk_used_gb": {"label": "Disk used", "unit": "GB", "min": 0, "max": 100000, "precision": 1, "warning": None, "critical": None},
    "disk_total_gb": {"label": "Disk total", "unit": "GB", "min": 0, "max": 100000, "precision": 1, "warning": None, "critical": None},
    "disk_free_gb": {"label": "Disk free", "unit": "GB", "min": 0, "max": 100000, "precision": 1, "warning": None, "critical": None},
    "disk_read_bps": {"label": "Disk read", "unit": "MB/s", "min": 0, "max": 1024 * 1024 * 1024, "precision": 2, "warning": None, "critical": None},
    "disk_write_bps": {"label": "Disk write", "unit": "MB/s", "min": 0, "max": 1024 * 1024 * 1024, "precision": 2, "warning": None, "critical": None},
    "network_rx_bps": {"label": "Network download", "unit": "MB/s", "min": 0, "max": 1024 * 1024 * 1024, "precision": 2, "warning": None, "critical": None},
    "network_tx_bps": {"label": "Network upload", "unit": "MB/s", "min": 0, "max": 1024 * 1024 * 1024, "precision": 2, "warning": None, "critical": None},
    "network_latency_ms": {"label": "Network latency", "unit": "ms", "min": 0, "max": 2000, "precision": 1, "warning": 80, "critical": 150},
    "uptime_s": {"label": "PC uptime", "unit": "", "min": 0, "max": 315360000, "precision": 0, "warning": None, "critical": None},
    "process_count": {"label": "Running processes", "unit": "proc", "min": 0, "max": 10000, "precision": 0, "warning": None, "critical": None},
}
STATUS_METRICS = {
    "network_state": {"label": "Network status"},
    "gpu_status": {"label": "GPU status"},
    "status": {"label": "Telemetry status"},
}
_ALLOWED = {"schema", "type", "metric", "unit", "min", "max", "warning", "critical",
            "precision", "history", "refresh_ms", "template", "time_format"}
_PLACEHOLDERS = {"value", "unit", "label", "status"}


def metric_options(widget_type):
    if widget_type == "status":
        return tuple(STATUS_METRICS)
    if widget_type == "clock":
        return ()
    if widget_type == "text":
        return tuple(METRICS) + tuple(STATUS_METRICS)
    return tuple(METRICS)


def make(widget_type="metric", metric="cpu", **overrides):
    if widget_type not in TYPES:
        raise ValueError("Unknown Dynamic Widget type")
    config = {"schema": SCHEMA, "type": widget_type, "refresh_ms": 1000}
    if widget_type == "clock":
        config["time_format"] = "24h"
    else:
        config.update(precision=1, history=60)
        if metric is None:
            metric = "network_state" if widget_type == "status" else "cpu"
        if metric not in metric_options(widget_type):
            raise ValueError("Metric is not available for this widget type")
        config["metric"] = metric
        if metric in METRICS:
            meta = METRICS[metric]
            config.update(unit=meta["unit"], min=meta["min"], max=meta["max"],
                          warning=meta["warning"], critical=meta["critical"],
                          precision=meta["precision"])
        else:
            config.update(unit="", min=0, max=100, warning=70, critical=90, precision=0)
    if widget_type == "text":
        config["template"] = "{value} {unit}".strip()
    config.update(overrides)
    return validate(config)


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(name + " must be a finite number")
    return float(value)


def validate(config):
    if not isinstance(config, dict) or set(config) - _ALLOWED:
        raise ValueError("Invalid Dynamic Widget configuration fields")
    if type(config.get("schema", SCHEMA)) is not int or config.get("schema", SCHEMA) != SCHEMA:
        raise ValueError("Unsupported Dynamic Widget schema")
    kind = config.get("type")
    if kind not in TYPES:
        raise ValueError("Unknown Dynamic Widget type")
    if type(config.get("refresh_ms", 1000)) is not int or not 500 <= config.get("refresh_ms", 1000) <= 10000:
        raise ValueError("Refresh interval must be 500–10000 ms")
    if type(config.get("history", 60)) is not int or not 5 <= config.get("history", 60) <= 120:
        raise ValueError("History must be 5–120 samples")
    if type(config.get("precision", 1)) is not int or not 0 <= config.get("precision", 1) <= 2:
        raise ValueError("Precision must be 0–2")
    if kind == "clock":
        if "metric" in config and config["metric"] is not None:
            raise ValueError("Clock widgets do not bind to a PC metric")
        if config.get("time_format", "24h") not in ("24h", "12h"):
            raise ValueError("Clock format must be 24h or 12h")
        return {"schema": SCHEMA, "type": kind, "refresh_ms": config.get("refresh_ms", 1000),
                "time_format": config.get("time_format", "24h")}
    metric = config.get("metric")
    if metric not in metric_options(kind):
        raise ValueError("Metric is not allowed for this widget type")
    unit = config.get("unit", METRICS.get(metric, {}).get("unit", ""))
    if not isinstance(unit, str) or len(unit) > 12 or any(ord(c) < 32 for c in unit) or "{" in unit or "}" in unit:
        raise ValueError("Unit must be plain text (max 12 characters)")
    out = dict(config, schema=SCHEMA, type=kind, metric=metric, unit=unit)
    if metric in METRICS:
        meta = METRICS[metric]
        lo = _number(config.get("min", meta["min"]), "Minimum")
        hi = _number(config.get("max", meta["max"]), "Maximum")
        if not lo < hi:
            raise ValueError("Minimum must be less than maximum")
        out.update(min=lo, max=hi)
        for key in ("warning", "critical"):
            if key in config and config[key] is not None:
                out[key] = _number(config[key], key.title())
        warning, critical = out.get("warning"), out.get("critical")
        if warning is not None and not lo <= warning <= hi:
            raise ValueError("Warning threshold is outside the range")
        if critical is not None and not lo <= critical <= hi:
            raise ValueError("Critical threshold is outside the range")
        if warning is not None and critical is not None and warning > critical:
            raise ValueError("Warning must not exceed critical")
    elif kind == "status":
        out.pop("min", None); out.pop("max", None)
        out.pop("warning", None); out.pop("critical", None)
    if kind == "text":
        template = config.get("template", "{value} {unit}")
        if not isinstance(template, str) or not 1 <= len(template) <= 100:
            raise ValueError("Text template must be 1–100 characters")
        try:
            parts = list(string.Formatter().parse(template))
        except ValueError as exc:
            raise ValueError("Invalid text template") from exc
        for _, field, spec, conversion in parts:
            if field is not None and (field not in _PLACEHOLDERS or spec or conversion):
                raise ValueError("Template placeholders: {value}, {unit}, {label}, {status}")
        out["template"] = template
    elif "template" in out:
        out.pop("template")
    if kind != "clock":
        out.pop("time_format", None)
    return out


def format_value(metric, value, unit=None, precision=None):
    if value is None:
        return "—"
    if metric in STATUS_METRICS:
        text = str(value).strip().lower()
        return {"online": "Online", "local": "Local only", "offline": "Offline",
                "ready": "Ready", "warming_up": "Warming up", "degraded": "Degraded",
                "available": "Available", "aggregate": "Available (aggregate)",
                "unavailable": "Unavailable", "detecting": "Detecting"}.get(text, text.replace("_", " ").title()[:24])
    if metric not in METRICS:
        return "—"
    try:
        number = float(value)
        if not math.isfinite(number):
            return "—"
    except (TypeError, ValueError):
        return "—"
    meta = METRICS[metric]
    if metric == "uptime_s":
        seconds = max(0, int(number))
        days, rem = divmod(seconds, 86400)
        hours, rem = divmod(rem, 3600)
        minutes, seconds = divmod(rem, 60)
        return (f"{days}d " if days else "") + f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    if metric.endswith("_bps"):
        number /= 1024 * 1024
    places = meta["precision"] if precision is None else max(0, min(2, int(precision)))
    suffix = meta["unit"] if unit is None else unit
    return f"{number:.{places}f}" + ((" " + suffix) if suffix else "")


def severity(value, warning=None, critical=None):
    try:
        number = float(value)
        if not math.isfinite(number):
            return "unknown"
    except (TypeError, ValueError):
        return "unknown"
    if critical is not None and number >= critical:
        return "critical"
    if warning is not None and number >= warning:
        return "warning"
    return "normal"


def status_severity(value):
    text = str(value or "").strip().lower()
    if text in ("online", "ready", "available"):
        return "normal"
    if text in ("local", "aggregate", "warming_up", "detecting", "degraded"):
        return "warning"
    if text in ("offline", "unavailable", "denied", "error"):
        return "critical"
    return "unknown"
