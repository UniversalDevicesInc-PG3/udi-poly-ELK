

import time
from threading import Thread,Event
from udi_interface import LOGGER
from node_funcs import get_valid_node_name
from nodes import BaseNode,ZoneNode,KeypadNode
from elkm1_lib.const import (
    Max,
    ArmedStatus,
    ZoneType,
    ZoneLogicalStatus,
    ZonePhysicalStatus,
    ChimeMode,
    ArmLevel,
)

# For faster lookups
BYPASSED = ZoneLogicalStatus['BYPASSED'].value
VIOLATED = ZoneLogicalStatus['VIOLATED'].value


class AreaNode(BaseNode):

    def __init__(self, controller, address, elk):
        self.elk    = elk
        self.init   = False
        self.status = None
        self.state  = None
        self.zones_bypassed = 0
        self.zones_violated = 0
        self.zones_logical_status = [None] * Max.ZONES.value
        self.zones_physical_status = [None] * Max.ZONES.value
        self._zone_nodes = list()
        self._keypad_nodes = list()
        self.poll_voltages = False
        self.requested_chime_mode = None
        self.ready = False
        self._disarm_wait_sec = 8.0
        self._disarm_poll_sec = 0.2
        name        = get_valid_node_name(self.elk.name)
        if name == "":
            name = f'Area_{self.elk.index + 1}'
        super(AreaNode, self).__init__(controller, address, address, name)
        controller.poly.subscribe(controller.poly.START, self.start, address)

    def start(self):
        LOGGER.debug(f"{self.lpfx}")
        try:
            self.elk.add_callback(self.callback)
            self.set_drivers(force=True)
            self.reportDrivers()
            # elkm1_lib uses zone numbers starting at zero.
            for zn in range(Max.ZONES.value):
                LOGGER.debug(f'{self.lpfx} index={zn} area={self.controller.elk.zones[zn].area} definition={self.controller.elk.zones[zn].definition}')
                # Add zones that are in my area, and are defined.
                if self.controller.elk.zones[zn].definition !=  ZoneType.DISABLED and self.controller.elk.zones[zn].area == self.elk.index:
                    LOGGER.info(f"{self.lpfx} area {self.elk.index} {self.elk.name} node={self.name} adding zone node {zn} '{self.controller.elk.zones[zn].name}'")
                    address = f'zone_{zn+1}'
                    node = self.controller.add_node(address, ZoneNode(self.controller, self, address, self.controller.elk.zones[zn]))
                    if node is not None:
                        self._zone_nodes.append(node)
            for n in range(Max.KEYPADS.value):
                if self.controller.elk.keypads[n].area == self.elk.index:
                    LOGGER.info(f"{self.lpfx} area {self.elk.index} {self.elk.name} node={self.name} adding keypad node {n} '{self.controller.elk.keypads[n]}'")
                    address = f'keypad_{n+1}'
                    node = self.controller.add_node(address,KeypadNode(self.controller, self, address, self.controller.elk.keypads[n]))
                    if node is not None:
                        self._keypad_nodes.append(node)
                else:
                    LOGGER.debug(f"{self.lpfx} area {self.elk.index} {self.elk.name} node={self.name} skipping keypad node {n} '{self.controller.elk.keypads[n]}'")
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")
        self.ready = True

    def get_zone_node(self,zone_index):
        for zn in self._zone_nodes:
            if zn.elk.index + 1 == zone_index:
                return zn
        return None

    def shortPoll(self):
        # Only Poll Zones if we want voltages
        LOGGER.debug(f'{self.lpfx} ready={self.ready} poll_voltages={self.poll_voltages}')
        if not self.ready:
            return False
        if self.poll_voltages:
            for zn in self._zone_nodes:
                zn.shortPoll(poll_voltage=self.poll_voltages)

    def longPoll(self):
        pass

    # Area:callback: area_1:Home: cs={'last_log': {'event': 1174, 'number': 1, 'index': 0, 'timestamp': '2021-02-06T14:47:00+00:00', 'user_number': 1}}
    # user_number=1 was me
    def callback(self, element, changeset):
        LOGGER.info(f'{self.lpfx} cs={changeset}')
        try:
            ignore = ['is_exit','timer1','timer2']
            for cs in changeset:
                if cs == 'alarm_state':
                    self.set_alarm_state(changeset[cs])
                elif cs == 'armed_status':
                    self.set_armed_status(changeset[cs])
                elif cs == 'arm_up_state':
                    self.set_arm_up_state(changeset[cs])
                elif cs == 'last_log':
                    # Need to investigate this more, do we really need this if keypad callback is setting it?
                    if 'user_number' in changeset[cs]:
                        self.set_user(int(changeset[cs]['user_number']))
                elif cs == 'chime_mode':
                    # chime_mode=('Chime', <ChimeMode.Chime: 1>)
                    # elk.chime_mode=('OFF', <ChimeMode.OFF: 0>)
                    LOGGER.debug(f"key={changeset[cs][0]} val={changeset[cs][1]}")
                    self.set_chime_mode(changeset[cs][1])
                elif cs == 'alarm_memory':
                    # AM: alarm memory must be cleared with a second disarm
                    # before the panel will arm again. Fixes #106.
                    self.set_alarm_memory(changeset[cs])
                elif cs in ignore:
                    LOGGER.debug(f"Nothing to do for key={cs} val={changeset[cs]}")
                else:
                    LOGGER.warning(f'{self.lpfx} Unknown callback {cs}={changeset[cs]}')
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    # armed_status:0 arm_up_state:1 alarm_state:0 alarm_memory:None is_exit:False timer1:0 timer2:0 cs={'name': 'Home'}
    # {'armed_status': '0', 'arm_up_state': '1', 'alarm_state': '0'}
    def set_drivers(self,force=False):
        LOGGER.info(f'{self.lpfx} Area:{self.elk.index} {self.elk.name}')
        self.set_alarm_state(force=force)
        self.set_armed_status(force=force)
        self.set_arm_up_state(force=force)
        self.set_chime_mode(force=force)
        self.set_poll_voltages(force=force)
        self.set_entry_exit_trigger(force=force)
        self.set_alarm_memory(force=force)
        self.set_driver('GV3',self.zones_violated,force=force)
        self.set_driver('GV4',self.zones_bypassed,force=force)

    def set_alarm_memory(self, val=None, force=False):
        if val is None:
            val = self.elk.alarm_memory
        if val:
            LOGGER.info(f'{self.lpfx} Alarm memory is set; disarm again to clear it before arming')
        else:
            LOGGER.debug(f'{self.lpfx} Alarm memory is clear')

    # This is called by Keypad or callback
    def set_user(self, val, force=False, reportCmd=True):
        LOGGER.info(f'{self.lpfx} val={val}')
        self.set_driver('GV6',val,force=force)

    # This is only called by Keypad's
    def set_keypad(self, val, force=False, reportCmd=True):
        LOGGER.info(f'{self.lpfx} val={val}')
        self.set_driver('GV7',val,force=force)

    # This is only called by Zones's when it goes violated
    # This is passed the elkm1_lib zone number, so we add 1 for our zone numbers
    def set_last_violated_zone(self, val, force=False, reportCmd=True):
        LOGGER.info(f'{self.lpfx} val={val} EntryExitTrigger={self.entry_exit_trigger}')
        val = int(val)
        self.set_driver('GV8',val+1,force=force)
        # ELK only sends a violated zone for entry/exit zones when it
        # starts the timer, but this option sets it as triggered
        # if entry_exit_trigger is enabled.
        if self.entry_exit_trigger:
            LOGGER.debug(f'{self.lpfx} alarm_state={self.elk.alarm_state} zone.definition={self.controller.elk.zones[val].definition} armed_status={self.elk.armed_status}')
            # Say nothing for 'Non Alarm'
            if self.controller.elk.zones[val].definition != ZoneType.NON_ALARM:
                # Mode Stay, Away, Night, or Vacation?
                if self.elk.armed_status == ArmedStatus.ARMED_AWAY or self.elk.armed_status == ArmedStatus.ARMED_STAY or self.elk.armed_status == ArmedStatus.ARMED_STAY_INSTANT or self.elk.armed_status == ArmedStatus.ARMED_TO_NIGHT_INSTANT or self.elk.armed_status == ArmedStatus.ARMED_TO_VACATION:
                    # Send for Entry/Exit Delay
                    if self.controller.elk.zones[val].definition == ZoneType.BURGLAR_ENTRY_EXIT_1 or self.controller.elk.zones[val].definition == ZoneType.BURGLAR_ENTRY_EXIT_2: 
                        self.set_last_triggered_zone(val)
                # Night mode?
                elif self.elk.armed_status == ArmedStatus.ARMED_TO_NIGHT:
                    # Send for Interior Night Delay
                    if self.controller.elk.zones[val].definition == ZoneType.BURGLAR_INTERIOR_NIGHT or self.controller.elk.zones[val].definition == ZoneType.BURGLAR_INTERIOR_NIGHT_DELAY:
                        self.set_last_triggered_zone(val)

    # This is only called by Zone's when it triggers an alarm
    # This is passed the elkm1_lib zone number, so we add 1 for our zone numbers
    def set_last_triggered_zone(self,val,force=False):
        LOGGER.info(f'{self.lpfx} val={val}')
        self.set_driver('GV9',val+1,force=force)

    def set_zone_logical_status(self, zn, st, force=False):
        LOGGER.info(f'{self.lpfx} zn={zn} st={st}')
        self.zones_logical_status[zn] = st.value
        self.zones_bypassed = 0
        self.zones_violated = 0
        for val in self.zones_logical_status:
            LOGGER.info(f'{self.lpfx} val={val}')
            if val is not None:
                if val == BYPASSED:
                    self.zones_bypassed += 1
                elif val == VIOLATED:
                    self.zones_violated += 1
        LOGGER.info(f'{self.lpfx} zones_violated={self.zones_violated} zones_bypassed={self.zones_bypassed}')
        self.set_driver('GV3',self.zones_violated,force=force)
        self.set_driver('GV4',self.zones_bypassed,force=force)

    def set_alarm_state(self,val=None,force=False):
        LOGGER.info(f'{self.lpfx} {val}')
        # Send DON for Violated?
        #if val == 2:
        #    self.reportCmd("DON",2)
        #else:
        #    self.reportCmd("DOF",2)
        self.set_driver('ST', val, restore=False, default=self.elk.alarm_state, force=force)

    def set_armed_status(self,val=None,force=False):
        LOGGER.info(f'{self.lpfx} {val}')
        self.set_driver('GV0',val,restore=False,default=self.elk.armed_status,force=force)

    def set_arm_up_state(self,val=None,force=False):
        LOGGER.info(f'{self.lpfx} {val}')
        self.set_driver('GV1', val, restore=False,default=self.elk.arm_up_state,force=force)

    def set_chime_mode(self,val=None,force=False):
        LOGGER.info(f'{self.lpfx} {val} elk.chime_mode={self.elk.chime_mode}')
        if val is None and self.elk.chime_mode is None:
            LOGGER.warning(f'{self.lpfx} setting chime mode {val} and elk.chime_mode={self.elk.chime_mode}')
        try:
            self.set_driver('GV2', val, restore=False,default=self.elk.chime_mode[1],force=force)
            if (self.requested_chime_mode is not None):
                if (int(self.get_driver('GV2')) == int(self.requested_chime_mode)):
                    self.requested_chime_mode = None
                else:
                    # Press the button again, but give it a sec
                    time.sleep(1)
                    self._keypad_nodes[0].press_key_chime()
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    def get_chime_mode(self):
        return self.get_driver('GV2')

    def set_poll_voltages(self,val=None, force=False):
        LOGGER.info(f'{self.lpfx} {val}')
        self.set_driver('GV5', val, default=0, force=force)
        self.poll_voltages = False if self.get_driver('GV5') == 0 else True

    def set_entry_exit_trigger(self,val=None, force=False):
        LOGGER.info(f'{self.lpfx} {val}')
        val = self.set_driver('GV10', val, default=1)
        self.entry_exit_trigger = False if val == 0 else True

    def _armed_status_value(self):
        status = self.elk.armed_status
        if status is None:
            return None
        if hasattr(status, 'value'):
            return str(status.value)
        return str(status)

    def _is_disarmed(self):
        return self._armed_status_value() == ArmedStatus.DISARMED.value

    def _area_is_armed(self):
        if hasattr(self.elk, 'is_armed'):
            return bool(self.elk.is_armed())
        status = self._armed_status_value()
        return status is not None and status != ArmedStatus.DISARMED.value

    def _arm_level_from_command(self, val):
        # IoX sends 0-10. Force Arm to Stay is ELK level ':'.
        text = str(val).strip()
        if text == '10':
            text = ArmLevel.FORCE_ARM_TO_STAY_MODE.value
        return ArmLevel(text)

    def _wait_until_disarmed(self):
        deadline = time.time() + self._disarm_wait_sec
        while time.time() < deadline:
            if self._is_disarmed():
                return True
            time.sleep(self._disarm_poll_sec)
        return self._is_disarmed()

    def _wait_until_alarm_memory_clear(self):
        deadline = time.time() + self._disarm_wait_sec
        while time.time() < deadline:
            if not self.elk.alarm_memory:
                return True
            time.sleep(self._disarm_poll_sec)
        return not self.elk.alarm_memory

    def _disarm_for_rearm(self):
        code = self.controller.user_code
        LOGGER.info(f'{self.lpfx} Area is armed; disarming before the requested arm mode')
        self.elk.disarm(code)
        if not self._wait_until_disarmed():
            raise TimeoutError('Area did not disarm before the requested arm mode')
        if self.elk.alarm_memory:
            LOGGER.info(f'{self.lpfx} Alarm memory is set; sending the second disarm')
            self.elk.disarm(code)
            if not self._wait_until_alarm_memory_clear():
                raise TimeoutError('Alarm memory stayed set after the second disarm')

    def cmd_set_armed_status(self,command):
        if not self.elk_panel_ready_or_queue(command):
            return
        try:
            val = command.get('value')
            level = self._arm_level_from_command(val)
            current = self._armed_status_value()
            LOGGER.info(f'{self.lpfx} elk.arm({level.value},****) current={current}')
            # Modes 0-6 match Armed Status. Skip a no-op request.
            if current is not None and level.value == current:
                LOGGER.info(f'{self.lpfx} Already in armed status {current}')
                return
            # elkm1_lib Area.arm() returns without sending when the area is
            # already armed. The panel also ignores a mode change until
            # disarmed. Fixes #109.
            if self._area_is_armed() and level != ArmLevel.DISARM:
                self._disarm_for_rearm()
            self.elk.arm(level, self.controller.user_code)
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    def cmd_set_bypass(self,command):
        if not self.elk_panel_ready_or_queue(command):
            return
        try:
            val = command.get('value')
            LOGGER.info(f'{self.lpfx} Calling bypass...')
            self.elk.bypass(self.controller.user_code)
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    def cmd_clear_bypass(self,command):
        if not self.elk_panel_ready_or_queue(command):
            return
        try:
            val = command.get('value')
            LOGGER.info(f'{self.lpfx} Calling clear bypass...')
            self.elk.clear_bypass(self.controller.user_code)
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    def cmd_set_poll_voltages(self,command):
        try:
            val = command.get('value')
            LOGGER.info(f'{self.lpfx} {val}')
            self.set_poll_voltages(val)
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    def cmd_set_entry_exit_trigger(self,command):
        try:
            val = command.get('value')
            LOGGER.info(f'{self.lpfx} {val}')
            self.set_entry_exit_trigger(val)
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    #  command={'address': 'area_1', 'cmd': 'GV11', 'query': {'Beep.uom2': '0', 'OffTimer.uom56': '60', 'Content.uom145': 'program[0]: node[#]=node[#]'}}
    # Clear, 0=clear message, 1=clear message with * key, 2=Display until timeout
    #     def display_message(self, clear, beep, timeout, line1, line2)
    def cmd_display_message(self,command):
        if not self.elk_panel_ready_or_queue(command):
            return
        LOGGER.debug(f'command={command}')
        try:
            query = command.get('query')
            beep = query.get('Beep.uom2')
            beep = False if beep == "0" else True
            clear = query.get('Clear.uom25')
            clear = 2 if clear is None else int(clear)
            off_timer = query.get('OffTimer.uom56')
            off_timer = 0 if off_timer is None else int(off_timer)
            content = query.get('Content.uom145')
            LOGGER.debug(f'clear={clear} beep={beep} off_timer={off_timer} content={content}')
            if content is None:
                msg = 'No content sent in message?'
                LOGGER.error(msg)
                self.inc_error(msg)
                return
            lines = content.splitlines()
            if len(lines) < 1:
                msg = f"No lines in content '{content}'"
                LOGGER.error(msg)
                self.inc_error(msg)
            line1 = self.clean_dm(lines[0])
            if (len(lines) < 2):
                lines.append('')
                line2 = ''
            else:
                line2 = self.clean_dm(lines[1])
            LOGGER.info(f'display_message({clear}, {beep}, {off_timer}, "{line1}", "{line2}")')
            self.elk.display_message(
                clear, beep, off_timer, line1, line2
            )
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    def clean_dm(self,line):
        fixed = line.encode("ascii", "ignore").decode()
        if (line != fixed):
            LOGGER.warning(f"Removed non-ascii characters from '{line}' to '{fixed}'")
        return fixed

    def cmd_clear_message(self,command):
        if not self.elk_panel_ready_or_queue(command):
            return
        try:
            LOGGER.info(f'display_message(0, False, 0, "", "")')
            self.elk.display_message(
                0, False, 0, "", ""
            )
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    def cmd_set_chime_mode(self,command):
        if not self.elk_panel_ready_or_queue(command):
            return
        LOGGER.debug(f'command={command}')
        # command={'address': 'area_1', 'cmd': 'SET_CHIME_MODE', 'value': '3', 'uom': '25', 'query': {}}
        try:
            val = command.get('value')
            if (int(self.get_chime_mode()) == int(val)):
                LOGGER.warning(f'{self.lpfx} Already in chime_mode {val}')
                return
            self.requested_chime_mode = val
            # Just press the button, and callback will handle it from here.
            self._keypad_nodes[0].press_key_chime()
        except Exception as ex:
            LOGGER.error(f'{self.lpfx}',exc_info=True)
            self.inc_error(f"{self.lpfx} {ex}")

    "Hints See: https://github.com/UniversalDevicesInc/hints"
    hint = [1,2,3,4]
    drivers = [
        # status
        {'driver': 'ST',  'value': 0, 'uom': 25, "name": "Alarm Status"},
        {'driver': 'GV0',  'value': 0, 'uom': 25, "name": "Armed Status"},
        {'driver': 'GV1',  'value': 0, 'uom': 25, "name": "Arm Up State"},
        {'driver': 'GV2',  'value': 0, 'uom': 25, "name": "Chime Mode"},
        {'driver': 'GV3',  'value': 0, 'uom': 25, "name": "Zones Violated"},
        {'driver': 'GV4',  'value': 0, 'uom': 25, "name": "Zones Bypassed"},
        {'driver': 'GV5',  'value': 0, 'uom': 2, "name": "Poll Voltages"},
        {'driver': 'GV6',  'value': 0, 'uom': 25, "name": "Last User"},
        {'driver': 'GV7',  'value': 0, 'uom': 25, "name": "Last User Keyupad"},
        {'driver': 'GV8',  'value': 0, 'uom': 25, "name": "Last Violated Zone"},
        {'driver': 'GV9',  'value': 0, 'uom': 25, "name": "Last Triggered Zone"},
        {'driver': 'GV10',  'value': 1, 'uom': 2, "name": "Additional Trigger"},
    ]
    id = 'area'
    commands = {
            'SET_ARMED_STATUS': cmd_set_armed_status,
            'SET_POLL_VOLTAGES': cmd_set_poll_voltages,
            'SET_BYPASS': cmd_set_bypass,
            'CLEAR_BYPASS': cmd_clear_bypass,
            'SET_ENTRY_EXIT_TRIGGER': cmd_set_entry_exit_trigger,
            'CLEAR_MESSAGE': cmd_clear_message,
            'GV11': cmd_display_message,
            'SET_CHIME_MODE': cmd_set_chime_mode,
    }
