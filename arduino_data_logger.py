"""Saves the rows that the station sends over USB to a CSV file. Ctrl+C stops it.

python arduino_data_logger.py [--port PORT] [--out readings.csv]
"""
import argparse
import re
import sys
from datetime import datetime

import serial
from serial.tools import list_ports

HEADER = "time,temperature_c,humidity_pct,light_raw,light_pct,water_pct"
# Temperature and humidity are empty when the DHT11 didn't answer, water is empty
# without that sensor. Anything else that doesn't look like this is not a row.
ROW = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,(-?\d+\.\d)?,(\d+\.\d)?,\d+,\d+,(\d+)?")

# USB vendors: Arduino (two ids), and the CH340, FTDI and CP210x chips of clone boards.
VENDORS = {0x2341, 0x2A03, 0x1A86, 0x0403, 0x10C4}
PORT_NAMES = ("usbmodem", "usbserial", "ttyACM", "ttyUSB")

SILENCE = 15  # seconds. A row comes every 10.


def find_port():
    """Returns the port of the connected board, or stops if there isn't exactly one."""
    boards = [
        port.device
        for port in list_ports.comports()
        if port.vid in VENDORS or any(name in port.device for name in PORT_NAMES)
    ]
    if not boards:
        sys.exit("No board found. Plug it in, or name its port with --port.")
    if len(boards) > 1:
        sys.exit(f"More than one board found: {', '.join(boards)}. Choose one with --port.")
    return boards[0]


def open_log(path):
    """Opens the file to add rows at its end. A new file gets the header line first."""
    file = open(path, "a+")
    file.seek(0)
    first_line = file.readline().strip()
    if not first_line:
        file.write(HEADER + "\n")
    elif first_line != HEADER:
        file.close()
        sys.exit(f"{path} has other columns than the station sends. Choose another file with --out.")
    return file


def log(board, file):
    """Copies rows from the board to the file until it is interrupted."""
    while True:
        line = board.readline().decode("ascii", errors="replace").strip()
        if line.endswith(HEADER):
            # Opening the port restarts a Mega, and it can't listen before its
            # sketch runs. The header line is the sign that it does. A row that
            # the restart cut off can stand in front of it.
            board.write(datetime.now().strftime("T%Y-%m-%d %H:%M:%S\n").encode())
        elif ROW.fullmatch(line):
            file.write(line + "\n")
            file.flush()
            print(line)
        elif line:
            print(f"Skipped: {line!r}", file=sys.stderr)
        else:
            print(f"Nothing received for {SILENCE} seconds.", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="Saves the rows of the station to a CSV file.")
    parser.add_argument("--port", help="serial port of the board (default: find it)")
    parser.add_argument("--out", default="readings.csv", help="file to add to (default: %(default)s)")
    args = parser.parse_args()

    port = args.port or find_port()
    try:
        with serial.Serial(port, 9600, timeout=SILENCE) as board, open_log(args.out) as file:
            print(f"Saving the rows from {port} to {args.out}. Ctrl+C stops.")
            log(board, file)
    except KeyboardInterrupt:
        print("\nStopped.")
    except serial.SerialException as error:
        sys.exit(f"{error}\nIs the board plugged in, and the Serial Monitor closed?")


if __name__ == "__main__":
    main()
