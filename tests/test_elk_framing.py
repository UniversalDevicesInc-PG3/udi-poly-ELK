"""Truncated PC frames must not swallow the next ELK message."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elk_framing import elk_checksum_ok, recover_elk_line


def test_frank_output_200_off_is_salvaged():
    recovered = recover_elk_line('0BPCA020ACC200000E7')
    assert recovered.truncated_housecodes == ['A02']
    assert recovered.frames == ['0ACC200000E7']
    assert elk_checksum_ok('0ACC200000E7')


def test_truncated_pc_burst_keeps_xk():
    line = '0BPCA010BPCA010BPCA010BPCA010BPCA010BPCA0116RR0113211201226010007E'
    recovered = recover_elk_line(line)
    assert recovered.truncated_housecodes == ['A01'] * 6
    assert recovered.frames == ['16RR0113211201226010007E']


def test_complete_pc_is_not_treated_as_truncated():
    # Build a checksum-valid PC for A02 level 99.
    body = '0BPCA029900'
    checksum = 0
    for char in body:
        checksum += ord(char)
    frame = f'{body}{(256 - (checksum % 256)) % 256:02X}'
    recovered = recover_elk_line(frame)
    assert recovered.frames == [frame]
    assert recovered.truncated_housecodes == []


def test_startup_a04_truncated_then_xk():
    line = '0BPCA0416XK41252012012260100079'
    recovered = recover_elk_line(line)
    assert recovered.truncated_housecodes == ['A04']
    assert recovered.frames == ['16XK41252012012260100079']
