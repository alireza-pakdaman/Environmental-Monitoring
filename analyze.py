"""Finds the main pattern in room readings with an SVD, and tests how well it tells
whether somebody is in the room.

python analyze.py                the public UCI data, downloaded on first use
python analyze.py readings.csv   a file recorded by the station
"""
import argparse
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.tree import DecisionTreeClassifier

UCI_URL = "https://archive.ics.uci.edu/static/public/357/occupancy+detection.zip"
SENSORS = ["temperature", "humidity", "light"]
UCI_NAMES = {"date": "time", "Temperature": "temperature", "Humidity": "humidity",
             "Light": "light", "Occupancy": "occupied"}
STATION_NAMES = {"temperature_c": "temperature", "humidity_pct": "humidity", "light_pct": "light"}

WINDOW = 30  # minutes
MAX_GAP = 3  # minutes
# Components to keep. In the UCI training file the first 3 hold the level of each sensor and
# the next 2 how the light changes within a window. Together they hold 99% of the variation.
KEEP = 5


def download(folder=Path("data")):
    """Fetches the public data on first use and returns its folder."""
    if not (folder / "datatraining.txt").exists():
        print(f"Downloading {UCI_URL}")
        with urllib.request.urlopen(UCI_URL, timeout=60) as response:
            zipfile.ZipFile(io.BytesIO(response.read())).extractall(folder)
    return folder


def load(path):
    """Reads a UCI file or a station file into a table with the same column names."""
    # The UCI rows start with a number that the header doesn't name. pandas makes
    # such a column the index, so it doesn't shift the others.
    table = pd.read_csv(path).rename(columns=UCI_NAMES | STATION_NAMES)
    missing = [name for name in ["time", *SENSORS] if name not in table]
    if missing:
        sys.exit(f"{path} has no column for {', '.join(missing)}.")
    if "occupied" in table and not table["occupied"].isin([0, 1]).all():
        sys.exit(f"{path} needs a 0 or a 1 in every row of the column occupied.")
    table.index = pd.to_datetime(table["time"])
    return table[[name for name in [*SENSORS, "occupied"] if name in table]].sort_index()


def per_minute(table):
    """One row per minute, the mean of the 60 seconds that end there. The last reading
    fills a gap for MAX_GAP minutes. The rest of a longer gap stays empty."""
    return table.resample("1min", closed="right", label="right").mean().ffill(limit=MAX_GAP)


def make_windows(table):
    """Returns the windows and the times at which they end. A window is one row with the
    values of WINDOW minutes. It never crosses a gap and never holds a later reading."""
    complete = table.notna().all(axis=1)
    ends = np.flatnonzero(complete.rolling(WINDOW).sum() == WINDOW)
    minutes = ends[:, None] - np.arange(WINDOW)[::-1]  # the table rows of each window
    windows = table.to_numpy()[minutes].reshape(len(ends), WINDOW * table.shape[1])
    return windows, table.index[ends]


def decompose(windows):
    """All components, strongest first, and the share of the variation each one holds."""
    _, sizes, components = np.linalg.svd(windows, full_matrices=False)
    return components, sizes**2 / np.sum(sizes**2)


def rebuild(windows, components):
    """What is left of the windows if only these components are kept."""
    return windows @ components.T @ components


def main_pattern(windows, times, components):
    """The rebuilt signal, one row per minute. A minute is part of up to WINDOW windows
    and gets their mean. This is only for the chart, the model never sees it."""
    rebuilt = rebuild(windows, components).reshape(len(windows), WINDOW, -1)
    parts = [pd.DataFrame(rebuilt[:, WINDOW - 1 - back], times - pd.Timedelta(minutes=back), SENSORS)
             for back in range(WINDOW)]
    return pd.concat(parts).groupby(level=0).mean()


def split_by_time(table, share=0.7):
    """The first part of a recording to learn from, and the rest to test on."""
    cut = int(len(table) * share)
    return table.iloc[:cut], table.iloc[cut:]


def scaling(table):
    """Mean and spread of each sensor. One that never changed keeps its unit."""
    return table[SENSORS].mean(), table[SENSORS].std().replace(0, 1)


def compare(train, tests):
    """Accuracy and F1 of every method on every test part. All of them learn from the
    training part only, and answer for the last minute of each window."""
    mean, spread = scaling(train)

    def prepare(table):
        windows, times = make_windows((table[SENSORS] - mean) / spread)
        return windows, table.loc[times, "occupied"] >= 0.5

    x, y = prepare(train)
    if y.nunique() < 2:
        sys.exit("The training part needs minutes with occupied 0 and minutes with 1.")
    is_light = np.tile([name == "light" for name in SENSORS], WINDOW)
    all_sensors, no_light = decompose(x)[0][:KEEP], decompose(x[:, ~is_light])[0][:KEEP]
    # Each method is a model and the numbers that it gets from a window. The last number
    # of a window is the light in its last minute, and a tree with one split is a threshold.
    methods = {
        "Always the most common answer": (DummyClassifier(), lambda w: w),
        "One light threshold": (DecisionTreeClassifier(max_depth=1), lambda w: w[:, -1:]),
        f"SVD, {KEEP} numbers": (LogisticRegression(), lambda w: w @ all_sensors.T),
        f"SVD without light, {KEEP} numbers":
            (LogisticRegression(), lambda w: w[:, ~is_light] @ no_light.T),
        f"All {x.shape[1]} numbers, no SVD": (LogisticRegression(max_iter=5000), lambda w: w),
    }
    results = pd.DataFrame(index=list(methods))
    for name, (model, numbers) in methods.items():
        model.fit(numbers(x), y)
        for part, table in tests.items():
            test_x, test_y = prepare(table)
            answers = model.predict(numbers(test_x))
            results.loc[name, f"{part} accuracy"] = accuracy_score(test_y, answers)
            results.loc[name, f"{part} F1"] = f1_score(test_y, answers, zero_division=0)
    return results


def draw(table, pattern, share, light_unit, path):
    """The readings with their main pattern, and the share of the first ten components."""
    blue, pale, grey, orange = "#1d4ed8", "#c3c9d6", "#9aa2b4", "#d97706"
    plt.switch_backend("agg")  # only writes files, never opens a window
    plt.rcParams.update({"font.size": 14, "axes.titlesize": 14, "axes.titlelocation": "left",
                         "font.sans-serif": ["Arial", "DejaVu Sans"], "axes.edgecolor": grey,
                         "axes.spines.top": False, "axes.spines.right": False})
    fig, (*series, bars) = plt.subplots(4, 1, figsize=(8.5, 8), layout="constrained")
    for ax, name, unit in zip(series, SENSORS, ("°C", "%", light_unit)):
        ax.plot(table.index, table[name], color=pale, linewidth=5, label="as measured")
        ax.plot(table.index, pattern[name], color=blue, linewidth=1.5, label="main pattern")
        if "occupied" in table:
            ax.fill_between(table.index, 0, 1, where=table["occupied"] >= 0.5, color=orange,
                            alpha=0.15, linewidth=0, zorder=0, label="somebody in the room",
                            transform=ax.get_xaxis_transform())  # from the bottom to the top
        ax.set_title(f"{name.capitalize()} ({unit})")
        ax.margins(x=0)
        ax.locator_params(axis="y", nbins=4)
        ax.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=6))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %H:%M"))
        ax.tick_params(labelbottom=(name == "light"))
    fig.legend(*ax.get_legend_handles_labels(), loc="outside upper left", ncols=3, frameon=False)

    kept = bars.bar(range(1, KEEP + 1), share[:KEEP], width=0.3, color=blue)
    bars.bar_label(kept, fmt="{:.1%}", padding=2)
    bars.bar(range(KEEP + 1, 11), share[KEEP:10], width=0.3, color=grey)
    bars.set_title(f"{KEEP} of {len(share)} components hold {share[:KEEP].sum():.1%} of the variation")
    bars.set(xticks=range(1, 11), yticks=[])
    bars.spines["left"].set_visible(False)
    bars.margins(y=0.25)
    path.parent.mkdir(exist_ok=True)
    fig.savefig(path, dpi=200, facecolor="white")


def main():
    parser = argparse.ArgumentParser(description="SVD of room readings.")
    parser.add_argument("file", nargs="?", help="file from the station (default: the public data)")
    file = parser.parse_args().file
    if file:
        table = per_minute(load(file))
        shown, light_unit, name = table.iloc[-3 * 24 * 60:], "%", "station"  # the last 3 days
    else:
        folder = download()
        table = per_minute(load(folder / "datatraining.txt"))
        shown, light_unit, name = table.loc["2015-02-05":"2015-02-06"], "lux", "uci"

    mean, spread = scaling(table)
    windows, times = make_windows((table[SENSORS] - mean) / spread)
    size = WINDOW * len(SENSORS)
    if len(windows) < size:  # too few to learn that many components from
        sys.exit(f"{file} only has {len(windows)} complete windows of {WINDOW} minutes, not {size} "
                 "or more. Record for a few hours without a long gap.")
    components, share = decompose(windows)
    print(f"{len(windows)} windows of {size} numbers, {KEEP} components hold {share[:KEEP].sum():.1%}")
    pattern = main_pattern(windows, times, components[:KEEP]) * spread + mean
    chart = Path(f"images/svd_{name}.png")
    draw(shown, pattern.reindex(shown.index), share, light_unit, chart)
    print(f"Saved {chart}")

    if not file:
        tests = {part: per_minute(load(folder / f"{part}.txt")) for part in ("datatest", "datatest2")}
    elif "occupied" in table:
        table, last = split_by_time(table)
        tests = {"last 30%": last}
    else:
        return
    print(compare(table, tests).to_string(float_format="{:.3f}".format))


if __name__ == "__main__":
    main()
