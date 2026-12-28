"""IoX 0-255 and ELK 0-99 must compare as the same on/off/level."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from light_sync import (
    elk_is_on,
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


def test_elk_status_1_is_on_not_dim():
    assert elk_to_iox_level(1) == 255
    assert elk_is_on(1)
    assert elk_is_on(99)
    assert not elk_is_on(0)
    assert elk_matches_iox(1, 255)
    assert not elk_matches_iox(1, 128)
    assert elk_to_iox_level(2) != 255
    assert 1 <= elk_to_iox_level(2) <= 254


def test_iox_dim_never_sends_elk_on_status():
    assert iox_to_elk_level(1) == 2
    assert iox_to_elk_level(3) != 1
    for iox in range(1, 255):
        elk = iox_to_elk_level(iox)
        assert 2 <= elk <= 98
        assert elk != 1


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
    assert 2 <= elk <= 98
    assert elk_matches_iox(elk, 128)
    assert not elk_matches_iox(99, 128)
    assert not elk_matches_iox(1, 128)
