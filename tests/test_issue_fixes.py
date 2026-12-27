"""Fixes for GitHub issues #91, #96, and #106."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elkm1_lib.const import ElkRPStatus

from nodes.Area import AreaNode
from nodes.Controller import Controller


class Notices(dict):
    def delete(self, key):
        self.pop(key, None)


def _controller():
    ctl = SimpleNamespace(
        lpfx='controller:',
        errors=0,
        system_trouble_save={},
        poly=SimpleNamespace(Notices=Notices()),
        drivers={},
        elk=SimpleNamespace(panel=SimpleNamespace(remote_programming_status=0)),
    )

    def set_driver(driver, value, force=False):
        ctl.drivers[driver] = value

    def inc_error(err_str, val=None):
        ctl.errors += 1 if val is None else val

    def dec_error(val=None):
        ctl.errors -= 1 if val is None else val

    def err_notice(name, err_str):
        ctl.poly.Notices[name] = err_str

    ctl.setDriver = set_driver
    ctl.inc_error = inc_error
    ctl.dec_error = dec_error
    ctl.err_notice = err_notice
    ctl.set_remote_programming_status = (
        lambda val=None, force=False: Controller.set_remote_programming_status(
            ctl, val, force
        )
    )
    ctl._clear_saved_zone_trouble = (
        lambda zn: Controller._clear_saved_zone_trouble(ctl, zn)
    )
    ctl.get_system_trouble_status_for_zone = (
        lambda zn: Controller.get_system_trouble_status_for_zone(ctl, zn)
    )
    return ctl


def test_rp_status_enum_is_published_as_int():
    ctl = _controller()
    ctl.elk.panel.remote_programming_status = ElkRPStatus.CONNECTED
    Controller.set_remote_programming_status(ctl)
    assert ctl.drivers['GV2'] == 1
    assert isinstance(ctl.drivers['GV2'], int)


def test_saved_zone_trouble_decrements_errors_when_zone_appears():
    ctl = _controller()
    ctl.errors = 1
    ctl.system_trouble_save[23] = ['Transmitter Low Battery']
    ctl.poly.Notices['stbz_23'] = 'startup'
    saved = Controller.get_system_trouble_status_for_zone(ctl, 23)
    assert saved == ['Transmitter Low Battery']
    assert ctl.errors == 0
    assert 23 not in ctl.system_trouble_save
    assert 'stbz_23' not in ctl.poly.Notices


def test_alarm_memory_is_not_an_unknown_callback():
    area = SimpleNamespace(
        lpfx='area_1:',
        elk=SimpleNamespace(alarm_memory=False),
        set_alarm_state=lambda *a, **k: None,
        set_armed_status=lambda *a, **k: None,
        set_arm_up_state=lambda *a, **k: None,
        set_chime_mode=lambda *a, **k: None,
        set_user=lambda *a, **k: None,
        inc_error=lambda *a, **k: None,
    )
    area.set_alarm_memory = (
        lambda val=None, force=False: AreaNode.set_alarm_memory(area, val, force)
    )
    AreaNode.callback(area, None, {'alarm_memory': True})
    AreaNode.set_alarm_memory(area, False)
