"""Tests the logger with a fake serial port, so no board is needed."""
import re
from types import SimpleNamespace

import pytest
import serial

import arduino_data_logger as logger

ROW = "2026-12-27 14:03:05,23.0,44.0,512,50,"


class FakeBoard:
    """Sends the given lines, then acts as if Ctrl+C was pressed."""

    def __init__(self, *lines):
        self.lines = list(lines)
        self.received = b""

    def readline(self):
        if not self.lines:
            raise KeyboardInterrupt
        return (self.lines.pop(0) + "\r\n").encode()

    def write(self, data):
        self.received += data

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


def run(monkeypatch, path, *lines):
    board = FakeBoard(*lines)
    monkeypatch.setattr(serial, "Serial", lambda *args, **kwargs: board)
    monkeypatch.setattr("sys.argv", ["arduino_data_logger.py", "--port", "fake", "--out", str(path)])
    logger.main()
    return board


def test_header_is_written_once(monkeypatch, tmp_path):
    path = tmp_path / "readings.csv"
    run(monkeypatch, path, logger.HEADER, ROW)
    run(monkeypatch, path, logger.HEADER, ROW)
    assert path.read_text().splitlines() == [logger.HEADER, ROW, ROW]


def test_only_well_formed_rows_are_saved(monkeypatch, tmp_path, capsys):
    path = tmp_path / "readings.csv"
    failed_read = "2026-12-27 14:03:15,,,512,50,"
    with_water = "2026-12-27 14:03:25,-1.5,44.0,512,50,80"
    bad = [
        "2026-12-27 14:03:35,nan,nan,512,50,",
        "Failed to read from DHT sensor!",
        "2026-12-27 14:03:45,23.0,44.0,51",
        "14:03:55,23.0,44.0,512,50,",
        ROW + "9,9",
    ]
    run(monkeypatch, path, ROW, *bad, failed_read, with_water)
    assert path.read_text().splitlines() == [logger.HEADER, ROW, failed_read, with_water]
    output = capsys.readouterr()
    assert output.err.count("Skipped") == len(bad)
    assert ROW in output.out
    assert "Stopped" in output.out


@pytest.mark.parametrize("cut_off_row", ["", "2026-12-27 14:0"])
def test_clock_line_is_sent_when_the_station_starts(monkeypatch, tmp_path, cut_off_row):
    path = tmp_path / "readings.csv"
    board = run(monkeypatch, path, cut_off_row + logger.HEADER, ROW)
    assert re.fullmatch(rb"T\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\n", board.received)
    assert path.read_text().splitlines() == [logger.HEADER, ROW]


def test_nothing_is_sent_before_the_station_has_started(monkeypatch, tmp_path):
    board = run(monkeypatch, tmp_path / "readings.csv", "half a li", ROW)
    assert board.received == b""


def test_file_with_other_columns_is_left_alone(monkeypatch, tmp_path):
    path = tmp_path / "other.csv"
    path.write_text("a,b\n1,2\n")
    with pytest.raises(SystemExit, match="other columns"):
        run(monkeypatch, path, logger.HEADER, ROW)
    assert path.read_text() == "a,b\n1,2\n"


def ports(monkeypatch, *found):
    found = [SimpleNamespace(device=device, vid=vid) for device, vid in found]
    monkeypatch.setattr(logger.list_ports, "comports", lambda: found)


def test_no_board(monkeypatch):
    ports(monkeypatch, ("/dev/cu.Bluetooth-Incoming-Port", None))
    with pytest.raises(SystemExit, match="No board found"):
        logger.find_port()


@pytest.mark.parametrize(
    "device, vid",
    [("/dev/cu.usbmodem101", 0x2341), ("/dev/cu.usbserial-10", None), ("COM3", 0x1A86)],
)
def test_one_board(monkeypatch, device, vid):
    ports(monkeypatch, ("/dev/cu.Bluetooth-Incoming-Port", None), (device, vid))
    assert logger.find_port() == device


def test_two_boards(monkeypatch):
    ports(monkeypatch, ("/dev/ttyACM0", 0x2341), ("/dev/ttyUSB0", 0x0403))
    with pytest.raises(SystemExit, match="/dev/ttyACM0, /dev/ttyUSB0"):
        logger.find_port()
