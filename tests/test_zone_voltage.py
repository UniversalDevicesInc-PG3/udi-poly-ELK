"""A zone must only ever report voltages that the panel has just sent."""
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elkm1_lib.notify import Notifier
from elkm1_lib.zones import Zones

from nodes.Zone import ZoneNode

ZONE = 163  # index of zone 164
AREA = SimpleNamespace(address='area_1', set_zone_logical_status=lambda *args, **kwargs: None)


class Poly:
    """Records what the node sends to PG3, in order."""
    START = 'start'

    def __init__(self):
        self.sent = []

    def subscribe(self, *args):
        pass

    def send(self, message, kind):
        self.sent.append((message, kind))

    def db_getNodeDrivers(self, address):
        return []

    def voltages(self):
        return [float(d['value']) for message, _ in self.sent
                for d in message.get('set', []) if d['driver'] == 'CV']

    def drivers(self):
        return {d['driver'] for message, _ in self.sent for d in message.get('set', [])}


class Setup:
    def __init__(self):
        self.notifier = Notifier()
        self.requests = []
        self.zones = Zones(SimpleNamespace(send=self.requests.append), self.notifier)
        self.poly = Poly()
        elk = SimpleNamespace(zones=self.zones, add_handler=self.notifier.attach)
        controller = SimpleNamespace(
            poly=self.poly, logger=None, elk=elk, temperature_uom=17,
            inc_error=lambda err, val=None: pytest.fail(str(err)),
            get_system_trouble_status_for_zone=lambda zone: {})
        self.node = ZoneNode(controller, AREA,
                             'zone_164', self.zones[ZONE])

    def reply(self, volts, zone=ZONE):
        self.notifier.notify('ZV', {'zone_number': zone, 'zone_voltage': volts})

    def clear(self):
        self.poly.sent.clear()
        self.requests.clear()


@pytest.fixture
def zone():
    s = Setup()
    s.node.start()
    s.reply(3.1)
    return s


def test_start_reports_no_voltage_until_the_panel_replies():
    s = Setup()
    s.node.start()
    assert s.poly.voltages() == []
    s.reply(3.1)
    assert s.poly.voltages() == [3.1]


def test_query_reports_only_the_new_voltage(zone):
    zone.clear()
    zone.node.query()
    assert zone.poly.voltages() == []
    zone.reply(2.5)
    assert zone.poly.voltages() == [2.5]


def test_query_reports_an_unchanged_voltage_once(zone):
    zone.clear()
    zone.node.query()
    zone.reply(3.1)
    assert zone.poly.voltages() == [3.1]


def test_query_asks_the_panel_once_and_still_reports_other_drivers(zone):
    zone.clear()
    zone.node.query()
    assert len(zone.requests) == 1
    assert {d['driver'] for d in ZoneNode.drivers} - {'CV'} <= zone.poly.drivers()


def test_another_zones_reply_is_ignored(zone):
    zone.clear()
    zone.node.query()
    zone.reply(9.9, zone=ZONE + 1)
    assert zone.poly.voltages() == []
    zone.reply(2.5)
    assert zone.poly.voltages() == [2.5]


def test_poll_reports_changes_only(zone):
    zone.node.set_poll_voltage(1)
    zone.clear()
    zone.node.shortPoll(poll_voltage=True)
    assert len(zone.requests) == 1
    zone.reply(3.1)
    assert zone.poly.voltages() == []
    zone.reply(2.5)
    assert zone.poly.voltages() == [2.5]
