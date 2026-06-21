#include <Arduino.h>
#include <ArduinoBLE.h>
#include <Arduino_APDS9960.h> // Library for Light/Color/Gesture
#include <Arduino_HS300x.h>   // Library for Temperature/Humidity (Rev2 specific)

// Device: Arduino Nano 33 BLE Sense Rev2
// This sketch reads ambient light, temperature, humidity, and radar
// messages and exposes them over a custom BLE service with three

// Constants
const int TEMPERATURE_THRESHOLD = 50;

// Output pins
int ledPin = LED_BUILTIN;
int buzzer = 12;
int redLED = 11;
int yellowLED = 10;
int greenLED = 9;

unsigned long previousMillis = 0;
const long updateInterval = 1000; // 1 second interval for sensors/BLE

// Non-blocking LED variables
unsigned long ledPreviousMillis = 0;
bool ledState = LOW;
int currentLedInterval = 0; // 0 means off

// Melody frequencies constants
const int NOTE_SOL_LOW = 196;
const int NOTE_LA_LOW = 220;
const int NOTE_SI_LOW = 247;
const int NOTE_DO = 262;
const int NOTE_RE = 294;
const int NOTE_MI = 330;
const int NOTE_FA = 350;
const int NOTE_SOL = 392;
const int NOTE_LA = 440;
const int NOTE_SI = 494;
const int NOTE_DO_HIGH = 523;
const int NOTE_RE_HIGH = 587;
const int NOTE_MI_HIGH = 659;
const int NOTE_FA_HIGH = 698;

void play_note(const int frequency, const int duration) {
  tone(buzzer, frequency, duration);
  delay(duration + 50); // Add a small pause between notes
  noTone(buzzer);
}

void setup() {
// Initialize Serial communication
Serial.begin(115200);

// Initialize LEDs
pinMode(ledPin, OUTPUT);
pinMode(redLED, OUTPUT);
pinMode(yellowLED, OUTPUT);
pinMode(greenLED, OUTPUT);
digitalWrite(ledPin, LOW);
digitalWrite(redLED, LOW);
digitalWrite(yellowLED, LOW);
digitalWrite(greenLED, LOW);

Serial.println("LED initialized!");

// Wait for the serial monitor to open before proceeding
while (!Serial) { delay(10); }

Serial.println("Starting Nano 33 BLE Sense Rev2 Sensor Initialization...");

// Initialize the APDS9960 (Light/Color/Proximity)
// TRAP: Halts the program if the sensor fails to boot
if (!APDS.begin()) {
Serial.println("ERROR: Error initializing APDS9960 sensor!");
while (1) { delay(100); }
}
Serial.println("APDS9960 Light Sensor initialized.");

// Initialize the HS300x (Temperature/Humidity)
// TRAP: Halts the program if the sensor fails to boot
if (!HS300x.begin()) {
Serial.println("ERROR: Error initializing HS300x sensor!");
while (1) { delay(100); }
}
Serial.println("HS3003 Temp/Humidity Sensor initialized.");

Serial.println("Initialization complete. Reading data...");
Serial.println("----------------------------------------");
}

void loop() {
  static int r = 0, g = 0, b = 0, a = 0; 
  static float temperature = 0;
  static float humidity = 0;

  unsigned long currentMillis = millis();

  if (currentMillis - previousMillis >= updateInterval) {
    previousMillis = currentMillis;

    // Update values
    if (APDS.colorAvailable()) {
      APDS.readColor(r, g, b, a);
    }
    temperature = HS300x.readTemperature();
    humidity    = HS300x.readHumidity();

    if (temperature < 30) {
      digitalWrite(redLED, LOW);
      digitalWrite(yellowLED, LOW);
      digitalWrite(greenLED, HIGH);
    }
    else if (temperature >= 30 && temperature < TEMPERATURE_THRESHOLD) {
      digitalWrite(greenLED, LOW);
      digitalWrite(yellowLED, LOW);
      digitalWrite(yellowLED, HIGH);
    }
    else if (temperature >= TEMPERATURE_THRESHOLD) {
      digitalWrite(greenLED, LOW);
      digitalWrite(yellowLED, LOW);
      digitalWrite(redLED, HIGH);
    }
  
    // Logic for sensors
    if (temperature > TEMPERATURE_THRESHOLD) {
      currentLedInterval = 500;
      // play_note(NOTE_RE, 250);
      // play_note(NOTE_RE, 250);
      // play_note(NOTE_RE, 250);
      // play_note(NOTE_SOL_LOW, 500);
      // play_note(NOTE_RE_HIGH, 500);
      // play_note(NOTE_DO_HIGH, 250);
      // play_note(NOTE_SI, 250);
      // play_note(NOTE_LA, 250);
      // play_note(NOTE_SOL, 1000);
      // play_note(NOTE_RE_HIGH, 500);

      // play_note(NOTE_DO, 250);
      // play_note(NOTE_SI_LOW, 250);
      // play_note(NOTE_LA_LOW, 250);
      // play_note(NOTE_SOL, 1000);
      // play_note(NOTE_RE, 500);

      // play_note(NOTE_DO, 250);
      // play_note(NOTE_SI_LOW, 250);
      // play_note(NOTE_DO, 250);
      // play_note(NOTE_LA_LOW, 500);
    }
    if (humidity < 40.0 || humidity > 60.0) {
      currentLedInterval = 300;
      for (int i = 0; i < 10; i++){
      play_note(NOTE_SI, 400);
      play_note(NOTE_SOL, 400);
      }
    }

    Serial.print("[");
    Serial.print("r:"); Serial.print(r); Serial.print(",");
    Serial.print("g:"); Serial.print(g); Serial.print(",");
    Serial.print("b:"); Serial.print(b); Serial.print(",");
    Serial.print("a:"); Serial.print(a); Serial.print(",");
    Serial.print("temp:"); Serial.print(temperature); Serial.print(",");
    Serial.print("hum:"); Serial.print(humidity);
    Serial.println("]"); 
  } 

  if (currentLedInterval > 0) {
    if (currentMillis - ledPreviousMillis >= currentLedInterval) {
      ledPreviousMillis = currentMillis;
      ledState = !ledState;
      digitalWrite(ledPin, ledState);
    }
  } else {
    digitalWrite(ledPin, LOW);
  }
}
