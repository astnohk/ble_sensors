import asyncio
import copy
import datetime
import logging
import threading

import bleak

from flask import Flask, jsonify

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

app = Flask(__name__)

current_datas = []
for i in range(2):
    current_datas.append({
        "temp-humid": {},
        "grid-eyes": {},
        "ssv32x32": {},
    })
current_data_idx = 0
current_data = current_datas[current_data_idx]
tmp = {
    "grid-eyes": {},
    "ssv32x32": {},
}

class BLEScanner:
    def __init__(self):
        self.current_data = {}

    async def update(self):
        try:
            devices = await bleak.BleakScanner.discover(
                return_adv=True,
            )
        except Exception as err:
            logger.error("Failed to scan devices.")
            logger.error(err)
            return
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        try:
            for device, advertise_data in devices.values():
                if 0xffff in advertise_data.manufacturer_data.keys():
                    bytes = advertise_data.manufacturer_data[0xffff]
                    #print(f"Received type == {bytes[0]}")
                    if int(bytes[0]) == 0xf4: # Temperature-Humidity
                        if len(bytes) != 5:
                            print(f"Incorrect data length {len(bytes)} of type 0xf4 (temperature-humidity sensor)")
                            continue
                        temperature = ((int(bytes[1]) << 8) | int(bytes[2])) / 4.0
                        humidity = ((int(bytes[3]) << 8) | int(bytes[4])) / 4.0
                        current_data["temp-humid"][device.address] = {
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
                            if device.address not in tmp["grid-eyes"].keys():
                                tmp["grid-eyes"][device.address] = {
                                    "timestamp": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                                    "name": device.name,
                                    "crc": int(bytes[7]),
                                    "shape": [4, 4],
                                    "thermal_data": [0 for _ in range(16)],
                                }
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
                                tmp["grid-eyes"][device.address]["thermal_data"][i] = int(bytes[4 + i])
                            current_data["grid-eyes"][device.address] = copy.deepcopy(tmp["grid-eyes"][device.address])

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
                            if device.address not in tmp["grid-eyes"].keys():
                                tmp["grid-eyes"][device.address] = {
                                    "timestamp": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                                    "name": device.name,
                                    "crc": int(bytes[7]),
                                    "shape": [8, 8],
                                    "thermal_data": [0 for _ in range(8 * 8)],
                                }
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
                                tmp["grid-eyes"][device.address]["thermal_data"][length * index + i] = int(bytes[4 + i])
                            current_data["grid-eyes"][device.address] = copy.deepcopy(tmp["grid-eyes"][device.address])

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
                            if device.address not in tmp["ssv32x32"].keys():
                                tmp["ssv32x32"][device.address] = {
                                    "timestamp": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                                    "name": device.name,
                                    "crc": int(bytes[7]),
                                    "shape": [32, 32],
                                    "thermal_data": [0 for _ in range(32 * 32)],
                                }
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
                                tmp["ssv32x32"][device.address]["thermal_data"][length * index + i] = int(bytes[4 + i])
                            current_data["ssv32x32"][device.address] = copy.deepcopy(tmp["ssv32x32"][device.address])

        except Exception as err:
            logger.error("Failed to read advertisement data.")
            logger.error(err)

async def update_sensors(scanner: BLEScanner):
    global current_data_idx
    global current_datas
    global current_data

    while True:
        # Scan all BLE advertisement
        await scanner.update()

        # Clear old data
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        ## Clear old temperature humidity data
        target_key = "temp-humid"
        ## Shift ping ponb buffer
        ### Copy new data to old buffer
        current_data_idx_next = (current_data_idx + 1) % 2
        current_datas[current_data_idx_next] = copy.deepcopy(current_datas[current_data_idx])
        ### Shift ping pong buffer
        current_data_idx = current_data_idx_next
        current_data = current_datas[current_data_idx]

        keys = current_data[target_key].keys()
        for key in keys:
            timestamp = datetime.datetime.fromisoformat(
                current_data[target_key][key]["timestamp"])
            dt = now - timestamp
            if dt.total_seconds() > 60 * 60 * 24:
                # Delete old non-updated data
                del current_data[target_key][key]
        ## Clear old Grid-EYE data
        target_key = "grid-eyes"
        keys = current_data[target_key].keys()
        for key in keys:
            timestamp = datetime.datetime.fromisoformat(
                current_data[target_key][key]["timestamp"])
            dt = now - timestamp
            if dt.total_seconds() > 60 * 60 * 24:
                # Delete old non-updated data
                del current_data[target_key][key]
        # Wait until next update
        await asyncio.sleep(0.5)

def start_ble_receiver(scanner: BLEScanner):
    asyncio.run(update_sensors(scanner))

@app.route("/")
def root():
    return "sensor."

@app.route("/api/get-temp-humid")
def temp_humid():
    tmp = copy.deepcopy(current_data["temp-humid"])
    return jsonify(tmp)

@app.route("/api/get-grid-eyes")
def grid_eyes():
    tmp = copy.deepcopy(current_data["grid-eyes"])
    return jsonify(tmp)

@app.route("/api/get-ssv32x32")
def ssv32x32():
    tmp = copy.deepcopy(current_data["ssv32x32"])
    return jsonify(tmp)

# Scanner threads
scanner = BLEScanner()
bleth = threading.Thread(
    target=start_ble_receiver,
    args=(scanner,),
    daemon=True,
)
bleth.start()

if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=False)
