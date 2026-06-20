#include <Arduino.h>

int obstacleDetectPin = 13;

void setup() {
  // put your setup code here, to run once:
  Serial.begin(115200);
  
  // Setup pin modes
  pinMode(LED_BUILTIN, OUTPUT);
  pinMode(obstacleDetectPin, INPUT);
}

void loop() {
  int obstacleDetected = digitalRead(obstacleDetectPin);
  if (obstacleDetected  == HIGH) {
    Serial.println("Obstacle detected!");
    digitalWrite(LED_BUILTIN, HIGH); // Turn on LED
    delay(1000); // Keep LED on for 1 second
    digitalWrite(LED_BUILTIN, LOW); // Turn off LED
  }
  else {
    Serial.println("No obstacle detected.");
    digitalWrite(LED_BUILTIN, LOW); // Ensure LED is off
    delay(1000); // Wait for 1 second before next reading
  }
}