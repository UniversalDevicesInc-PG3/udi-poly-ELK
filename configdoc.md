
# To Configure the ELK Nodeserver

## Custom Configuration Parameters

- Set `temperature_unit` to F or C
- Set `host` to the host or ip address and port, e.g. 192.168.1.15:2101
- Set `user_code`, suggested to create a unique usercode for this NodeServer
- Set `areas` to the range of areas you would like to include
- Set `outputs` to the range of outputs to include
- Set `change_node_names` to true makes ELK the source of node names so if they are changed then ISY names will be changed to match.
- Set `light_method` to one of the following. IMPORTANT: If using ELKID or ELKNAME you must enable the "Allow ISY Access by PLugin" on the configuration page. After the plugin starts, IoX light changes are pushed live to the matching ELK lights, and a touchscreen change is written back to IoX. IoX **On** is 255. The ELK reports On as 1, dim levels as 2–98, and full-on as 99. The plugin maps those levels so On stays On and it does not keep resending the same command.
  - NONE
    - Use this if you have no need to control ISY lights with your ELK.
  - ELKALL
    - This creates an ISY Light node for every definded Light node on the ELk
    - If you change light_method from ELKALL to another method, the Light nodes will be removed
  - ELKID
    - This works by right-clicking on a node in the ISY and adding a note with "ELKID=n" where n is a unique integer
    - Then click on the "export" link provided below which will appear once your ELK is synced
      - Note: Depending on how many devices on your IoX it may take a while to process and generate the export file.
    - Once the file is downloaded, open ElkRP connect to your System, then right click on Automation -> Lighting and import the file.
    - After export, the ELK light follows later IoX on/off/level changes without restarting the plugin.
  - ELKNAME
    - This attempts to match the name of an ISY Node with the Name of an ELK Light node to control. The table on this page will show the matches.
    - After the match, the ELK light follows later IoX on/off/level changes without restarting the plugin. A touchscreen change updates the matched IoX node.
    - IMPORTANT: The Elk limits the light name to 15 characters. So the plugin will first check for an exact match of name or address and if not found then it will look for partial matches.  This means if you have a light called "My Long Light Name 1" and "My Long Light Name 2" you will only be able to create an ELK light name of "My Long Light " so it won't find an exact match, then it will relook and match one of the others.  But if you only have a light called "My Long Light Name" then it will always work as expected.
    - Instead of using the device name, you can also put in the IoX device address in the Elk.

Note that if you remove an Area, it will not be removed from the ISY or Polyglot.  This is intentional just in case it's an accident and your scenes or programs reference the nodes.

### Unknown message AT

The ELK sends an Alarm Reporting Test (`AT`) about every 15 minutes as a keepalive to the M1XEP. The plugin ignores that message. It does not set **ELK M1EXP Status** to Unknown and does not add a Polyglot notice.

### Alarm memory

After an alarm, the first **Disarm** silences the alarm. The ELK keeps alarm memory until a second **Disarm**. The area will not arm again until that second disarm. This matches the keypad.

### Set Armed Status while armed

The ELK ignores an arm command while the area is already armed. **Set Armed Status** therefore disarms first, waits until **Armed Status** is Disarmed, then arms the requested mode. If alarm memory is set, the plugin sends the second disarm before that arm. The area is briefly disarmed during the change. Requesting the mode the area is already in does nothing.

### Zone Voltage

The ELK does not push zone voltage changes. Enable **Poll Voltages** on the area and **Poll Voltage** on each zone to update **Voltage** on short poll, or query a zone from a program. A zone **Query** waits for the panel reply and reports that **Voltage** once, including when the value is unchanged. After a plugin restart, **Voltage** stays at the last IoX value until the first panel reply; it is not published as 0 V. If the panel does not answer, IoX keeps the last **Voltage**.

You can go to the Nodes Page in the Polyglot UI and delete leftover nodes from changing ranges or light_method using the X to the right of the node.

### Ranges
A range can be comma seperated to include just those numbers, or seperated with a dash to include numbers in between.  For example 1-3,5,7-8 will be 1,2,3,5,7,8
All ranges start at one just like the numbering the Elk uses.





