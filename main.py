from homgarapi import HomgarApi
import yaml

with open("config.yml", "r") as file:
    config = yaml.safe_load(file)

api = HomgarApi()


api.ensure_logged_in(config["email"], config["password"])

data = api.get_homes()
print(data)
print(data[0].hid)
print(data[0].name)


devices = api.get_devices_for_hid(data[1].hid)

json_data = []

for device in devices:
    print("device: ", device)
    print("model: ", device.model)
    print("name: ", device.name)
    print("subdevices: ", device.subdevices)
    api.get_device_status(device)

    print("--------------------------------")

    for sensor in device.subdevices:
        print("name: ", sensor.name)
        print("did: ", sensor.did)
        print("Type de capteur:", sensor.FRIENDLY_DESC)

        if hasattr(sensor, "moist_percent_current"):
            print("moist_percent_current: ", sensor.moist_percent_current)
        if hasattr(sensor, "temp_fahrenheit") and sensor.temp_fahrenheit:
            print(f"Température: {sensor.temp_fahrenheit:.1f}°F")
        if hasattr(sensor, "press_pa_current"):
            print("press_pa_current: ", sensor.press_pa_current)
        if hasattr(sensor, "light_lux_current"):
            print("light_lux_current: ", sensor.light_lux_current)
        if hasattr(sensor, "rf_rssi"):
            print("Signal RF (RSSI): ", sensor.rf_rssi)

        print("--------------------------------")