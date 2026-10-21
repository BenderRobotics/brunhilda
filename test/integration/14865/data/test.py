import unittest
import enum

class Connectors(enum.Enum):
    POWER_IN = "CN1_POWER"
    COMMUNICATION = "CN2_CANBUS"
    SENSOR_A = "CN3_TEMP"

class TestHardwareConnectors(unittest.TestCase):
    
    def test_connector_initialization(self):
        """
        @test-id: connector
        @spec: req-01
        """
        for connector in Connectors:
            with self.subTest(connector=connector):
                self.assertTrue(False)
