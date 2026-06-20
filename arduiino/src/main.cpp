#include <ArduinoBLE.h>
#include <Arduino_APDS9960.h> // Library for Light/Color/Gesture
#include <Arduino_HS300x.h>   // Library for Temperature/Humidity (Rev2 specific)
#include "led.h"             // Simple LED control functions

BLEService sensorService("19B10000-E8F2-537E-4F6C-D104768A1214");
BLEIntCharacteristic lightCharacteristic("19B10001-E8F2-537E-4F6C-D104768A1214", BLERead | BLENotify);
BLEShortCharacteristic temperatureCharacteristic("2A6E", BLERead | BLENotify);
BLEShortCharacteristic humidityCharacteristic("2A6F", BLERead | BLENotify);

void setup() {
// Initialize Serial communication
Serial.begin(115200);
led_init(LED_BUILTIN);

Serial.println("LED initialized!");

// Wait for the serial monitor to open before proceeding
while (!Serial) { delay(10); }

Serial.println("Starting Nano 33 BLE Sense Rev2 Sensor Initialization...");

if (!BLE.begin()) {
    Serial.println("ERROR: Starting Bluetooth Low Energy module failed!");
    while (1) { delay(100); }
  }

// Configure BLE name and service
BLE.setLocalName("NanoService"); // The name that will show up on your phone
BLE.setAdvertisedService(sensorService); // Tell devices what kind of service we offer

sensorService.addCharacteristic(lightCharacteristic); // Attach the light data container to the service
sensorService.addCharacteristic(temperatureCharacteristic); // Attach the temperature data container to the service
sensorService.addCharacteristic(humidityCharacteristic); // Attach the humidity data container to the service
BLE.addService(sensorService); // Add the complete service to the BLE hardware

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

// Set initial values for characteristics
lightCharacteristic.writeValue(0);
temperatureCharacteristic.writeValue(0);
humidityCharacteristic.writeValue(0);

BLE.advertise();
  Serial.println("BLE Active! Waiting for a smartphone to connect...");
  Serial.println("----------------------------------------");

Serial.println("Initialization complete. Reading data...");
Serial.println("----------------------------------------");
}

void loop() {
BLEDevice central = BLE.central();

if (central) {
  Serial.print("Connected to smartphone MAC: ");
  Serial.println(central.address());

  // --- 1. READ LIGHT AND COLOR DATA ---
  // Check if new light/color data is available to read
  if (APDS.colorAvailable()) {
  int r, g, b, a;

  // Read Red, Green, Blue, and Ambient Light (a)
  APDS.readColor(r, g, b, a);

  Serial.print("Ambient Light: ");
  Serial.print(a);
  Serial.print(" | RGB: ");
  Serial.print(r); Serial.print(",");
  Serial.print(g); Serial.print(",");
  Serial.print(b); Serial.print("\t");

  if (a < 30) {
    led_on(LED_BUILTIN);
  } else {
    led_off(LED_BUILTIN);
  };
  lightCharacteristic.writeValue(a);

  }

  // --- 2. READ TEMPERATURE AND HUMIDITY DATA ---
  // Read temperature in Celsius
  float temperature = HS300x.readTemperature();
  // Read relative humidity percentage
  float humidity    = HS300x.readHumidity();

  temperatureCharacteristic.writeValue((short)temperature);
  humidityCharacteristic.writeValue((short)humidity);

  Serial.print("|| Temp: ");
  Serial.print(temperature);
  Serial.print(" C | Hum: ");
  Serial.print(humidity);
  Serial.println(" %");

  // Wait 1 second before the next reading
  delay(1000);
}

}