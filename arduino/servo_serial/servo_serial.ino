/*
 * Arduino Mega: USB serial -> pan + tilt servos, green LED pulse on detection.
 *
 * Protocol (115200 baud, lines end with \n):
 *   - "pan,tilt"  two integers 0-180 (comma, no spaces required)
 *   - "D"         detection event: LED ON 500 ms (non-blocking)
 *
 * Wiring: servo signals on PAN_SERVO_PIN / TILT_SERVO_PIN; LED + resistor on LED_PIN.
 *         Prefer external 5V for servos + common GND.
 */

#include <Servo.h>

static const int PAN_SERVO_PIN = 9;
static const int TILT_SERVO_PIN = 10;
static const int LED_PIN = 7;

static const unsigned long BAUD_RATE = 115200;
static const unsigned long LED_PULSE_MS = 500;

Servo panServo;
Servo tiltServo;

String lineBuffer;

static bool ledPulseActive = false;
static unsigned long ledPulseEndMs = 0;

static void handleDetectionCommand() {
  digitalWrite(LED_PIN, HIGH);
  ledPulseActive = true;
  ledPulseEndMs = millis() + LED_PULSE_MS;
}

static void updateLedPulse() {
  if (!ledPulseActive) {
    return;
  }
  if (static_cast<long>(millis() - ledPulseEndMs) >= 0) {
    digitalWrite(LED_PIN, LOW);
    ledPulseActive = false;
  }
}

static void handleServoLine(const String& line) {
  const int comma = line.indexOf(',');
  if (comma <= 0) {
    return;
  }
  const int pan = line.substring(0, comma).toInt();
  const int tilt = line.substring(comma + 1).toInt();
  if (pan >= 0 && pan <= 180) {
    panServo.write(pan);
  }
  if (tilt >= 0 && tilt <= 180) {
    tiltServo.write(tilt);
  }
}

void setup() {
  Serial.begin(BAUD_RATE);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);

  panServo.attach(PAN_SERVO_PIN);
  tiltServo.attach(TILT_SERVO_PIN);
  panServo.write(90);
  tiltServo.write(90);

  lineBuffer.reserve(24);
}

void loop() {
  updateLedPulse();

  while (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    if (c == '\r') {
      continue;
    }
    if (c == '\n') {
      lineBuffer.trim();
      if (lineBuffer.length() > 0) {
        if (lineBuffer == "D") {
          handleDetectionCommand();
        } else if (lineBuffer.indexOf(',') >= 0) {
          handleServoLine(lineBuffer);
        }
      }
      lineBuffer = "";
      continue;
    }
    if (lineBuffer.length() < 24) {
      lineBuffer += c;
    }
  }
}
