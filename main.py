from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.websockets import WebSocket
from fastapi.templating import Jinja2Templates
from homgarapi import HomgarApi
import yaml
import asyncio
import os
import dotenv

dotenv.load_dotenv()


base_url = os.getenv("BASE_URL")
port = os.getenv("PORT")
prod = os.getenv("PROD")

templates = Jinja2Templates(directory="templates")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# CSP: autoriser explicitement les connexions WebSocket en prod
@app.middleware("http")
async def csp_middleware(request: Request, call_next):
    response = await call_next(request)
    # Autorise par défaut 'self' et schémas ws/wss, plus un endpoint explicite si défini
    ws_host = os.getenv("BASE_URL")  # ex: 78.138.58.186
    ws_port = os.getenv("PORT")  # ex: 9000
    explicit_ws = f" wss://{ws_host}:{ws_port}" if ws_host and ws_port else ""
    csp = (
        "default-src 'self' https: http: data: blob 'unsafe-inline'; "
        f"connect-src 'self' https: wss: ws:{explicit_ws}; "
        "img-src 'self' data: blob; "
        "style-src 'self' 'unsafe-inline' https:; "
        "script-src 'self' 'unsafe-inline' https:"
    )
    response.headers["Content-Security-Policy"] = csp
    return response


with open("config.yml", "r") as file:
    config = yaml.safe_load(file)

api = HomgarApi()


api.ensure_logged_in(config["email"], config["password"])


def get_sensor_data():

    data = api.get_homes()

    devices = api.get_devices_for_hid(data[1].hid)

    json_data = []

    for device in devices:
        # print("device: ", device)
        # print("model: ", device.model)
        # print("name: ", device.name)
        # print("subdevices: ", device.subdevices)

        api.get_device_status(device)

        # print("--------------------------------")

        for sensor in device.subdevices:
            sensor_data = {}
            # print("name: ", sensor.name)
            # print("did: ", sensor.did)
            # print("Type de capteur:", sensor.FRIENDLY_DESC)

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

            # print("--------------------------------")

    return json_data


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    while True:
        print("Sending data to websocket")
        await websocket.send_json(get_sensor_data())
        await asyncio.sleep(1)


@app.get("/")
async def root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "base_url": base_url, "port": port, "prod": prod})