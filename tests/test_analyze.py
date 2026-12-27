"""Tests the analysis on small made-up tables. None of these numbers were measured."""
import numpy as np
import pandas as pd
import pytest

import analyze


def counting_table(minutes):
    """One row per minute, in which every sensor shows the number of the minute."""
    index = pd.date_range("2026-12-27 10:00", periods=minutes, freq="1min")
    return pd.DataFrame({name: np.arange(minutes, dtype=float) for name in analyze.SENSORS}, index)


def station_file(folder, minutes):
    """A file as the logger writes it, plus the column occupied. The light is on every
    other hour, and exactly then somebody is there."""
    rng = np.random.default_rng(0)
    present = np.arange(minutes) // 60 % 2
    table = pd.DataFrame({
        "time": pd.date_range("2026-12-27 10:00:05", periods=minutes, freq="1min"),
        "temperature_c": 21 + present + rng.normal(0, 0.2, minutes).round(1),
        "humidity_pct": 40.0,
        "light_raw": 900 - 500 * present,
        "light_pct": 12 + 49 * present,
        "water_pct": "",
        "occupied": present,
    })
    table.to_csv(folder / "readings.csv", index=False)
    return str(folder / "readings.csv")


def test_load_uci_file(tmp_path):
    path = tmp_path / "uci.txt"
    path.write_text(
        '"date","Temperature","Humidity","Light","CO2","HumidityRatio","Occupancy"\n'
        '"1","2026-01-05 17:51:59",23.5,27.25,429.5,714,0.0048,1\n'
        '"2","2026-01-05 17:53:00",23.0,27.0,0,708.25,0.0047,0\n'
    )
    table = analyze.load(path)
    assert list(table.columns) == ["temperature", "humidity", "light", "occupied"]
    assert table.index[0] == pd.Timestamp("2026-01-05 17:51:59")
    assert table.iloc[0].tolist() == [23.5, 27.25, 429.5, 1]


def test_load_station_file_with_a_failed_read(tmp_path):
    path = tmp_path / "readings.csv"
    path.write_text(
        "time,temperature_c,humidity_pct,light_raw,light_pct,water_pct\n"
        "2026-12-27 14:03:05,23.0,44.0,512,50,\n"
        "2026-12-27 14:03:15,,,491,52,\n"
    )
    table = analyze.load(path)
    assert list(table.columns) == ["temperature", "humidity", "light"]
    assert table["temperature"].isna().tolist() == [False, True]
    minutes = analyze.per_minute(table)
    assert minutes.index[0] == pd.Timestamp("2026-12-27 14:04:00")
    assert minutes.iloc[0].tolist() == [23, 44, 51]


def test_load_rejects_other_files(tmp_path):
    path = tmp_path / "other.csv"
    path.write_text("time,temperature_c\n2026-12-27 14:03:05,23.0\n")
    with pytest.raises(SystemExit, match="no column for humidity, light"):
        analyze.load(path)


def test_windows_only_look_back():
    table = counting_table(40)
    windows, times = analyze.make_windows(table)
    assert len(windows) == 40 - analyze.WINDOW + 1
    for window, time in zip(windows, times):
        last = table.loc[time, "light"]
        minutes = np.repeat(np.arange(last - analyze.WINDOW + 1, last + 1), 3)
        assert window.tolist() == minutes.tolist()


def test_windows_never_cross_a_gap():
    table = counting_table(100)
    with_gap = analyze.per_minute(table.drop(table.index[45:55]))
    windows, times = analyze.make_windows(with_gap)
    # The gap starts at minute 45. Three minutes of it are filled with the last reading.
    assert times.tolist() == table.index[[*range(29, 48), *range(84, 100)]].tolist()
    assert all(window.max() < 45 or window.min() >= 55 for window in windows)


def test_short_gap_is_filled():
    table = counting_table(100)
    with_gap = analyze.per_minute(table.drop(table.index[45:48]))
    assert with_gap["light"].iloc[44:49].tolist() == [44, 44, 44, 44, 48]
    assert len(analyze.make_windows(with_gap)[0]) == 100 - analyze.WINDOW + 1


def test_rebuilding_gets_closer_with_every_component():
    windows = np.random.default_rng(0).normal(size=(60, 12))
    components, share = analyze.decompose(windows)
    errors = [np.linalg.norm(windows - analyze.rebuild(windows, components[:k])) for k in range(13)]
    assert np.all(np.diff(errors) < 0)
    assert errors[-1] == pytest.approx(0, abs=1e-9)
    assert share.sum() == pytest.approx(1)


def test_planted_pattern_is_found_in_noise():
    rng = np.random.default_rng(0)
    pattern = rng.normal(size=(500, 2)) @ rng.normal(size=(2, 90))
    noisy = pattern + rng.normal(scale=0.5, size=pattern.shape)
    components, share = analyze.decompose(noisy)
    rebuilt = analyze.rebuild(noisy, components[:2])
    assert np.linalg.norm(rebuilt - pattern) < 0.25 * np.linalg.norm(noisy - pattern)
    assert share[1] > 10 * share[2]


def test_main_pattern_puts_every_minute_back_in_its_place():
    table = counting_table(150)
    windows, times = analyze.make_windows(table)
    components, _ = analyze.decompose(windows)
    pattern = analyze.main_pattern(windows, times, components)
    pd.testing.assert_frame_equal(pattern, table, check_freq=False)


def test_time_split_does_not_leak():
    first, last = analyze.split_by_time(counting_table(200))
    assert first.index.max() < last.index.min()
    windows, _ = analyze.make_windows(last)
    assert windows.min() == len(first) == 140


def test_short_file_stops_with_a_message(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.argv", ["analyze.py", station_file(tmp_path, minutes=60)])
    with pytest.raises(SystemExit, match="31 complete windows"):
        analyze.main()


def test_whole_run_on_a_station_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["analyze.py", station_file(tmp_path, minutes=900)])
    analyze.main()
    assert (tmp_path / "images" / "svd_station.png").exists()
    table = capsys.readouterr().out
    light_rule = next(line for line in table.splitlines() if line.startswith("One light threshold"))
    assert light_rule.split()[-2:] == ["1.000", "1.000"]
