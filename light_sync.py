"""IoX ↔ ELK lighting level helpers.

IoX on/off and dimmers use 0–255. ELK PLC status is 0 = OFF, 1 = ON,
2–98 = dim, and a full-on ``PC`` can also report 99. Comparing those
raw values makes every IoX ON look like a change, so the plugin resends
``pn`` and the panel answers with another ``PC``. Map before compare
and send. Status 1 must not be treated as a 1% dim.
"""

from __future__ import annotations

IOX_ON = 255
ELK_ON = 99
ELK_ON_STATUS = 1
ELK_DIM_MIN = 2
ELK_DIM_MAX = 98


def iox_status_to_int(status) -> int:
    """Coerce a PyISY status to 0–255. Unknown / negative becomes 0."""
    try:
        value = int(status)
    except (TypeError, ValueError, OverflowError):
        return 0
    if value < 0:
        return 0
    if value > IOX_ON:
        return IOX_ON
    return value


def _elk_status_to_int(level) -> int:
    try:
        return int(level)
    except (TypeError, ValueError, OverflowError):
        return 0


def elk_is_on(level) -> bool:
    """True when ELK status is ON (1), a dim level, or full-on 99."""
    return _elk_status_to_int(level) > 0


def iox_to_elk_level(status) -> int:
    """Map IoX 0–255 to ELK 0 / 2–98 / 99. Never send 1 for a dim."""
    value = iox_status_to_int(status)
    if value <= 0:
        return 0
    if value >= IOX_ON:
        return ELK_ON
    level = int(round(value * ELK_ON / IOX_ON))
    return max(ELK_DIM_MIN, min(ELK_DIM_MAX, level))


def elk_to_iox_level(level) -> int:
    """Map ELK status to IoX 0–255. Status 1 and 99 become 255."""
    value = _elk_status_to_int(level)
    if value <= 0:
        return 0
    if value == ELK_ON_STATUS or value >= ELK_ON:
        return IOX_ON
    return max(1, min(IOX_ON - 1, int(round(value * IOX_ON / ELK_ON))))


def elk_matches_iox(elk_status, iox_status) -> bool:
    """True when the ELK light already matches the IoX node.

    Full-on IoX (255) matches any ELK on level, including status 1 and
    99. Legacy IoX 99 (old callback wrote the ELK level straight
    through) also matches ELK on. A dim IoX value does not match ELK 1.
    """
    elk = _elk_status_to_int(elk_status)
    iox = iox_status_to_int(iox_status)
    if iox <= 0:
        return elk <= 0
    if elk <= 0:
        return False
    if iox >= IOX_ON or iox == ELK_ON:
        return True
    return elk == iox_to_elk_level(iox)
