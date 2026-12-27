# Environmental Monitoring

A small sensor station on a Mega 2560 board. About every five seconds it reads temperature, humidity and light, shows them on a 16x2 display and sends a row with the time over USB. A Python script on the computer saves the rows to a text file.

![The station running on a breadboard](station.jpg)

## Files

- `env/env.ino`: the sketch that runs on the board
- `arduino_data_logger.py`: the logger that runs on the computer
- `testtemp/testtemp.ino`: only reads the temperature and humidity sensor, to check the wiring first

## Wiring

| Part | Pins on the Mega |
| --- | --- |
| DHT11 temperature and humidity sensor | digital 2 |
| Photoresistor module | analog A0 |
| DS1307 clock module | SDA 20, SCL 21 |
| 16x2 LCD | RS 8, E 9, D4 to D7 on 4 to 7 |

## Run it

1. In the Arduino IDE's Library Manager, install `RTClib` and `DHT sensor library`, both from Adafruit, with the libraries they ask for.
2. Open `env/env.ino`, choose the Mega 2560 and upload it.
3. Close the Serial Monitor. In a terminal, run `python3 -m venv .venv`, `source .venv/bin/activate` and `pip install pyserial`.
4. Set `arduino_port` in `arduino_data_logger.py` to your board's port and run `python arduino_data_logger.py`. Ctrl+C stops it.

Rows are added to `arduino_data.txt` as `year/month/day hour:minute:second,temperature in C,humidity in %,light from 0 to 1023`.

The light number falls as it gets brighter, so the display calls anything under 300 high, under 600 medium and the rest low. The saved row keeps the raw number.

## Known issues

- This repository only has the station and the logger. The analysis of the readings is not in it.
- The sketch sets the clock to the moment it was compiled every time the board starts, so the date and time are off. Within one run, the time between rows is right.
- When the DHT11 does not answer, the file gets an error line and a row with `nan`.
