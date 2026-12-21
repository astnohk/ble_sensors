# Sensors sending data via BLE

## grid-eye

Grid-EYE with SparkFun Pro nRF52840 Mini.


## Install

Clone this repository.

```
$ git clone https://github.com/astnohk/ble_sensors.git
$ cd ble_sensors
```

Create new venv under the repository.

```
$ python3 -m venv venv
$ source venv/bin/activate
```

Install dependencies

```
$ python3 -m pip install .
```

### Setup BlueZ

You may failed to use passive scanner if your environments doesn't meet conditions as below:

* BlueZ>=5.56 (you can check the version by running `bluetoothctl -v`
* Linux kernel>=5.10 (you can check the version by the command `uname -r`

And also you need to enable BlueZ experimental features.
Change `/etc/bluetooth/main.conf` as below:

```main.conf
Experimental = true
```

