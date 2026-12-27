"""IoX ↔ ELK lighting level helpers.

IoX on/off and dimmers use 0–255. ELK PLC levels are 0–99, and a full-on
``PC`` reports 99. Comparing those raw values makes every IoX ON look like
a change, so the plugin resends ``pn`` and the panel answers with another
``PC``. Map before compare and send.
"""

from __future__ import annotations

IOX_ON = 255
ELK_ON = 99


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


def iox_to_elk_level(status) -> int:
    """Map IoX 0–255 to ELK 0–99."""
    value = iox_status_to_int(status)
    if value <= 0:
        return 0
    if value >= IOX_ON:
        return ELK_ON
    return max(1, min(ELK_ON, int(round(value * ELK_ON / IOX_ON))))


def elk_to_iox_level(level) -> int:
    """Map ELK 0–99 to IoX 0–255. Full-on 99 becomes 255."""
    try:
        value = int(level)
    except (TypeError, ValueError, OverflowError):
        return 0
    if value <= 0:
        return 0
    if value >= ELK_ON:
        return IOX_ON
    return max(1, min(IOX_ON, int(round(value * IOX_ON / ELK_ON))))


def elk_matches_iox(elk_status, iox_status) -> bool:
    """True when the ELK light already matches the IoX node.

    Full-on IoX (255) matches any ELK on level. Legacy IoX 99 (old
    callback wrote the ELK level straight through) also matches ELK on.
    """
    elk = 0
    try:
        elk = int(elk_status)
    except (TypeError, ValueError):
        elk = 0
    iox = iox_status_to_int(iox_status)
    if iox <= 0:
        return elk <= 0
    if elk <= 0:
        return False
    if iox >= IOX_ON or iox == ELK_ON:
        return True
    return elk == iox_to_elk_level(iox)
