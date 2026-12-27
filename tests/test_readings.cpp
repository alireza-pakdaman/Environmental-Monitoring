// Checks env/readings.h on a computer, without the board:
//   c++ -std=c++11 -Wall -Wextra tests/test_readings.cpp -o /tmp/test_readings && /tmp/test_readings
#include <cassert>
#include <cstdio>
#include <initializer_list>

#include "../env/readings.h"

static Readings of(std::initializer_list<float> samples) {
  Readings readings;
  for (float sample : samples) readings.add(sample);
  return readings;
}

static void testMedianAndMean() {
  assert(of({3, 1, 2}).median() == 2);
  assert(of({4, 1, 3, 2}).median() == 2.5);
  assert(of({7}).median() == 7);
  assert(of({3, 1, 2}).mean() == 2);
  assert(of({-1, 1}).mean() == 0);
}

static void testSpikes() {
  assert(of({500, 501, 1023, 499, 500}).median() == 500);
  assert(of({500, 0, 1023, 499, 500}).median() == 500);
}

static void testFailedReadsAreSkipped() {
  Readings readings = of({23, NAN, 24, NAN, 25});
  assert(readings.count == 3);
  assert(readings.mean() == 24);
  assert(readings.median() == 24);
}

static void testEmptyInterval() {
  assert(of({}).count == 0);
  assert(of({NAN, NAN, NAN, NAN, NAN}).count == 0);
  assert(isnan(of({}).mean()));
  assert(isnan(of({}).median()));
}

static void testTooManySamples() {
  assert(of({1, 2, 3, 4, 5, 100}).count == SAMPLES_PER_ROW);
  assert(of({1, 2, 3, 4, 5, 100}).mean() == 3);
}

static void testPercent() {
  // Rising, like the water level.
  assert(toPercent(200, 200, 600) == 0);
  assert(toPercent(300, 200, 600) == 25);
  assert(toPercent(600, 200, 600) == 100);
  // Falling, like the light: 1023 is dark and 0 is bright.
  assert(toPercent(1023, 1023, 0) == 0);
  assert(toPercent(512, 1023, 0) == 50);
  assert(toPercent(0, 1023, 0) == 100);
  // Outside the calibrated range.
  assert(toPercent(100, 200, 600) == 0);
  assert(toPercent(700, 200, 600) == 100);
}

static void testClockLine() {
  assert(looksLikeTime("2026-12-27 14:03:00"));
  assert(looksLikeTime("2026-12-27 14:03:00\r"));
  assert(!looksLikeTime(""));
  assert(!looksLikeTime("2026-12-27 14:03:0"));    // a character is missing
  assert(!looksLikeTime("2026-1227 14:03:00"));
  assert(!looksLikeTime("2026-12-27 14:03:000"));  // one too many
  assert(!looksLikeTime("2026-12-2x 14:03:00"));
  assert(!looksLikeTime("2026/12/27 14:03:00"));
}

int main() {
  testMedianAndMean();
  testSpikes();
  testFailedReadsAreSkipped();
  testEmptyInterval();
  testTooManySamples();
  testPercent();
  testClockLine();
  std::puts("test_readings: all passed");
}
