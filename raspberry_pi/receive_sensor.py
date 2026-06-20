import asyncio
from bleak import BleakClient, BleakScanner


class SensorReceiver:
    def __init__(self):
        self.bluetooth_address = None
        print(f"Initialized Bluetooth Address: {self.bluetooth_address}")

        # NOTE: these UUIDs must match the ones used on the Arduino BLE peripheral
        # Service UUID: 19B10000-E8F2-537E-4F6C-D104768A1214
        # Characteristic UUIDs (as implemented in `main.cpp`):
        #  - light:       19B10001-E8F2-537E-4F6C-D104768A1214
        #  - temperature: 19B10002-E8F2-537E-4F6C-D104768A1214
        #  - humidity:    19B10003-E8F2-537E-4F6C-D104768A1214
        self.light_uuid = "19B10001-E8F2-537E-4F6C-D104768A1214"
        self.temperature_uuid = "19B10002-E8F2-537E-4F6C-D104768A1214"
        self.humidity_uuid = "19B10003-E8F2-537E-4F6C-D104768A1214"

    async def init_ble_connection(self, name: str = "NanoSensors"):
        # Scan for available bluetooth devices
        device = await BleakScanner.find_device_by_name(name, timeout=10.0)

        if device is not None:
            print(f"Device found by name: {name}")
            return device.address
        
        else:
            print(f"Device {name} not found.")
            return None

    async def get_client(self) -> BleakClient:
        if not self.bluetooth_address:
            self.bluetooth_address = await self.init_ble_connection()
            print(f"Found bluetooth address: {self.bluetooth_address}")

        if not self.bluetooth_address:
            raise RuntimeError("Bluetooth device address not found; cannot create client")

        self.client = BleakClient(self.bluetooth_address, pair=True)

        return self.client

    async def receive_data(self) -> str:
        """
        Receives data from the BLE device based on the specified type (light, temperature, humidity).
        
        Returns:
            str: The received data as a string.
        """
        try:
            await self.get_client()

        except Exception as e:
            print(f"Exception during BLE client initialization: {e}")

        try:
            print("Connecting to BLE device...")
            await self.client.connect()
            print("Connected to BLE device.")


            # Read the custom characteristics (Arduino sends LE values)
            light_data = await self.client.read_gatt_char(self.light_uuid)
            temperature_data = await self.client.read_gatt_char(self.temperature_uuid)
            humidity_data = await self.client.read_gatt_char(self.humidity_uuid)

            # Parse values. Temperature/humidity are sent as signed 16-bit values
            # representing the value multiplied by 100 (centi-units).
            ambient_light = int.from_bytes(light_data, byteorder='little', signed=False)
            temperature = int.from_bytes(temperature_data, byteorder='little', signed=True) / 100.0
            humidity = int.from_bytes(humidity_data, byteorder='little', signed=True) / 100.0

            print(f"Received Light Data: {ambient_light}")
            print(f"Received Temperature Data: {temperature} °C")
            print(f"Received Humidity Data: {humidity} %")

            await self.client.disconnect()

        except Exception as e:
            print(f"Exception during BLE: {e}")


async def main():
    receiver = SensorReceiver()
    await receiver.receive_data()


if __name__ == "__main__":
    asyncio.run(main())