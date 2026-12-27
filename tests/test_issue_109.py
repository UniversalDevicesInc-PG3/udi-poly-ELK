"""Issue #109: change armed mode while the area is already armed."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elkm1_lib.const import ArmedStatus, ArmLevel

from nodes.Area import AreaNode


class FakeElk:
    def __init__(self, armed_status, alarm_memory=False, disarm_clears=True):
        self.armed_status = armed_status
        self.alarm_memory = alarm_memory
        self.disarm_clears = disarm_clears
        self.calls = []
        self._disarm_count = 0

    def is_armed(self):
        return self.armed_status != ArmedStatus.DISARMED

    def disarm(self, code):
        self.calls.append(('disarm', code))
        self._disarm_count += 1
        if self.disarm_clears:
            self.armed_status = ArmedStatus.DISARMED
            if self.alarm_memory and self._disarm_count >= 2:
                self.alarm_memory = False

    def arm(self, level, code):
        self.calls.append(('arm', level, code))
        if self.is_armed() and level != ArmLevel.DISARM:
            return
        if level == ArmLevel.DISARM:
            self.armed_status = ArmedStatus.DISARMED
        elif level.value in '0123456':
            self.armed_status = ArmedStatus(level.value)


def _area(elk):
    area = SimpleNamespace(
        lpfx='area_1:',
        elk=elk,
        controller=SimpleNamespace(user_code=1234),
        errors=[],
        _disarm_wait_sec=0.4,
        _disarm_poll_sec=0.05,
    )
    area.elk_panel_ready_or_queue = lambda command: True
    area.inc_error = lambda err_str, val=None: area.errors.append(err_str)
    for name in (
        '_armed_status_value',
        '_is_disarmed',
        '_area_is_armed',
        '_arm_level_from_command',
        '_wait_until_disarmed',
        '_wait_until_alarm_memory_clear',
        '_disarm_for_rearm',
        'cmd_set_armed_status',
    ):
        setattr(area, name, getattr(AreaNode, name).__get__(area, AreaNode))
    return area


def test_disarmed_area_arms_without_disarm():
    elk = FakeElk(ArmedStatus.DISARMED)
    area = _area(elk)
    area.cmd_set_armed_status({'value': '2'})
    assert elk.calls == [('arm', ArmLevel.ARMED_STAY, 1234)]
    assert elk.armed_status == ArmedStatus.ARMED_STAY
    assert area.errors == []


def test_armed_area_disarms_then_arms_new_mode():
    elk = FakeElk(ArmedStatus.ARMED_AWAY)
    area = _area(elk)
    area.cmd_set_armed_status({'value': '2'})
    assert elk.calls == [
        ('disarm', 1234),
        ('arm', ArmLevel.ARMED_STAY, 1234),
    ]
    assert elk.armed_status == ArmedStatus.ARMED_STAY
    assert area.errors == []


def test_same_armed_mode_is_a_noop():
    elk = FakeElk(ArmedStatus.ARMED_AWAY)
    area = _area(elk)
    area.cmd_set_armed_status({'value': '1'})
    assert elk.calls == []
    assert area.errors == []


def test_armed_area_can_disarm():
    elk = FakeElk(ArmedStatus.ARMED_STAY)
    area = _area(elk)
    area.cmd_set_armed_status({'value': '0'})
    assert elk.calls == [('arm', ArmLevel.DISARM, 1234)]
    assert elk.armed_status == ArmedStatus.DISARMED
    assert area.errors == []


def test_force_stay_command_value_10_maps_to_colon():
    elk = FakeElk(ArmedStatus.DISARMED)
    area = _area(elk)
    area.cmd_set_armed_status({'value': '10'})
    assert elk.calls == [('arm', ArmLevel.FORCE_ARM_TO_STAY_MODE, 1234)]
    assert area.errors == []


def test_alarm_memory_gets_second_disarm_before_rearm():
    elk = FakeElk(ArmedStatus.ARMED_AWAY, alarm_memory=True)
    area = _area(elk)
    area.cmd_set_armed_status({'value': '1'})
    # Same mode is a no-op even with alarm memory; request a different mode.
    area.cmd_set_armed_status({'value': '2'})
    assert elk.calls == [
        ('disarm', 1234),
        ('disarm', 1234),
        ('arm', ArmLevel.ARMED_STAY, 1234),
    ]
    assert elk.alarm_memory is False
    assert elk.armed_status == ArmedStatus.ARMED_STAY
    assert area.errors == []


def test_rearm_fails_if_disarm_never_completes():
    elk = FakeElk(ArmedStatus.ARMED_AWAY, disarm_clears=False)
    area = _area(elk)
    area.cmd_set_armed_status({'value': '2'})
    assert elk.calls == [('disarm', 1234)]
    assert area.errors
    assert 'did not disarm' in area.errors[0]
