![Poster: the station on a breadboard, next to a chart of office temperature over two days that is rebuilt from 5 of 90 components](images/poster.webp)

# Environmental Monitoring

A sensor station on a Mega 2560 board that logs temperature, humidity and light in a room, and an analysis that finds the main pattern in such readings with a singular value decomposition (SVD).

The photo is from April 2023, with the first version of the sketch. The chart next to it is made from public data, as explained under [Result](#result).

## What it does

- The station takes a sample every 2 seconds. Every 10 seconds it updates its display and sends one row over USB.
- The board already cleans the samples: the median keeps out light spikes, the mean evens out temperature and humidity, and failed reads are skipped.
- A Python script finds the board, sets its clock and adds the rows to a CSV file.
- The analysis finds the few patterns that most of the readings are made of. A logistic regression then uses them to say whether somebody is in the room.

## Result

Half an hour of three sensors is 90 numbers. SVD turns them into 5 new ones that hold 99.3% of the variation. The blue line is rebuilt from those 5 only, half hour by half hour:

![Two days of readings with the main pattern on top, and the share of the variation that each component holds](images/svd_uci.png)

This is public data from an office, not from this station. The table shows how well each method tells whether somebody is in the room. All of them learned from one file and were tested on two others: `datatest` was recorded just before that file and `datatest2` just after it. An F1 of 1 means that every occupied minute was found without a false alarm.

| Method | `datatest` accuracy | F1 | `datatest2` accuracy | F1 |
| --- | --- | --- | --- | --- |
| Always the most common answer | 0.642 | 0.000 | 0.792 | 0.000 |
| One light threshold | **0.978** | **0.971** | **0.993** | **0.984** |
| SVD, 5 numbers | 0.973 | 0.964 | 0.989 | 0.974 |
| SVD without light, 5 numbers | 0.910 | 0.868 | 0.871 | 0.730 |
| All 90 numbers, no SVD | 0.974 | 0.964 | 0.989 | 0.973 |

SVD does not beat one light threshold. In this office the light is nearly always on when somebody is there, and half an hour of history only blurs the moment when somebody comes or goes. SVD is good for something else here: 5 numbers do as well as all 90, and the jitter of the sensors is gone from the rebuilt signal. Without the light sensor the result is clearly worse, but still better than always giving the most common answer.

## Run the station

1. In the Arduino IDE's Library Manager, install `RTClib` and `DHT sensor library`, both from Adafruit, with the libraries they ask for.
2. Open `env/env.ino`, choose the Mega 2560 and upload it. To check only the temperature and humidity sensor first, use `testtemp/testtemp.ino`.
3. Close the Serial Monitor. In a terminal, in this folder, with Python 3.10 or newer:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python arduino_data_logger.py
```

The rows go to `readings.csv`. Ctrl+C stops it. `--port` and `--out` choose another port or file. The columns are:

- `time`: from the clock on the board
- `temperature_c`, `humidity_pct`: empty if the sensor did not answer in the whole 10 seconds
- `light_raw`: 0 to 1023, falls as it gets brighter
- `light_pct`: 0 is dark, 100 is bright
- `water_pct`: empty unless the optional water level sensor is switched on at the top of the sketch

## Run the analysis

With the same environment:

```
python analyze.py                 # the public data, downloaded on first use
python analyze.py readings.csv    # your own recording, at least a few hours
```

It prints the results and saves the chart in `images/`. If you add a column `occupied` with a 0 or a 1 in every row of your recording, it also fits the logistic regression on the first 70% and tests it on the rest.

The tests need no board:

```
c++ -std=c++11 -Wall -Wextra tests/test_readings.cpp -o /tmp/test_readings && /tmp/test_readings
python -m pytest
```

GitHub runs them on every push and compiles both sketches for the Mega.

## Wiring

| Part | Pins on the Mega |
| --- | --- |
| DHT11 temperature and humidity sensor | digital 2 |
| Photoresistor to GND, with a fixed resistor to 5V | analog A0 |
| DS1307 clock module | SDA 20, SCL 21 |
| 16x2 LCD | RS 8, E 9, D4 to D7 on 4 to 7 |
| Water level sensor (optional) | analog A1 |

## How it works

- `env/env.ino` reads the sensors and paces itself with `millis()`. The arithmetic is in `env/readings.h`, which has no Arduino code in it, so the tests can run it on a computer.
- `arduino_data_logger.py` waits for the header line, because opening the port restarts the board. Then it sends the time. It only saves lines that look like a row.
- `analyze.py` brings the readings to one-minute steps, puts the sensors on the same scale and cuts the series into windows of 30 minutes. A window only looks back and never crosses a gap. Every window is one row of a matrix, and `numpy.linalg.svd` splits that matrix into components. The first 3 hold the level of each sensor, the next 2 how the light changes within the window.
- The logistic regression works on those 5 numbers. It, the scale and the components are all learned from the training file only.

## 2023 and 2026

The station, its wiring, the first sketch and the first logger are from April 2023. The readings from then were on the laptop that was connected to the station and were lost with it. That is why the results above use public data until there is a new recording.

Added in December 2026: median, mean and percentages on the board, the optional water level sensor, setting the clock over USB, a logger that finds the board and checks every row, the analysis, and the tests.

## Limits

- The new sketch compiles for the Mega, but it has not been run on the board yet.
- The results come from the public data and not from this station.
- The DHT11 is only accurate to about 2 °C and 5% humidity.
- The calibration numbers of the water level sensor are placeholders and have to be measured.

## Data

Candanedo, L. (2016). Occupancy Detection [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5X01N. It is shared under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Only its temperature, humidity and light are used here, together with the column that says whether the room was occupied.
