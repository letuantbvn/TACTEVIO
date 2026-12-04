"""Validated control configuration and gesture math for TACTEVIO V3.4."""
import copy
import math

DIAL_DEFAULTS = {
    "mode": "vertical", "sensitivity": 1.0, "fine_sensitivity": 0.2,
    "coarse_sensitivity": 2.0, "step": 1, "acceleration": True,
    "haptics": True, "double_tap_reset": False,
}
TOUCH_DEFAULTS = {
    "sensitivity": 1.35, "scroll_sensitivity": 1.0, "tap_to_click": True,
    "long_press_right": True, "two_finger_scroll": True,
    "three_finger_page_swipe": True, "haptics": True,
}
DIAL_MODES = ("vertical", "rotary")
DIAL_FIELDS = frozenset(DIAL_DEFAULTS)
TOUCH_FIELDS = frozenset(TOUCH_DEFAULTS)


def _number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    value = float(value)
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def _boolean(value, name):
    if type(value) is not bool:
        raise ValueError(f"{name} must be boolean")
    return value


def validate_dial(config=None):
    if config is None:
        return copy.deepcopy(DIAL_DEFAULTS)
    if not isinstance(config, dict):
        raise ValueError("Dial configuration must be an object")
    extra = set(config) - DIAL_FIELDS
    if extra:
        raise ValueError("Unknown dial fields: " + ", ".join(sorted(extra)))
    result = copy.deepcopy(DIAL_DEFAULTS)
    result.update(config)
    if result["mode"] not in DIAL_MODES:
        raise ValueError("Dial mode must be vertical or rotary")
    for key, low, high in (
        ("sensitivity", 0.1, 5.0),
        ("fine_sensitivity", 0.01, 1.0),
        ("coarse_sensitivity", 1.0, 8.0),
    ):
        result[key] = _number(result[key], key, low, high)
    if type(result["step"]) is not int or not 1 <= result["step"] <= 10:
        raise ValueError("Dial step must be an integer from 1 to 10")
    for key in ("acceleration", "haptics", "double_tap_reset"):
        result[key] = _boolean(result[key], key)
    return result


def validate_touch(config=None):
    if config is None:
        return copy.deepcopy(TOUCH_DEFAULTS)
    if not isinstance(config, dict):
        raise ValueError("Touch configuration must be an object")
    extra = set(config) - TOUCH_FIELDS
    if extra:
        raise ValueError("Unknown touch fields: " + ", ".join(sorted(extra)))
    result = copy.deepcopy(TOUCH_DEFAULTS)
    result.update(config)
    result["sensitivity"] = _number(result["sensitivity"], "sensitivity", 0.25, 5.0)
    result["scroll_sensitivity"] = _number(
        result["scroll_sensitivity"], "scroll_sensitivity", 0.25, 4.0
    )
    for key in (
        "tap_to_click", "long_press_right", "two_finger_scroll",
        "three_finger_page_swipe", "haptics",
    ):
        result[key] = _boolean(result[key], key)
    return result


def validate_button(button):
    if not isinstance(button, dict):
        raise ValueError("Widget must be an object")
    kind = button.get("kind", "button")
    if kind == "knob":
        validate_dial(button.get("dial"))
        if "touch" in button:
            raise ValueError("Touch settings require kind=touchpad")
    elif kind == "touchpad":
        validate_touch(button.get("touch"))
        if button.get("steps"):
            raise ValueError("Touchpad widgets use pointer gestures, not macro steps")
        if "dial" in button:
            raise ValueError("Dial settings require kind=knob")
    elif "dial" in button or "touch" in button:
        raise ValueError("Control settings do not match widget kind")


def clamp_value(value):
    return max(0, min(100, int(round(value))))


def apply_delta(value, delta, sensitivity=1.0, modifier=1.0, step=1):
    if type(step) is not int or not 1 <= step <= 10:
        raise ValueError("Invalid step")
    raw = float(value) + float(delta) * float(sensitivity) * float(modifier)
    return clamp_value(round(raw / step) * step)


def angle_delta(current, previous):
    delta = float(current) - float(previous)
    if delta > math.pi:
        delta -= 2 * math.pi
    elif delta < -math.pi:
        delta += 2 * math.pi
    return delta
