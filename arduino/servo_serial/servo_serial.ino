/*
 * Arduino UNO Q (STM32U585): servos + solenoid relay via Arduino Router Bridge (MessagePack RPC).
 * Python on the MPU uses: from arduino.app_utils import Bridge
 *   Bridge.call("set_servo_angles", pan, tilt)
 *   Bridge.call("detection_solenoid_pulse", ms)
 *   Bridge.call("pigeon_ping")  -> returns 1 when this sketch is loaded
 *
 * Requires arduino-router running on Linux. Do NOT open /dev/ttyHS1 manually for text protocol.
 *
 * Protocol on MCU: Bridge.provide_safe runs handlers on the main loop thread (safe for Servo / GPIO).
 *
 * Wiring (UNO headers): pan PWM D9, tilt PWM D10, relay input D7.
 * Prefer external power for servos and the solenoid relay load, with common GND where required.
 */

#include <Arduino.h>
#include <Arduino_RouterBridge.h>
#include <Servo.h>

static const int PAN_SERVO_PIN = 9;
static const int TILT_SERVO_PIN = 10;
static const int RELAY_PIN = 7;

static const unsigned long DEFAULT_SOLENOID_PULSE_MS = 500;
static const unsigned long MAX_SOLENOID_PULSE_MS = 60000;

Servo panServo;
Servo tiltServo;

static bool solenoidPulseActive = false;
static unsigned long solenoidPulseEndMs = 0;

static void updateSolenoidPulse() {
  if (!solenoidPulseActive) {
    return;
  }
  if (static_cast<long>(millis() - solenoidPulseEndMs) >= 0) {
    digitalWrite(RELAY_PIN, LOW);
    solenoidPulseActive = false;
  }
}

static void set_servo_angles_impl(int pan, int tilt) {
  pan = constrain(pan, 0, 180);
  tilt = constrain(tilt, 0, 180);
  panServo.write(pan);
  tiltServo.write(tilt);
}

static void detection_solenoid_pulse_impl(int ms) {
  unsigned long pulseMs = DEFAULT_SOLENOID_PULSE_MS;
  if (ms > 0) {
    pulseMs = static_cast<unsigned long>(ms);
  }
  if (pulseMs > MAX_SOLENOID_PULSE_MS) {
    pulseMs = MAX_SOLENOID_PULSE_MS;
  }
  digitalWrite(RELAY_PIN, HIGH);
  solenoidPulseActive = true;
  solenoidPulseEndMs = millis() + pulseMs;
}

static int pigeon_ping_impl() {
  return 1;
}

void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);

  panServo.attach(PAN_SERVO_PIN);
  tiltServo.attach(TILT_SERVO_PIN);
  panServo.write(90);
  tiltServo.write(90);

  Bridge.begin();

  (void)Bridge.provide_safe("set_servo_angles", set_servo_angles_impl);
  (void)Bridge.provide_safe("detection_solenoid_pulse", detection_solenoid_pulse_impl);
  (void)Bridge.provide_safe("pigeon_ping", pigeon_ping_impl);
}

void loop() {
  updateSolenoidPulse();
  delay(1);
}