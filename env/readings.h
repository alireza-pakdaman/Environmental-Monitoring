// The parts of the sketch that don't need the board. There are no Arduino headers
// here, so tests/test_readings.cpp can run the same code on a computer.
#ifndef READINGS_H
#define READINGS_H

#include <math.h>

const int SAMPLES_PER_ROW = 5;

// The samples of one sensor during one interval.
struct Readings {
  float values[SAMPLES_PER_ROW];
  int count = 0;

  // Keeps the values sorted, so the median is simply the one in the middle.
  // The DHT library returns NaN when the sensor didn't answer. That is skipped.
  void add(float value) {
    if (isnan(value) || count == SAMPLES_PER_ROW) return;
    int i = count++;
    for (; i > 0 && values[i - 1] > value; i--) values[i] = values[i - 1];
    values[i] = value;
  }

  float mean() const {
    if (count == 0) return NAN;
    float sum = 0;
    for (int i = 0; i < count; i++) sum += values[i];
    return sum / count;
  }

  // One wild sample moves the mean, but not the median.
  float median() const {
    if (count == 0) return NAN;
    int middle = count / 2;
    if (count % 2 == 1) return values[middle];
    return (values[middle - 1] + values[middle]) / 2;
  }
};

// Puts raw on a scale from 0 at `zero` to 100 at `full`. `zero` may be the larger
// of the two, for a sensor whose number falls as the quantity rises.
inline int toPercent(float raw, float zero, float full) {
  float percent = 100 * (raw - zero) / (full - zero);
  if (percent < 0) return 0;
  if (percent > 100) return 100;
  return int(percent + 0.5);
}

// True for text like "2026-12-27 14:03:00". Only the shape is checked here, the
// clock library checks that the date exists. The Serial Monitor may add a '\r'.
inline bool looksLikeTime(const char *text) {
  const char *shape = "0000-00-00 00:00:00";
  for (; *shape != '\0'; shape++, text++) {
    bool fits = *shape == '0' ? (*text >= '0' && *text <= '9') : *text == *shape;
    if (!fits) return false;
  }
  return *text == '\0' || *text == '\r';
}

#endif
