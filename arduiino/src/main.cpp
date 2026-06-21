#include <Arduino.h>
#include <Arduino_APDS9960.h> // Light/Color/Proximity
#include <Arduino_HS300x.h>   // Temperature/Humidity (Rev2)

// Device: Arduino Nano 33 BLE Sense Rev2 — sensor reporter + safety actuator.
//
// Two jobs, both over the single USB serial line (BLE was dropped; the Raspberry
// Pi talks to us over USB):
//   1) OUT: print one sensor line per second for the Pi:
//          [r:..,g:..,b:..,a:..,temp:..,hum:..]
//   2) IN : listen for a one-line MODE command from the Pi and render it on the
//          LED traffic light + KY-006 buzzer:
//          "M:OK"     -> green,  silent           (PPE compliant / all clear)
//          "M:BREACH" -> red solid, silent        (PPE violation seen by vision)
//          "M:SOS"    -> red blinking + buzzer     (fallen worker — locator beacon)
//
// The Pi's vision brain decides the mode (it sees PPE/falls); the Nano only
// renders it. A local thermal fail-safe still fires the alarm on a real over-temp
// even if the Pi is offline, so the light is never silently wrong.

const float FLAME_TEMP_C = 45.0;   // local thermal fail-safe (matches rover_paths.FLAME_TEMP_C)

// Output pins (unchanged from the traffic-light wiring)
const int buzzer    = 12;
const int redLED    = 11;
const int yellowLED = 10;
const int greenLED  = 9;

enum Mode { MODE_OK, MODE_BREACH, MODE_SOS };
Mode mode = MODE_OK;               // default until the Pi says otherwise

unsigned long previousMillis = 0;
const long updateInterval = 1000;  // sensor print cadence (ms)

// Constants
const int TEMPERATURE_THRESHOLD = 50;

// Output pins
int ledPin = LED_BUILTIN;
int buzzer = 12;
int redLED = 11;
int yellowLED = 10;
int greenLED = 9;

float temperature = 0, humidity = 0;

void allLedsOff() {
  digitalWrite(redLED, LOW);
  digitalWrite(yellowLED, LOW);
  digitalWrite(greenLED, LOW);
}

void setup() {
  Serial.begin(115200);
  pinMode(redLED, OUTPUT);
  pinMode(yellowLED, OUTPUT);
  pinMode(greenLED, OUTPUT);
  pinMode(buzzer, OUTPUT);
  allLedsOff();

  // Don't block forever waiting for a serial monitor — the Pi opens the port
  // shortly after boot. Give it up to 3s, then proceed regardless.
  unsigned long t0 = millis();
  while (!Serial && millis() - t0 < 3000) { delay(10); }

  Serial.println("Starting Nano 33 BLE Sense Rev2 Sensor Initialization...");
  if (!APDS.begin()) { Serial.println("ERROR: APDS9960 init failed!"); while (1) delay(100); }
  Serial.println("APDS9960 Light Sensor initialized.");
  if (!HS300x.begin()) { Serial.println("ERROR: HS300x init failed!"); while (1) delay(100); }
  Serial.println("HS3003 Temp/Humidity Sensor initialized.");
  Serial.println("Initialization complete. Reading data...");
  Serial.println("----------------------------------------");
}

// Parse one-line commands from the Pi: "M:OK" | "M:BREACH" | "M:SOS".
// Unknown lines are ignored, so a noisy port can never wedge the actuators.
void readCommand() {
  while (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd == "M:OK")          mode = MODE_OK;
    else if (cmd == "M:BREACH") mode = MODE_BREACH;
    else if (cmd == "M:SOS")    mode = MODE_SOS;
  }
}

// Render the current mode on the LEDs + buzzer. Fully non-blocking (no delay()),
// so the sensor stream never stalls.
void renderActuators(unsigned long now) {
  // Local thermal fail-safe: a genuine over-temp escalates to the alarm even if
  // the Pi never sends a command (e.g. vision/telemetry down).
  bool thermal = temperature >= FLAME_TEMP_C;
  Mode m = (thermal && mode == MODE_OK) ? MODE_SOS : mode;

  if (m == MODE_OK) {
    allLedsOff();
    digitalWrite(greenLED, HIGH);
    noTone(buzzer);
  } else if (m == MODE_BREACH) {
    allLedsOff();
    digitalWrite(redLED, HIGH);          // solid red on PPE breach
    noTone(buzzer);
  } else {                               // MODE_SOS — blinking red + buzzer beacon
    if (now - blinkPrev >= 400) {
      blinkPrev = now;
      blinkOn = !blinkOn;
      allLedsOff();
      digitalWrite(redLED, blinkOn ? HIGH : LOW);
      if (blinkOn) tone(buzzer, 880);    // KY-006 is passive — needs a frequency
      else         noTone(buzzer);
    }
  }
}

void loop() {
  static int r = 0, g = 0, b = 0, a = 0; 
  static float temperature = 0;
  static float humidity = 0;

  unsigned long currentMillis = millis();

  if (currentMillis - previousMillis >= updateInterval) {
    previousMillis = currentMillis;

    int r = 0, g = 0, b = 0, a = 0;
    if (APDS.colorAvailable()) APDS.readColor(r, g, b, a);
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

  renderActuators(now);                  // drive LED + buzzer every loop (non-blocking)
}
