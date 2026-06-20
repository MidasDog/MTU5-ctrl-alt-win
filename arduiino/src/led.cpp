#include <Arduino.h>
#include "led.h"

void led_init(int pin) {
  pinMode(pin, OUTPUT);
}

void led_on(int pin) {
  digitalWrite(pin, HIGH);
}

void led_off(int pin) {
  digitalWrite(pin, LOW);
}