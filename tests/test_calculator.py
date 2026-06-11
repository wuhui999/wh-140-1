import unittest
from boiler_analyzer.config import Config
from boiler_analyzer.calculator import Calculator


class TestCalculator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Config()
        cls.calculator = Calculator(cls.config)

    def test_excess_air_ratio_normal(self):
        alpha = self.calculator.calculate_excess_air_ratio(5.0)
        self.assertAlmostEqual(alpha, 1.3125, places=4)
        self.assertGreater(alpha, 1.0)

    def test_excess_air_ratio_zero(self):
        alpha = self.calculator.calculate_excess_air_ratio(0.0)
        self.assertEqual(alpha, 1.0)

    def test_excess_air_ratio_high(self):
        alpha = self.calculator.calculate_excess_air_ratio(10.5)
        expected = 21.0 / (21.0 - 10.5)
        self.assertAlmostEqual(alpha, expected, places=4)

    def test_theoretical_air_bituminous(self):
        fuel = self.config.get_fuel_property("bituminous_coal")
        V0 = self.calculator.calculate_theoretical_air(fuel)
        self.assertGreater(V0, 0)
        self.assertLess(V0, 15)

    def test_theoretical_air_natural_gas(self):
        fuel = self.config.get_fuel_property("natural_gas")
        V0 = self.calculator.calculate_theoretical_air(fuel)
        self.assertGreater(V0, 0)

    def test_combustion_efficiency_normal(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 5.0,
            "exhaust_temp": 180.0,
            "fuel_flow": 1300.0,
            "steam_flow": 19.0,
            "load_rate": 85.0,
            "ambient_temp": 25.0,
            "co_content": 80.0,
        }
        eff = self.calculator.calculate_combustion_efficiency(record)
        self.assertGreater(eff, 70)
        self.assertLess(eff, 100)

    def test_combustion_efficiency_low_oxygen(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 2.0,
            "exhaust_temp": 230.0,
            "fuel_flow": 1500.0,
            "steam_flow": 20.0,
            "load_rate": 95.0,
        }
        eff = self.calculator.calculate_combustion_efficiency(record)
        self.assertGreater(eff, 50)
        self.assertLess(eff, 100)

    def test_combustion_efficiency_high_oxygen(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 10.0,
            "exhaust_temp": 150.0,
            "fuel_flow": 900.0,
            "steam_flow": 13.0,
            "load_rate": 60.0,
        }
        eff = self.calculator.calculate_combustion_efficiency(record)
        self.assertGreater(eff, 60)
        self.assertLess(eff, 100)

    def test_so2_emission_coal(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 5.0,
            "exhaust_temp": 180.0,
            "fuel_flow": 1300.0,
            "steam_flow": 19.0,
        }
        so2 = self.calculator.calculate_so2_emission(record)
        self.assertGreater(so2, 0)

    def test_so2_emission_natural_gas_low(self):
        record = {
            "fuel_type": "natural_gas",
            "oxygen_content": 4.0,
            "exhaust_temp": 130.0,
            "fuel_flow": 900.0,
            "steam_flow": 26.0,
        }
        so2 = self.calculator.calculate_so2_emission(record)
        self.assertGreater(so2, 0)
        self.assertLess(so2, 50)

    def test_nox_emission_normal(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 5.0,
            "exhaust_temp": 180.0,
        }
        nox = self.calculator.calculate_nox_emission(record)
        self.assertGreater(nox, 0)

    def test_nox_emission_high_temp(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 4.0,
            "exhaust_temp": 250.0,
        }
        nox = self.calculator.calculate_nox_emission(record)
        self.assertGreater(nox, 0)

    def test_co_emission_with_co_content(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 5.0,
            "exhaust_temp": 180.0,
            "co_content": 80.0,
        }
        co = self.calculator.calculate_co_emission(record)
        self.assertAlmostEqual(co, 100.0, places=1)

    def test_co_emission_inferred_low_alpha(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 2.5,
            "exhaust_temp": 220.0,
        }
        co = self.calculator.calculate_co_emission(record)
        self.assertGreater(co, 100)

    def test_dust_emission_coal(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 5.0,
            "exhaust_temp": 180.0,
            "fuel_flow": 1300.0,
            "steam_flow": 19.0,
        }
        dust = self.calculator.calculate_dust_emission(record)
        self.assertGreater(dust, 0)

    def test_dust_emission_gas_near_zero(self):
        record = {
            "fuel_type": "natural_gas",
            "oxygen_content": 4.0,
            "exhaust_temp": 130.0,
            "fuel_flow": 900.0,
            "steam_flow": 26.0,
        }
        dust = self.calculator.calculate_dust_emission(record)
        self.assertAlmostEqual(dust, 0, places=4)

    def test_heat_input_calculation(self):
        record = {
            "fuel_type": "bituminous_coal",
            "fuel_flow": 1000.0,
            "oxygen_content": 5.0,
            "exhaust_temp": 180.0,
        }
        heat_in = self.calculator.calculate_heat_input(record)
        expected = 1000.0 * 23000.0
        self.assertEqual(heat_in, expected)

    def test_analyze_record_has_fields(self):
        record = {
            "timestamp": "2026-06-01 10:00:00",
            "fuel_type": "bituminous_coal",
            "oxygen_content": 5.2,
            "exhaust_temp": 175.5,
            "fuel_flow": 1250.0,
            "steam_flow": 18.5,
            "load_rate": 82.0,
            "feedwater_temp": 105.0,
        }
        result = self.calculator.analyze_record(record)
        for field in [
            "excess_air_ratio", "combustion_efficiency",
            "so2_emission", "nox_emission", "co_emission",
            "dust_emission", "heat_input", "heat_output",
        ]:
            self.assertIn(field, result)

    def test_analyze_record_values_non_negative(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 6.0,
            "exhaust_temp": 170.0,
            "fuel_flow": 1100.0,
            "steam_flow": 16.5,
            "load_rate": 75.0,
            "co_content": 60.0,
        }
        result = self.calculator.analyze_record(record)
        self.assertGreaterEqual(result["combustion_efficiency"], 0)
        self.assertGreaterEqual(result["so2_emission"], 0)
        self.assertGreaterEqual(result["nox_emission"], 0)
        self.assertGreaterEqual(result["co_emission"], 0)
        self.assertGreaterEqual(result["dust_emission"], 0)
        self.assertLessEqual(result["combustion_efficiency"], 100)


if __name__ == "__main__":
    unittest.main()
