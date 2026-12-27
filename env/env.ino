// Room station on a Mega 2560. Samples temperature, humidity and light every 2
// seconds, shows them on the display and sends a CSV row over USB every 10.

#include <DHT.h>
#include <LiquidCrystal.h>
#include <RTClib.h>
#include "readings.h"

// Set this to true if a water level sensor is connected to A1.
const bool HAS_WATER_SENSOR = false;
// Placeholders. Every water sensor is different, so measure both numbers on
// yours: what A1 reads when it is dry, and when it is in water to the top line.
const int WATER_DRY = 0;
const int WATER_FULL = 1023;

// The light module's number falls as it gets brighter.
const int LIGHT_DARK = 1023;
const int LIGHT_BRIGHT = 0;

const byte DHT_PIN = 2;
const byte LIGHT_PIN = A0;
const byte WATER_PIN = A1;

// The DHT11 needs a second between reads. Its library even repeats the last
// reading if it is asked again within two.
const unsigned long SAMPLE_MS = 2000;

DHT dht(DHT_PIN, DHT11);
RTC_DS1307 rtc;
LiquidCrystal lcd(8, 9, 4, 5, 6, 7);  // RS, E, D4 to D7

Readings temperature, humidity, light, water;
int samples = 0;
unsigned long lastSample;

void setup() {
  Serial.begin(9600);
  lcd.begin(16, 2);
  dht.begin();

  if (!rtc.begin()) {
    // Rows without a time are useless, so stop and say why.
    lcd.print(F("Clock not found"));
    while (true) {}
  }
  // The clock has a battery and keeps the time while the board is off. The
  // compile time is only a first guess for a clock that has stopped.
  if (!rtc.isrunning()) rtc.adjust(DateTime(F(__DATE__), F(__TIME__)));

  lcd.print(F("Starting"));
  // The logger takes this line as the sign that the station has just started.
  Serial.println(F("time,temperature_c,humidity_pct,light_raw,light_pct,water_pct"));
  lastSample = millis();
}

void loop() {
  readClockLine();

  // millis() starts again at 0 after 49 days. Subtracting unsigned numbers
  // still gives the right difference then, comparing them would not.
  unsigned long now = millis();
  if (now - lastSample < SAMPLE_MS) return;
  lastSample = now;

  temperature.add(dht.readTemperature());
  humidity.add(dht.readHumidity());
  light.add(analogRead(LIGHT_PIN));
  if (HAS_WATER_SENSOR) water.add(analogRead(WATER_PIN));

  samples++;
  if (samples < SAMPLES_PER_ROW) return;

  DateTime time = rtc.now();
  showReadings(time);
  sendRow(time);
  samples = 0;
  temperature = humidity = light = water = Readings();
}

// "T2026-12-27 14:03:00" sets the clock. A line that lost a character on the
// way must not set a wrong time, so everything else is ignored.
void readClockLine() {
  if (Serial.available() == 0) return;
  char line[24];
  size_t length = Serial.readBytesUntil('\n', line, sizeof(line) - 1);
  line[length] = '\0';
  if (line[0] != 'T' || !looksLikeTime(line + 1)) return;
  DateTime time(line + 1);
  if (time.isValid()) rtc.adjust(time);
}

void showReadings(const DateTime &time) {
  char temperatureText[8] = "--";
  char humidityText[8] = "--";
  if (temperature.count > 0) dtostrf(temperature.mean(), 1, 1, temperatureText);
  if (humidity.count > 0) dtostrf(humidity.mean(), 1, 0, humidityText);
  char clock[] = "hh:mm";  // toString() replaces the letters

  // Every field has a fixed width, so a new line covers the old one. Clearing
  // the display instead would make it flicker. snprintf stops at 16 characters.
  char line[17];
  snprintf_P(line, sizeof(line), PSTR("T:%5sC H:%3s%%"), temperatureText, humidityText);
  lcd.setCursor(0, 0);
  lcd.print(line);
  snprintf_P(line, sizeof(line), PSTR("Light %3d%% %s"), lightPercent(), time.toString(clock));
  lcd.setCursor(0, 1);
  lcd.print(line);
}

void sendRow(const DateTime &time) {
  char timeText[] = "YYYY-MM-DD hh:mm:ss";
  Serial.print(time.toString(timeText));
  Serial.print(',');
  // Both stay empty if the DHT11 didn't answer once in the whole interval.
  if (temperature.count > 0) Serial.print(temperature.mean(), 1);
  Serial.print(',');
  if (humidity.count > 0) Serial.print(humidity.mean(), 1);
  Serial.print(',');
  Serial.print(light.median(), 0);
  Serial.print(',');
  Serial.print(lightPercent());
  Serial.print(',');
  if (HAS_WATER_SENSOR) Serial.print(toPercent(water.median(), WATER_DRY, WATER_FULL));
  Serial.println();
}

int lightPercent() {
  return toPercent(light.median(), LIGHT_DARK, LIGHT_BRIGHT);
}
