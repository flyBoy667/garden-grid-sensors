from fastapi import FastAPI
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.websockets import WebSocket
from homgarapi import HomgarApi
import yaml
import asyncio


app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


with open("config.yml", "r") as file:
    config = yaml.safe_load(file)

api = HomgarApi()


api.ensure_logged_in(config["email"], config["password"])

data = api.get_homes()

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
        sensor_data = {}
        print("name: ", sensor.name)
        print("did: ", sensor.did)
        print("Type de capteur:", sensor.FRIENDLY_DESC)

        if hasattr(sensor, "moist_percent_current"):
            sensor_data["moist_percent_current"] = sensor.moist_percent_current
        if hasattr(sensor, "temp_fahrenheit") and sensor.temp_fahrenheit:
            sensor_data["temp_fahrenheit"] = sensor.temp_fahrenheit
        if hasattr(sensor, "press_pa_current"):
            sensor_data["press_pa_current"] = sensor.press_pa_current
        if hasattr(sensor, "light_lux_current"):
            sensor_data["light_lux_current"] = sensor.light_lux_current
        if hasattr(sensor, "rf_rssi"):
            sensor_data["rf_rssi"] = sensor.rf_rssi

        json_data.append(sensor_data)

        print("--------------------------------")

print(json_data)


@app.get("/", response_class=HTMLResponse)
async def index():
    return """
<!DOCTYPE html>
<html>
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>Garden Grid Sensors - WebSocket Test</title>
  <style>
    body { font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:#111; color:#eee; margin:0; padding:24px; }
    h1 { font-size:20px; margin:0 0 12px; }
    .status { margin: 8px 0 16px; }
    pre { background:#000; color:#0f0; padding:12px; border-radius:8px; white-space:pre-wrap; word-break:break-word; }
    .pill { display:inline-block; padding:4px 8px; border-radius:999px; font-size:12px; }
    .ok { background:#063; }
    .err { background:#600; }
  </style>
  <script>
    let socket;
    function connect() {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws';
      const url = proto + '://' + location.host + '/ws';
      const statusEl = document.getElementById('status');
      const logEl = document.getElementById('log');

      log('Connecting to ' + url + ' ...');
      socket = new WebSocket(url);

      socket.onopen = () => {
        statusEl.textContent = 'Connecté';
        statusEl.className = 'pill ok';
        log('WebSocket ouvert');
      };

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          log(JSON.stringify(data, null, 2));
        } catch (e) {
          log(event.data);
        }
      };

      socket.onclose = (ev) => {
        statusEl.textContent = 'Déconnecté';
        statusEl.className = 'pill err';
        log('Fermé (' + ev.code + '), reconnexion dans 2s ...');
        setTimeout(connect, 2000);
      };

      socket.onerror = (err) => {
        log('Erreur: ' + err);
      };

      function log(msg) {
        const t = new Date().toLocaleTimeString();
        logEl.textContent = '[' + t + '] ' + msg + '\n' + logEl.textContent;
      }
    }

    window.addEventListener('load', connect);
  </script>
</head>
<body>
  <h1>WebSocket – Garden Grid Sensors</h1>
  <div class=\"status\">
    État: <span id=\"status\" class=\"pill err\">Déconnecté</span>
  </div>
  <pre id=\"log\">En attente de messages ...\n</pre>
</body>
</html>
"""

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    while True:
        print("Sending data to websocket")
        await websocket.send_json(json_data)
        await asyncio.sleep(1)
