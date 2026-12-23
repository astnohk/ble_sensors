import asyncio
import copy
import datetime
from functools import partial
import logging
import threading

import bleak
from bleak.args.bluez import BlueZScannerArgs, OrPattern
from bleak.assigned_numbers import AdvertisementDataType

from flask import Flask, jsonify

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

app = Flask(__name__)

current_data_lock = threading.Lock()
current_data = {
    "temp-humid": {},
    "grid-eyes": {},
    "ssv32x32": {},
}
tmp_data = {
    "grid-eyes": {},
    "ssv32x32": {},
}

class BLEScanner:
    def __init__(self, buf, lock, tmp):
        self.buf = buf
        self.lock = lock
        self.tmp = tmp

    def on_advertisement(
        self,
        device,
        advertise_data,
    ):
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        try:
            if 0xffff in advertise_data.manufacturer_data.keys():
                bytes = advertise_data.manufacturer_data[0xffff]
                #print(f"Received type == {bytes[0]}")
                if int(bytes[0]) == 0xf4: # Temperature-Humidity
                    if len(bytes) != 5:
                        print(f"Incorrect data length {len(bytes)} of type 0xf4 (temperature-humidity sensor)")
                        return
                    temperature = ((int(bytes[1]) << 8) | int(bytes[2])) / 4.0
                    humidity = ((int(bytes[3]) << 8) | int(bytes[4])) / 4.0
                    with self.lock:
                        self.buf["temp-humid"][device.address] = {
                            "name": device.name,
                            "timestamp": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                            "temperature": temperature,
                            "humidity": humidity,
                        }
                elif int(bytes[0]) == 0xfd: # Grid-EYE with 4x4 values
                    if int(bytes[1]) == 0x00: ## Header
                        ## Header of sequential data sending
                        ## data format:
                        ##   0 0xfe - predefined key
                        ##   1 0x00: type (header)
                        ##   2 packet_length
                        ##   3 'C'
                        ##   4 'R'
                        ##   5 'C'
                        ##   6 0x00 - space
                        ##   7 crc8
                        ##
                        packet_length = int(bytes[2])
                        if device.address not in self.tmp["grid-eyes"].keys():
                            self.tmp["grid-eyes"][device.address] = {
                                "name": device.name,
                                "crc": int(bytes[7]),
                                "shape": [4, 4],
                                "thermal_data": [0 for _ in range(16)],
                            }
                        # Always update timestamp
                        self.tmp["grid-eyes"][device.address]["timestamp"] = now.isoformat(timespec="milliseconds").replace("+00:00", "Z")
                    elif int(bytes[1]) == 0x10: # Sequence data
                        ## Data sequences
                        ## data format:
                        ##   0 0xfe - predefined key
                        ##   1 0x10 - type (data)
                        ##   2 index
                        ##   3 length
                        ##   4 val[0]
                        ##   ......
                        ##   19 val[15]
                        ##
                        index = int(bytes[2])
                        length = int(bytes[3])
                        for i in range(length):
                            self.tmp["grid-eyes"][device.address]["thermal_data"][i] = int(bytes[4 + i])
                        with self.lock:
                            self.buf["grid-eyes"][device.address] = copy.deepcopy(self.tmp["grid-eyes"][device.address])

                elif int(bytes[0]) == 0xfe: # Grid-EYE with 8x8 values
                    if int(bytes[1]) == 0x00: ## Header
                        ## Header of sequential data sending
                        ## data format:
                        ##   0 0xfe - predefined key
                        ##   1 0x00: type (header)
                        ##   2 packet_length
                        ##   3 'C'
                        ##   4 'R'
                        ##   5 'C'
                        ##   6 0x00 - space
                        ##   7 crc8
                        ##
                        packet_length = int(bytes[2])
                        if device.address not in self.tmp["grid-eyes"].keys():
                            self.tmp["grid-eyes"][device.address] = {
                                "name": device.name,
                                "crc": int(bytes[7]),
                                "shape": [8, 8],
                                "thermal_data": [0 for _ in range(8 * 8)],
                            }
                        # Always update timestamp
                        self.tmp["grid-eyes"][device.address]["timestamp"] = now.isoformat(timespec="milliseconds").replace("+00:00", "Z")
                    elif bytes[1] == 0x10: # Sequence data
                        ## Data sequences
                        ## data format:
                        ##   0 0xfe - predefined key
                        ##   1 0x10 - type (data)
                        ##   2 index
                        ##   3 length
                        ##   4 val[0]
                        ##   ......
                        ##   19 val[15]
                        ##
                        index = int(bytes[2])
                        length = int(bytes[3])
                        for i in range(length):
                            self.tmp["grid-eyes"][device.address]["thermal_data"][length * index + i] = int(bytes[4 + i])
                        with self.lock:
                            self.buf["grid-eyes"][device.address] = copy.deepcopy(self.tmp["grid-eyes"][device.address])

                elif int(bytes[0]) == 0xfc: # SSV32x32 Thermal Camera
                    if int(bytes[1]) == 0x00: ## Header
                        ## Header of sequential data sending
                        ## data format:
                        ##   0 0xfc - predefined key
                        ##   1 0x00: type (header)
                        ##   2 packet_length
                        ##   3 'C'
                        ##   4 'R'
                        ##   5 'C'
                        ##   6 0x00 - space
                        ##   7 crc8
                        ##
                        packet_length = int(bytes[2])
                        if device.address not in self.tmp["ssv32x32"].keys():
                            self.tmp["ssv32x32"][device.address] = {
                                "name": device.name,
                                "crc": int(bytes[7]),
                                "shape": [32, 32],
                                "thermal_data": [0 for _ in range(32 * 32)],
                            }
                        # Always update timestamp
                        self.tmp["ssv32x32"][device.address]["timestamp"] = now.isoformat(timespec="milliseconds").replace("+00:00", "Z")
                    elif int(bytes[1]) == 0x10: # Sequence data
                        ## Data sequences
                        ## data format:
                        ##   0 0xfc - predefined key
                        ##   1 0x10 - type (data)
                        ##   2 index
                        ##   3 length
                        ##   4 val[0]
                        ##   ......
                        ##   19 val[15]
                        ##
                        index = int(bytes[2])
                        length = int(bytes[3])
                        for i in range(length):
                            self.tmp["ssv32x32"][device.address]["thermal_data"][length * index + i] = int(bytes[4 + i])
                        with self.lock:
                            self.buf["ssv32x32"][device.address] = copy.deepcopy(self.tmp["ssv32x32"][device.address])

        except Exception as err:
            logger.error("Failed to read advertisement data.")
            logger.error(err)

    async def update_sensors(self):
        async with bleak.BleakScanner(
            detection_callback=self.on_advertisement,
            scanning_mode="passive",
            bluez=BlueZScannerArgs(
                or_patterns=[
                    OrPattern(
                        0,
                        AdvertisementDataType.MANUFACTURER_SPECIFIC_DATA,
                        b"\xff\xff",
                    )
                ]
            ),
        ):
            while True:
                # Clear old data
                now = datetime.datetime.now(tz=datetime.timezone.utc)
                ## Clear old temperature humidity data
                target_key = "temp-humid"

                with self.lock:
                    keys = self.buf[target_key].keys()
                    for key in keys:
                        timestamp = datetime.datetime.fromisoformat(
                            self.buf[target_key][key]["timestamp"])
                        dt = now - timestamp
                        if dt.total_seconds() > 60 * 60 * 24:
                            # Delete old non-updated data
                            del self.buf[target_key][key]
                ## Clear old Grid-EYE data
                target_key = "grid-eyes"
                with self.lock:
                    keys = self.buf[target_key].keys()
                    for key in keys:
                        timestamp = datetime.datetime.fromisoformat(
                            self.buf[target_key][key]["timestamp"])
                        dt = now - timestamp
                        if dt.total_seconds() > 60 * 60 * 24:
                            # Delete old non-updated data
                            del self.buf[target_key][key]
                # Wait until next update
                await asyncio.sleep(1.0)

def start_ble_receiver(scanner: BLEScanner):
    asyncio.run(scanner.update_sensors())

@app.route("/")
def root():
    return "sensor."

@app.route("/api/get-temp-humid")
def temp_humid():
    with current_data_lock:
        tmp = copy.deepcopy(current_data["temp-humid"])
    return jsonify(tmp)

@app.route("/api/get-grid-eyes")
def grid_eyes():
    with current_data_lock:
        tmp = copy.deepcopy(current_data["grid-eyes"])
    return jsonify(tmp)

@app.route("/api/get-ssv32x32")
def ssv32x32():
    with current_data_lock:
        tmp = copy.deepcopy(current_data["ssv32x32"])
    return jsonify(tmp)

# Scanner threads
scanner = BLEScanner(current_data, current_data_lock, tmp_data)
bleth = threading.Thread(
    target=start_ble_receiver,
    args=(scanner,),
    daemon=True,
)
bleth.start()

if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=False)
