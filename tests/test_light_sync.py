"""IoX 0-255 and ELK 0-99 must compare as the same on/off/level."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from light_sync import (
    elk_matches_iox,
    elk_to_iox_level,
    iox_status_to_int,
    iox_to_elk_level,
)


def test_full_on_maps_both_ways():
    assert iox_to_elk_level(255) == 99
    assert elk_to_iox_level(99) == 255
    assert elk_matches_iox(99, 255)
    assert elk_matches_iox(99, 99)


def test_off_matches():
    assert iox_to_elk_level(0) == 0
    assert elk_to_iox_level(0) == 0
    assert elk_matches_iox(0, 0)
    assert not elk_matches_iox(99, 0)
    assert not elk_matches_iox(0, 255)


def test_unknown_and_negative_are_off():
    assert iox_status_to_int(float('-inf')) == 0
    assert iox_status_to_int(None) == 0
    assert elk_matches_iox(0, float('-inf'))


def test_dimmer_mid_level_round_trip():
    elk = iox_to_elk_level(128)
    assert 1 <= elk <= 98
    assert elk_matches_iox(elk, 128)
    assert not elk_matches_iox(99, 128)
