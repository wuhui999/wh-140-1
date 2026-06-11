import os
import unittest
import tempfile
import shutil
from pathlib import Path
import pandas as pd
from boiler_analyzer.config import Config
from boiler_analyzer.loader import DataLoader, BatchProcessor


TEST_DIR = Path(__file__).parent.parent
EXAMPLES_DIR = TEST_DIR / "examples"


class TestDataLoader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Config()
        cls.loader = DataLoader(cls.config)

    def test_load_valid_csv(self):
        path = EXAMPLES_DIR / "boiler_data_a.csv"
        df = self.loader.load_csv(str(path))
        self.assertIsInstance(df, pd.DataFrame)
        self.assertGreater(len(df), 0)
        for col in ["timestamp", "fuel_type", "oxygen_content",
                    "exhaust_temp", "fuel_flow", "steam_flow"]:
            self.assertIn(col, df.columns)

    def test_load_csv_coerces_types(self):
        path = EXAMPLES_DIR / "boiler_data_a.csv"
        df = self.loader.load_csv(str(path))
        self.assertTrue(pd.api.types.is_numeric_dtype(df["oxygen_content"]))
        self.assertTrue(pd.api.types.is_numeric_dtype(df["exhaust_temp"]))
        self.assertTrue(pd.api.types.is_numeric_dtype(df["fuel_flow"]))

    def test_load_csv_nonexistent_raises(self):
        with self.assertRaises(FileNotFoundError):
            self.loader.load_csv("/nonexistent/path/file.csv")

    def test_load_csv_wrong_extension_raises(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"a,b\n1,2\n")
            tmp = f.name
        try:
            with self.assertRaises(ValueError):
                self.loader.load_csv(tmp)
        finally:
            os.unlink(tmp)

    def test_discover_csv_directory(self):
        files = self.loader.discover_csv_files(str(EXAMPLES_DIR), recursive=False)
        self.assertGreater(len(files), 0)
        for f in files:
            self.assertTrue(Path(f).suffix.lower() == ".csv")

    def test_discover_csv_pattern(self):
        pattern = str(EXAMPLES_DIR / "*.csv")
        files = self.loader.discover_csv_files(pattern)
        self.assertGreater(len(files), 0)

    def test_load_multiple_ok(self):
        paths = [
            str(EXAMPLES_DIR / "boiler_data_a.csv"),
            str(EXAMPLES_DIR / "boiler_data_b.csv"),
        ]
        result = self.loader.load_multiple(paths)
        self.assertEqual(len(result["data"]), 2)
        self.assertEqual(len(result["errors"]), 0)

    def test_load_multiple_with_errors(self):
        paths = [
            str(EXAMPLES_DIR / "boiler_data_a.csv"),
            "/nonexistent/file.csv",
        ]
        result = self.loader.load_multiple(paths)
        self.assertEqual(len(result["data"]), 1)
        self.assertEqual(len(result["errors"]), 1)


class TestBatchProcessor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Config()
        cls.processor = BatchProcessor(cls.config)

    def test_process_single(self):
        path = str(EXAMPLES_DIR / "boiler_data_a.csv")
        result = self.processor.process_single(path)
        self.assertIn("file_path", result)
        self.assertIn("original_data", result)
        self.assertIn("analyzed_data", result)
        self.assertIn("validation", result)
        self.assertIn("statistics", result)
        self.assertIsNotNone(result["analyzed_data"])
        self.assertIn("combustion_efficiency", result["analyzed_data"].columns)
        self.assertIn("excess_air_ratio", result["analyzed_data"].columns)

    def test_process_single_validation(self):
        path = str(EXAMPLES_DIR / "boiler_data_a.csv")
        result = self.processor.process_single(path)
        val = result["validation"]
        self.assertIn("total_records", val)
        self.assertIn("is_valid", val)
        self.assertIn("errors", val)
        self.assertIn("warnings", val)

    def test_process_single_statistics(self):
        path = str(EXAMPLES_DIR / "boiler_data_a.csv")
        result = self.processor.process_single(path)
        stats = result["statistics"]
        self.assertIsInstance(stats, dict)
        self.assertIn("combustion_efficiency", stats)
        self.assertIn("excess_air_ratio", stats)
        eff = stats["combustion_efficiency"]
        self.assertIn("mean", eff)
        self.assertIn("min", eff)
        self.assertIn("max", eff)

    def test_process_batch(self):
        paths = [
            str(EXAMPLES_DIR / "boiler_data_a.csv"),
            str(EXAMPLES_DIR / "boiler_data_b.csv"),
        ]
        result = self.processor.process_batch(paths)
        self.assertEqual(result["total_files"], 2)
        self.assertEqual(result["successful_files"], 2)
        self.assertEqual(result["failed_files"], 0)
        self.assertEqual(len(result["files"]), 2)
        self.assertIn("summary", result)

    def test_process_batch_summary(self):
        paths = [
            str(EXAMPLES_DIR / "boiler_data_a.csv"),
            str(EXAMPLES_DIR / "boiler_data_b.csv"),
        ]
        result = self.processor.process_batch(paths)
        s = result["summary"]
        self.assertIn("total_records", s)
        self.assertIn("avg_combustion_efficiency", s)
        self.assertIn("avg_excess_air_ratio", s)
        self.assertIsInstance(s["total_records"], int)
        self.assertGreater(s["total_records"], 0)

    def test_process_batch_with_errors(self):
        paths = [
            str(EXAMPLES_DIR / "boiler_data_a.csv"),
            "/nonexistent/path.csv",
        ]
        result = self.processor.process_batch(paths)
        self.assertEqual(len(result["files"]), 1)
        self.assertEqual(len(result["load_errors"]), 1)
        self.assertEqual(result["failed_files"], 1)

    def test_process_directory(self):
        result = self.processor.process_directory(str(EXAMPLES_DIR))
        self.assertGreater(result["total_files"], 0)
        self.assertGreater(result["summary"]["total_records"], 0)

    def test_aggregated_statistics(self):
        paths = [
            str(EXAMPLES_DIR / "boiler_data_a.csv"),
            str(EXAMPLES_DIR / "boiler_data_b.csv"),
        ]
        result = self.processor.process_batch(paths)
        s = result["summary"]
        self.assertIsNotNone(s["avg_combustion_efficiency"])
        self.assertIsNotNone(s["avg_excess_air_ratio"])
        self.assertGreater(s["avg_combustion_efficiency"], 0)
        self.assertLess(s["avg_combustion_efficiency"], 100)

    def test_abnormal_csv_has_issues(self):
        path = str(EXAMPLES_DIR / "boiler_data_c_abnormal.csv")
        result = self.processor.process_single(path)
        val = result["validation"]
        total_issues = val["critical_count"] + val["error_count"] + val["warning_count"]
        self.assertGreater(total_issues, 0)


if __name__ == "__main__":
    unittest.main()
