/*
 * Arduino Mega: read pan angle from USB Serial and drive one servo.
 * Protocol: one integer angle per line (0-180), e.g. "90\n"
 * Wiring: signal -> SERVO_PIN, VCC/GND per servo specs (prefer external 5V + common GND).
 */

#include <Servo.h>

static const int SERVO_PIN = 9;
static const unsigned long BAUD_RATE = 115200;

Servo panServo;
String lineBuffer;

void setup() {
  Serial.begin(BAUD_RATE);
  panServo.attach(SERVO_PIN);
  panServo.write(90);
  lineBuffer.reserve(16);
}

void loop() {
  while (Serial.available() > 0) {
    char c = static_cast<char>(Serial.read());
    if (c == '\r') {
      continue;
    }
    if (c == '\n') {
      int angle = lineBuffer.toInt();
      lineBuffer = "";
      if (angle >= 0 && angle <= 180) {
        panServo.write(angle);
      }
      continue;
    }
    if (lineBuffer.length() < 12) {
      lineBuffer += c;
    }
  }
}
