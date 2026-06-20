import os
import asyncio
from bleak import BleakClient, BleakScanner


class SensorReceiver:
    def __init__(self):
        self.bluetooth_address = os.environ.get("BLUETOOTH_ADDRESS", None)

        self.light_uuid = os.environ.get("LIGHT_UUID", "2C3B")
        self.temperature_uuid = os.environ.get("TEMPERATURE_UUID", "2A6E")
        self.humidity_uuid = os.environ.get("HUMIDITY_UUID", "2A6F")

    async def init_ble_connection(self, name: str = "NanoSensors"):
        # Scan for available bluetooth devices
        device = await BleakScanner.find_device_by_name(name, timeout=10.0)

        if device is not None:
            return device.address
        
        else:
            return f"Device {name} not found."

    async def get_client(self):
        if not self.bluetooth_address:
            self.bluetooth_address = await self.init_ble_connection()

        return BleakClient(self.bluetooth_address, pair=True)

    async def receive_data(self) -> str:
        """
        Receives data from the BLE device based on the specified type (light, temperature, humidity).
        
        Returns:
            str: The received data as a string.
        """
        
        async with await self.get_client() as client:
            try:
                await client.connect()

                light_data = await client.read_gatt_char(self.light_uuid)
                temperature_data = await client.read_gatt_char(self.temperature_uuid)
                humidity_data = await client.read_gatt_char(self.humidity_uuid)

                ambient_light = light_data.decode('utf-8')
                temperature = temperature_data.decode('utf-8')
                humidity = humidity_data.decode('utf-8')

                print(f"Received Light Data: {ambient_light}")
                print(f"Received Temperature Data: {temperature}")
                print(f"Received Humidity Data: {humidity}")

            except Exception as e:
                print(f"Exception during BLE: {e}")


async def main():
    receiver = SensorReceiver()
    await receiver.receive_data()


if __name__ == "__main__":
    asyncio.run(main())