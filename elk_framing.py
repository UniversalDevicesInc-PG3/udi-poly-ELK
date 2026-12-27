"""Recover truncated or concatenated ELK ASCII frames.

A complete PLC change (`PC`) is 13 characters: ``0B PC A02 LL 00 CS``.
The M1XEP sometimes delivers only the 7-character prefix ``0BPCA02`` and
glues the next frame onto it, for example Frank's
``0BPCA020ACC200000E7`` (truncated A02 + Output 200 OFF). ``elkm1_lib``
splits on CRLF and then drops the whole line, so the lighting change and
the following output/XK/RR message are both lost.

Call ``apply_elk_framing_patches()`` once before ``Elk.connect()``.
"""

from __future__ import annotations

import logging
import re
import time
from collections import namedtuple

from elkm1_lib.connection import Connection
from elkm1_lib.message import decode, housecode_to_index, ps_encode

LOG = logging.getLogger(__name__)

_APPLIED = False
_TRUNCATED_PC = re.compile(r'^0BPC([A-P]\d{2})')
_PS_DEBOUNCE_SEC = 1.0
_last_ps = {}

RecoveredLine = namedtuple('RecoveredLine', ['frames', 'truncated_housecodes'])


def elk_checksum_ok(msg: str) -> bool:
    """True when length and checksum match the ELK ASCII frame rules."""
    try:
        if int(msg[:2], 16) != (len(msg) - 2):
            return False
        checksum = int(msg[-2:], 16)
        for char in msg[:-2]:
            checksum += ord(char)
        return (checksum % 256) == 0
    except (ValueError, IndexError):
        return False


def recover_elk_line(msg: str) -> RecoveredLine:
    """Split a bad CRLF line into complete frames and truncated PC housecodes."""
    frames = []
    truncated = []
    i = 0
    n = len(msg)
    while i < n:
        rest = msg[i:]
        taken = _take_complete_frame(rest)
        if taken:
            frames.append(taken)
            i += len(taken)
            continue
        match = _TRUNCATED_PC.match(rest)
        if match and not _looks_like_complete_pc(rest):
            truncated.append(match.group(1))
            i += 7
            continue
        i += 1
    return RecoveredLine(frames, truncated)


def _take_complete_frame(rest: str) -> str | None:
    if len(rest) < 6:
        return None
    try:
        body_len = int(rest[:2], 16)
    except ValueError:
        return None
    total = body_len + 2
    if total < 6 or len(rest) < total:
        return None
    cand = rest[:total]
    if elk_checksum_ok(cand):
        return cand
    return None


def _looks_like_complete_pc(rest: str) -> bool:
    """True when rest starts with a checksum-valid 13-character PC frame."""
    if len(rest) < 13 or not rest.startswith('0BPC'):
        return False
    return elk_checksum_ok(rest[:13])


def _request_light_bank(connection: Connection, housecode: str) -> None:
    try:
        bank = housecode_to_index(housecode) // 64
    except ValueError:
        return
    now = time.monotonic()
    last = _last_ps.get(bank, 0)
    if now - last < _PS_DEBOUNCE_SEC:
        return
    _last_ps[bank] = now
    LOG.info('Requesting lighting status bank %s after truncated PC %s', bank, housecode)
    connection.send(ps_encode(bank))


def apply_elk_framing_patches() -> None:
    """Idempotent patch: recover concatenated frames and marshal writes to the ELK loop."""
    global _APPLIED
    if _APPLIED:
        return

    orig_got = Connection._got_data_callback
    orig_send = Connection.send

    def _got_data_callback(self, data: str) -> None:
        LOG.debug("got_data '%s'", data)
        try:
            decoded = decode(data)
            if decoded:
                self._notifier.notify(decoded[0], decoded[1])
            return
        except (ValueError, AttributeError):
            pass

        recovered = recover_elk_line(data)
        if not recovered.frames and not recovered.truncated_housecodes:
            orig_got(self, data)
            return

        LOG.warning(
            "Recovered ELK line %r frames=%s truncated_pc=%s",
            data,
            recovered.frames,
            recovered.truncated_housecodes,
        )
        for frame in recovered.frames:
            try:
                decoded = decode(frame)
                if decoded:
                    self._notifier.notify(decoded[0], decoded[1])
            except (ValueError, AttributeError) as exc:
                LOG.error("Invalid recovered message '%s'", frame, exc_info=exc)
        for housecode in recovered.truncated_housecodes:
            _request_light_bank(self, housecode)

    def send(self, msg) -> None:
        loop = getattr(self, '_loop', None)
        if loop is not None and loop.is_running():
            try:
                import asyncio
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is not loop:
                loop.call_soon_threadsafe(orig_send, self, msg)
                return
        orig_send(self, msg)

    Connection._got_data_callback = _got_data_callback
    Connection.send = send
    _APPLIED = True
    LOG.info('Applied ELK framing recovery and thread-safe send patches')
