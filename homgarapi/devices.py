import re
from typing import List

STATS_VALUE_REGEX = re.compile(r'^(\d+)\((\d+)/(\d+)/(\d+)\)')


def _parse_stats_value(s):
    if match := STATS_VALUE_REGEX.fullmatch(s):
        return int(match.group(1)), int(match.group(2)), int(match.group(3)), int(match.group(4))
    else:
        return None, None, None, None


def _temp_to_mk(f):
    return round(1000 * ((int(f) * .1 - 32) * 5 / 9 + 273.15))


class HomgarHome:
    """
    Represents a home in Homgar.
    A home can have a number of hubs, each of which can contain sensors/controllers (subdevices).
    """
    def __init__(self, hid, name):
        self.hid = hid
        self.name = name


class HomgarDevice:
    """
    Base class for Homgar devices; both hubs and subdevices.
    Each device has a model (name and code), name, some identifiers and may have alerts.
    """

    FRIENDLY_DESC = "Unknown HomGar device"

    def __init__(self, model, model_code, name, did, mid, alerts, **kwargs):
        self.model = model
        self.model_code = model_code
        self.name = name
        self.did = did  # the unique device identifier of this device itself
        self.mid = mid  # the unique identifier of the sensor network
        self.alerts = alerts

        self.address = None
        self.rf_rssi = None

    def __str__(self):
        return f"{self.FRIENDLY_DESC} \"{self.name}\" (DID {self.did})"

    def get_device_status_ids(self) -> List[str]:
        """
        The response for /app/device/getDeviceStatus contains a subDeviceStatus for each of the subdevices.
        This function returns which IDs in the subDeviceStatus apply to this device.
        Usually this is just Dxx where xx is the device address, but the hub has some additional special keys.
        set_device_status() will be called on this object for all subDeviceStatus entries matching any of the
        return IDs.
        :return: The subDeviceStatus this device should listen to.
        """
        return []

    def set_device_status(self, api_obj: dict) -> None:
        """
        Called after a call to /app/device/getDeviceStatus with an entry from $.data.subDeviceStatus
        that matches one of the IDs returned by get_device_status_ids().
        Should update the device status with the contents of the given API response.
        :param api_obj: The $.data.subDeviceStatus API response that should be used to update this device's status
        """
        if api_obj['id'] == f"D{self.address:02d}":
            self._parse_status_d_value(api_obj['value'])

    def _parse_status_d_value(self, val: str) -> None:
        """
        Parses a $.data.subDeviceStatus[x].value field for an entry with ID 'Dxx' where xx is the device address.
        These fields consist of a common part and a device-specific part separated by a ';'.
        If no semicolon is found, treat the entire value as device-specific data.
        This call should update the device status.
        :param val: Value of the $.data.subDeviceStatus[x].value field to apply
        """
        if ';' in val:
            general_str, specific_str = val.split(';', 1)
            self._parse_general_status_d_value(general_str)
            self._parse_device_specific_status_d_value(specific_str)
        else:
            print(f"DEBUG: No semicolon found in status value '{val}' for device {self.did}, treating as device-specific data")
            self._parse_device_specific_status_d_value(val)

    def _parse_general_status_d_value(self, s: str):
        """
        Parses the part of a $.data.subDeviceStatus[x].value field before the ';' character,
        which has the same format for all subdevices. It has three ','-separated fields. The first and last fields
        are always '1' in my case, I presume it's to do with battery state / connection state.
        The second field is the RSSI in dBm.
        :param s: The value to parse and apply
        """
        unknown_1, rf_rssi, unknown_2 = s.split(',')
        self.rf_rssi = int(rf_rssi)

    def _parse_device_specific_status_d_value(self, s: str):
        """
        Parses the part of a $.data.subDeviceStatus[x].value field after the ';' character,
        which is in a device-specific format.
        Should update the device state.
        :param s: The value to parse and apply
        """
        raise NotImplementedError()


class HomgarHubDevice(HomgarDevice):
    """
    A hub acts as a gateway for sensors and actuators (subdevices).
    A home contains an arbitrary number of hubs, each of which contains an arbitrary number of subdevices.
    """
    def __init__(self, subdevices, **kwargs):
        super().__init__(**kwargs)
        self.address = 1
        self.subdevices = subdevices

    def __str__(self):
        return f"{super().__str__()} with {len(self.subdevices)} subdevices"

    def _parse_device_specific_status_d_value(self, s):
        pass


class HomgarSubDevice(HomgarDevice):
    """
    A subdevice is a device that is associated with a hub.
    It can be a sensor or an actuator.
    """
    def __init__(self, address, port_number, **kwargs):
        super().__init__(**kwargs)
        self.address = address  # device address within the sensor network
        self.port_number = port_number  # the number of ports on the device, e.g. 2 for the 2-zone water timer

    def __str__(self):
        return f"{super().__str__()} at address {self.address}"

    def get_device_status_ids(self):
        return [f"D{self.address:02d}"]

    def _parse_device_specific_status_d_value(self, s):
        pass


class RainPointDisplayHub(HomgarHubDevice):
    MODEL_CODES = [264]
    FRIENDLY_DESC = "Irrigation Display Hub"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.wifi_rssi = None
        self.battery_state = None
        self.connected = None

        self.temp_mk_current = None
        self.temp_mk_daily_max = None
        self.temp_mk_daily_min = None
        self.temp_trend = None
        self.hum_current = None
        self.hum_daily_max = None
        self.hum_daily_min = None
        self.hum_trend = None
        self.press_pa_current = None
        self.press_pa_daily_max = None
        self.press_pa_daily_min = None
        self.press_trend = None

    def get_device_status_ids(self):
        return ["connected", "state", "D01"]

    def set_device_status(self, api_obj):
        dev_id = api_obj['id']
        val = api_obj['value']
        if dev_id == "state":
            self.battery_state, self.wifi_rssi = [int(s) for s in val.split(',')]
        elif dev_id == "connected":
            self.connected = int(val) == 1
        else:
            super().set_device_status(api_obj)

    def _parse_device_specific_status_d_value(self, s):
        """
        Observed example value:
        781(781/723/1),52(64/50/1),P=10213(10222/10205/1),

        Deduced meaning:
        temp[.1F](day-max/day-min/trend?),humidity[%](day-max/day-min/trend?),P=pressure[Pa](day-max/day-min/trend?),
        """
        temp_str, hum_str, press_str, *_ = s.split(',')
        self.temp_mk_current, self.temp_mk_daily_max, self.temp_mk_daily_min, self.temp_trend = [_temp_to_mk(v) for v in _parse_stats_value(temp_str)]
        self.hum_current, self.hum_daily_max, self.hum_daily_min, self.hum_trend = _parse_stats_value(hum_str)
        self.press_pa_current, self.press_pa_daily_max, self.press_pa_daily_min, self.press_trend = _parse_stats_value(press_str[2:])

    def __str__(self):
        s = super().__str__()
        if self.temp_mk_current:
            s += f": {self.temp_mk_current*1e-3:.1f}K / {self.hum_current}% / {self.press_pa_current}Pa"
        return s


class RainPointSoilMoistureSensor(HomgarSubDevice):
    MODEL_CODES = [72]
    FRIENDLY_DESC = "Soil Moisture Sensor"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.temp_mk_current = None
        self.moist_percent_current = None
        self.light_lux_current = None
    
    @property
    def temp_fahrenheit(self):
        """Temperature in Fahrenheit"""
        if self.temp_mk_current:
            temp_celsius = self.temp_mk_current * 1e-3 - 273.15
            return temp_celsius * 9/5 + 32
        return None

    def _parse_device_specific_status_d_value(self, s):
        """
        Observed example values:
        - Standard format: 766,52,G=31351 (temp[.1F],soil-moisture[%],G=light[.1lux])
        - Hex format: 10#E1F100DC0185E1028800C6540000 
        """
        if s.startswith('10#'):
            # Handle hexadecimal format
            hex_data = s[3:]  # Remove '10#' prefix
            try:
                b = bytes.fromhex(hex_data)
                # Based on observations, fields appear to be:
                # - temp_tenths_f: uint16 little-endian at bytes[6:8]
                # - moist_percent: uint8 at byte[4]
                # - light_tenths_lux: uint16 little-endian at bytes[8:10]
                temp_tenths_f = int.from_bytes(b[6:8], byteorder='little', signed=False)
                moist_percent = b[4]
                light_tenths_lux = int.from_bytes(b[8:10], byteorder='little', signed=False)

                # Convert values to API representation
                self.temp_mk_current = _temp_to_mk(str(temp_tenths_f))
                self.moist_percent_current = int(moist_percent)
                self.light_lux_current = light_tenths_lux * 0.1

                print(
                    "DEBUG: Format hex pour capteur sol:",
                    f"{s}",
                    "| Octets:", ' '.join(f"{x:02x}" for x in b),
                    "| temp_tenths_f=", temp_tenths_f,
                    "moist_percent=", moist_percent,
                    "light_tenths_lux=", light_tenths_lux,
                )
            except Exception as e:
                print(f"DEBUG: Erreur parsing hex capteur sol '{s}': {e}")
                self.temp_mk_current = None
                self.moist_percent_current = None
                self.light_lux_current = None
            return  # Exit early to avoid executing the comma-separated parsing code
            
        # Handle standard comma-separated format
        try:
            temp_str, moist_str, light_str = s.split(',')
            self.temp_mk_current = _temp_to_mk(temp_str)
            self.moist_percent_current = int(moist_str)
            self.light_lux_current = int(light_str[2:]) * .1
        except ValueError as e:
            print(f"DEBUG: Failed to parse soil moisture sensor data '{s}': {str(e)}")
            self.temp_mk_current = None
            self.moist_percent_current = None
            self.light_lux_current = None

    def __str__(self):
        s = super().__str__()
        if self.temp_mk_current:
            # Convert from millikelvins to Fahrenheit: K -> C -> F
            temp_celsius = self.temp_mk_current*1e-3-273.15
            temp_fahrenheit = temp_celsius * 9/5 + 32
            s += f": {temp_fahrenheit:.1f}°F / {self.moist_percent_current}% / {self.light_lux_current:.1f}lx"
        return s


class RainPointRainSensor(HomgarSubDevice):
    MODEL_CODES = [87]
    FRIENDLY_DESC = "High Precision Rain Sensor"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.rainfall_mm_total = None
        self.rainfall_mm_hour = None
        self.rainfall_mm_daily = None
        self.rainfall_mm_total = None

    def _parse_device_specific_status_d_value(self, s):
        """
        Observed example value:
        R=270(0/0/270)

        Deduced meaning:
        R=total?[.1mm](hour?[.1mm]/24hours?[.1mm]/7days?[.1mm])
        """
        self.rainfall_mm_total, self.rainfall_mm_hour, self.rainfall_mm_daily, self.rainfall_mm_7days = [.1*v for v in _parse_stats_value(s[2:])]

    def __str__(self):
        s = super().__str__()
        if self.rainfall_mm_total:
            s += f": {self.rainfall_mm_total}mm total / {self.rainfall_mm_hour}mm 1h / {self.rainfall_mm_daily}mm 24h / {self.rainfall_mm_7days}mm 7days"
        return s


class RainPointAirSensor(HomgarSubDevice):
    MODEL_CODES = [262]
    FRIENDLY_DESC = "Outdoor Air Humidity Sensor"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.temp_mk_current = None
        self.temp_mk_daily_max = None
        self.temp_mk_daily_min = None
        self.temp_trend = None
        self.hum_current = None
        self.hum_daily_max = None
        self.hum_daily_min = None
        self.hum_trend = None

    def _parse_device_specific_status_d_value(self, s):
        """
        Observed example value:
        755(1020/588/1),54(91/24/1),

        Deduced meaning:
        temp[.1F](day-max/day-min/trend?),humidity[%](day-max/day-min/trend?)
        """
        temp_str, hum_str, *_ = s.split(',')
        self.temp_mk_current, self.temp_mk_daily_max, self.temp_mk_daily_min, self.temp_trend = [_temp_to_mk(v) for v in _parse_stats_value(temp_str)]
        self.hum_current, self.hum_daily_max, self.hum_daily_min, self.hum_trend = _parse_stats_value(hum_str)

    def __str__(self):
        s = super().__str__()
        if self.temp_mk_current:
            s += f": {self.temp_mk_current*1e-3-273.15:.1f}°C / {self.hum_current}%"
        return s


class RainPoint1ZoneTimer(HomgarSubDevice):
    MODEL_CODES = [263]  # Code inféré pour le timer 1-zone HTV113FRF
    FRIENDLY_DESC = "1-Zone Water Timer"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.zone_status = None
        self.last_watering_duration = None
        self.battery_level = None

    def _parse_device_specific_status_d_value(self, s):
        """
        Parse hexadecimal data from 1-zone timer.
        Example value: 10#E1BD00DC01D80020B700000000AD00009F07000000
        Format appears to be: 10#<hex data>
        """
        if s.startswith('10#'):
            hex_data = s[3:]  # Remove '10#' prefix
            print(f"DEBUG 1-Zone Timer (HTV113FRF) données spécifiques: {s}")
            # TODO: Implement proper hex parsing when format is understood
            # For now, we acknowledge the data format but don't parse it
        else:
            print(f"DEBUG 1-Zone Timer unexpected format: {s}")


class RainPoint2ZoneTimer(HomgarSubDevice):
    MODEL_CODES = [261]
    FRIENDLY_DESC = "2-Zone Water Timer"

    def _parse_device_specific_status_d_value(self, s):
        """
        TODO deduce meaning of these fields.
        Observed example value:
        0,9,0,0,0,0|0,1291,0,0,0,0

        What we know so far:
        left/right zone separated by '|' character
        fields for each zone: ?,last-usage[.1l],?,?,?,?
        """
        pass


MODEL_CODE_MAPPING = {
    code: clazz
    for clazz in (
        RainPointDisplayHub,
        RainPointSoilMoistureSensor,
        RainPointRainSensor,
        RainPointAirSensor,
        RainPoint1ZoneTimer,
        RainPoint2ZoneTimer
    ) for code in clazz.MODEL_CODES
}
