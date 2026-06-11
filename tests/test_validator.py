import unittest
import pandas as pd
from boiler_analyzer.config import Config
from boiler_analyzer.validator import Validator


class TestValidator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Config()
        cls.validator = Validator(cls.config)

    def test_validate_schema_ok(self):
        columns = [
            "timestamp", "fuel_type", "oxygen_content",
            "exhaust_temp", "fuel_flow", "steam_flow",
            "load_rate", "feedwater_temp"
        ]
        errors = self.validator.validate_schema(columns)
        self.assertEqual(len(errors), 0)

    def test_validate_schema_missing_required(self):
        columns = ["timestamp", "fuel_type", "oxygen_content"]
        errors = self.validator.validate_schema(columns)
        missing_fields = [e.field for e in errors]
        self.assertIn("exhaust_temp", missing_fields)
        self.assertIn("fuel_flow", missing_fields)
        self.assertIn("steam_flow", missing_fields)

    def test_validate_schema_unknown_field_warning(self):
        columns = [
            "timestamp", "fuel_type", "oxygen_content",
            "exhaust_temp", "fuel_flow", "steam_flow",
            "weird_field"
        ]
        errors = self.validator.validate_schema(columns)
        warns = [e for e in errors if e.severity == "warning"]
        self.assertTrue(any("weird_field" in e.field for e in warns))

    def test_validate_fuel_type_valid(self):
        errors = self.validator.validate_fuel_type("bituminous_coal", 0)
        self.assertEqual(len(errors), 0)
        errors = self.validator.validate_fuel_type("natural_gas", 1)
        self.assertEqual(len(errors), 0)
        errors = self.validator.validate_fuel_type("anthracite", 2)
        self.assertEqual(len(errors), 0)
        errors = self.validator.validate_fuel_type("diesel", 3)
        self.assertEqual(len(errors), 0)
        errors = self.validator.validate_fuel_type("biomass", 4)
        self.assertEqual(len(errors), 0)

    def test_validate_fuel_type_invalid(self):
        errors = self.validator.validate_fuel_type("unknown_fuel", 5)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].severity, "error")
        errors = self.validator.validate_fuel_type("", 6)
        self.assertEqual(len(errors), 1)

    def test_validate_numeric_field_valid(self):
        errors = self.validator.validate_numeric_field(
            "oxygen_content", 5.5, 0, 0, 21
        )
        self.assertEqual(len(errors), 0)

    def test_validate_numeric_field_out_of_range(self):
        errors = self.validator.validate_numeric_field(
            "oxygen_content", 25.0, 0, 0, 21
        )
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].severity, "error")

    def test_validate_numeric_field_missing_required(self):
        errors = self.validator.validate_numeric_field(
            "oxygen_content", None, 0
        )
        self.assertEqual(len(errors), 1)
        self.assertIn("缺失值", errors[0].message)

    def test_validate_numeric_field_non_numeric(self):
        errors = self.validator.validate_numeric_field(
            "oxygen_content", "abc", 0
        )
        self.assertEqual(len(errors), 1)
        self.assertIn("无效", errors[0].message)

    def test_validate_threshold_critical_high(self):
        errors = self.validator.validate_threshold(
            "exhaust_temp", 280.0, 0
        )
        criticals = [e for e in errors if e.severity == "critical"]
        self.assertTrue(len(criticals) >= 1)

    def test_validate_threshold_warning_high(self):
        errors = self.validator.validate_threshold(
            "exhaust_temp", 235.0, 0
        )
        warns = [e for e in errors if e.severity == "warning"]
        self.assertTrue(len(warns) >= 1)

    def test_validate_threshold_ok(self):
        errors = self.validator.validate_threshold(
            "exhaust_temp", 180.0, 0
        )
        self.assertEqual(len(errors), 0)

    def test_validate_threshold_oxygen_low_warning(self):
        errors = self.validator.validate_threshold(
            "oxygen_content", 2.5, 0
        )
        warns = [e for e in errors if e.severity == "warning"]
        self.assertTrue(len(warns) >= 1)

    def test_validate_record_normal(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 5.0,
            "exhaust_temp": 180.0,
            "fuel_flow": 1300.0,
            "steam_flow": 19.0,
            "load_rate": 85.0,
            "co_content": 80.0,
        }
        issues = self.validator.validate_record(record, 0, with_analysis=True)
        criticals = [i for i in issues if i.severity == "critical"]
        errs = [i for i in issues if i.severity == "error"]
        self.assertEqual(len(criticals), 0)
        self.assertEqual(len(errs), 0)

    def test_validate_record_with_abnormal_values(self):
        record = {
            "fuel_type": "bituminous_coal",
            "oxygen_content": 9.0,
            "exhaust_temp": 235.0,
            "fuel_flow": 1300.0,
            "steam_flow": 19.0,
            "load_rate": 85.0,
        }
        issues = self.validator.validate_record(record, 0, with_analysis=True)
        severities = [i.severity for i in issues]
        self.assertIn("warning", severities)

    def test_validate_dataframe_normal(self):
        df = pd.DataFrame([
            {
                "timestamp": "2026-06-01 08:00",
                "fuel_type": "bituminous_coal",
                "oxygen_content": 5.2,
                "exhaust_temp": 175.5,
                "fuel_flow": 1250.0,
                "steam_flow": 18.5,
                "load_rate": 82.0,
                "feedwater_temp": 105.0,
            },
            {
                "timestamp": "2026-06-01 09:00",
                "fuel_type": "bituminous_coal",
                "oxygen_content": 4.8,
                "exhaust_temp": 182.0,
                "fuel_flow": 1380.0,
                "steam_flow": 20.1,
                "load_rate": 88.0,
                "feedwater_temp": 104.5,
            },
        ])
        result = self.validator.validate_dataframe(df)
        self.assertEqual(result["total_records"], 2)
        self.assertEqual(result["critical_count"], 0)
        self.assertEqual(result["error_count"], 0)

    def test_validate_dataframe_with_issues(self):
        df = pd.DataFrame([
            {
                "timestamp": "2026-06-01 08:00",
                "fuel_type": "bituminous_coal",
                "oxygen_content": 5.0,
                "exhaust_temp": 180.0,
                "fuel_flow": 1300.0,
                "steam_flow": 19.0,
            },
            {
                "timestamp": "2026-06-01 09:00",
                "fuel_type": "unknown_type",
                "oxygen_content": 22.0,
                "exhaust_temp": 300.0,
                "fuel_flow": None,
                "steam_flow": 20.0,
            },
        ])
        result = self.validator.validate_dataframe(df, with_analysis=False)
        self.assertGreater(result["error_count"], 0)
        self.assertFalse(result["is_valid"])

    def test_validate_efficiency_low_warning(self):
        threshold = self.config.get_threshold("combustion_efficiency", "warning_min")
        if threshold is not None:
            record = {
                "fuel_type": "biomass",
                "oxygen_content": 15.0,
                "exhaust_temp": 260.0,
                "fuel_flow": 2500.0,
                "steam_flow": 10.0,
                "load_rate": 40.0,
            }
            issues = self.validator.validate_record(record, 0, with_analysis=True)
            fields = [i.field for i in issues]
            self.assertIn("combustion_efficiency", fields)
            efficiency_issues = [i for i in issues if i.field == "combustion_efficiency"]
            self.assertGreater(len(efficiency_issues), 0)


if __name__ == "__main__":
    unittest.main()
