import os
import json
import tempfile
import unittest
from pathlib import Path

from click.testing import CliRunner

from boiler_analyzer.cli import cli


PROJECT_ROOT = Path(__file__).parent.parent
EXAMPLES_DIR = PROJECT_ROOT / "examples"
CONFIG_DIR = PROJECT_ROOT / "boiler_analyzer" / "config"


class TestCLIHelp(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_root_help(self):
        result = self.runner.invoke(cli, ["--help"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("工业锅炉", result.output)
        self.assertIn("analyze", result.output)
        self.assertIn("validate", result.output)
        self.assertIn("report", result.output)
        self.assertIn("batch", result.output)

    def test_version(self):
        result = self.runner.invoke(cli, ["--version"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("1.0.0", result.output)

    def test_analyze_help(self):
        result = self.runner.invoke(cli, ["analyze", "--help"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("CSV", result.output)
        self.assertIn("--output", result.output)

    def test_validate_help(self):
        result = self.runner.invoke(cli, ["validate", "--help"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("校验", result.output)
        self.assertIn("--json-output", result.output)

    def test_report_help(self):
        result = self.runner.invoke(cli, ["report", "--help"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("报告", result.output)
        self.assertIn("--format", result.output)

    def test_batch_help(self):
        result = self.runner.invoke(cli, ["batch", "--help"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("批处理", result.output)
        self.assertIn("--summary", result.output)


class TestCLIAnalyze(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        self.good_csv = str(EXAMPLES_DIR / "boiler_data_a.csv")

    def test_analyze_success(self):
        result = self.runner.invoke(cli, ["analyze", self.good_csv])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("已加载", result.output)
        self.assertIn("combustion_efficiency", result.output)
        self.assertIn("excess_air_ratio", result.output)

    def test_analyze_no_preview(self):
        result = self.runner.invoke(
            cli, ["analyze", self.good_csv, "--no-preview"]
        )
        self.assertEqual(result.exit_code, 0)
        self.assertNotIn("分析结果预览", result.output)
        self.assertIn("关键指标汇总", result.output)

    def test_analyze_save_output(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "analyzed.csv"
            result = self.runner.invoke(
                cli, ["analyze", self.good_csv, "-o", str(out_path)]
            )
            self.assertEqual(result.exit_code, 0)
            self.assertTrue(out_path.exists())
            content = out_path.read_text(encoding="utf-8-sig")
            self.assertIn("combustion_efficiency", content)
            self.assertIn("excess_air_ratio", content)

    def test_analyze_nonexistent_file(self):
        result = self.runner.invoke(
            cli, ["analyze", "/definitely/nonexistent/path.csv"]
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertTrue(
            "加载文件失败" in result.output
            or "does not exist" in result.output.lower()
            or result.exit_code != 0
        )


class TestCLIValidate(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        self.good_csv = str(EXAMPLES_DIR / "boiler_data_a.csv")
        self.abnormal_csv = str(EXAMPLES_DIR / "boiler_data_c_abnormal.csv")

    def test_validate_valid_file(self):
        result = self.runner.invoke(cli, ["validate", self.good_csv])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("校验报告", result.output)
        self.assertIn("✓ 通过", result.output)

    def test_validate_invalid_file_exit_code(self):
        result = self.runner.invoke(cli, ["validate", self.abnormal_csv])
        self.assertEqual(result.exit_code, 2)
        self.assertIn("✗ 未通过", result.output)

    def test_validate_shows_issues(self):
        result = self.runner.invoke(cli, ["validate", self.abnormal_csv])
        self.assertIn("问题明细", result.output)
        self.assertIn("UNKNOWN", result.output.upper() or "")
        self.assertIn("严重异常", result.output)

    def test_validate_abnormal_conditions_displayed(self):
        result = self.runner.invoke(cli, ["validate", self.good_csv])
        self.assertIn("警告", result.output)

    def test_validate_json_output(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "val.json"
            result = self.runner.invoke(
                cli, ["validate", self.good_csv, "-j", str(out)]
            )
            self.assertEqual(result.exit_code, 0)
            self.assertTrue(out.exists())
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertIn("total_records", data)
            self.assertIn("is_valid", data)
            self.assertTrue(data["is_valid"])

    def test_validate_column_units_declared_ok(self):
        csv_path = str(EXAMPLES_DIR / "boiler_data_with_units.csv")
        result = self.runner.invoke(cli, ["validate", csv_path])
        self.assertEqual(result.exit_code, 0)

    def test_validate_column_units_mismatch(self):
        csv_path = str(EXAMPLES_DIR / "boiler_data_bad_units.csv")
        result = self.runner.invoke(cli, ["validate", csv_path])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("单位声明不一致", result.output)

    def test_validate_nonexistent_file(self):
        result = self.runner.invoke(
            cli, ["validate", "/does/not/exist.csv"]
        )
        self.assertNotEqual(result.exit_code, 0)


class TestCLIReport(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        self.good_csv = str(EXAMPLES_DIR / "boiler_data_a.csv")

    def test_report_markdown_single_file(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "rep.md"
            result = self.runner.invoke(
                cli, ["report", self.good_csv, "-o", str(out)]
            )
            self.assertEqual(result.exit_code, 0)
            self.assertTrue(out.exists())
            content = out.read_text(encoding="utf-8")
            self.assertIn("# 工业锅炉运行数据分析报告", content)
            self.assertIn("汇总统计", content)
            self.assertIn("boiler_data_a.csv", content)

    def test_report_markdown_directory(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "summary.md"
            result = self.runner.invoke(
                cli, ["report", str(EXAMPLES_DIR), "-o", str(out)]
            )
            self.assertEqual(result.exit_code, 0)
            self.assertTrue(out.exists())
            content = out.read_text(encoding="utf-8")
            self.assertIn("处理文件数", content)

    def test_report_json_format(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "rep.json"
            result = self.runner.invoke(
                cli, ["report", self.good_csv, "-o", str(out), "-f", "json"]
            )
            self.assertEqual(result.exit_code, 0)
            self.assertTrue(out.exists())
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertIn("generated_at", data)
            self.assertIn("files", data)
            self.assertIn("summary", data)

    def test_report_json_with_data(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "detailed.json"
            result = self.runner.invoke(
                cli, ["report", self.good_csv, "-o", str(out),
                       "-f", "json", "--include-data"]
            )
            self.assertEqual(result.exit_code, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            for f in data["files"]:
                self.assertIn("data", f)

    def test_report_missing_output(self):
        with tempfile.TemporaryDirectory() as td:
            invalid_path = str(Path(td) / "nonexistent_dir" / "rep.md")
            result = self.runner.invoke(
                cli, ["report", self.good_csv, "-o", invalid_path]
            )
            self.assertEqual(result.exit_code, 0)

    def test_report_abnormal_conditions_in_md(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "rep.md"
            self.runner.invoke(
                cli, ["report", self.good_csv, "-o", str(out)]
            )
            content = out.read_text(encoding="utf-8")
            self.assertIn("异常判定规则", content)
            self.assertIn("低氧燃烧", content)
            self.assertIn("排烟温度过高", content)


class TestCLIBatch(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        self.pattern = str(EXAMPLES_DIR / "boiler_data_a.csv")

    def test_batch_single_pattern(self):
        result = self.runner.invoke(cli, ["batch", self.pattern])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("批处理汇总", result.output)
        self.assertIn("文件名", result.output)

    def test_batch_multiple_patterns(self):
        p1 = str(EXAMPLES_DIR / "boiler_data_a.csv")
        p2 = str(EXAMPLES_DIR / "boiler_data_b.csv")
        result = self.runner.invoke(cli, ["batch", p1, p2])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("boiler_data_a.csv", result.output)
        self.assertIn("boiler_data_b.csv", result.output)

    def test_batch_summary_output(self):
        with tempfile.TemporaryDirectory() as td:
            s = Path(td) / "sum.md"
            result = self.runner.invoke(
                cli, ["batch", self.pattern, "-s", str(s)]
            )
            self.assertEqual(result.exit_code, 0)
            self.assertTrue(s.exists())
            self.assertIn("报告已生成", result.output)

    def test_batch_report_dir(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td) / "reports"
            result = self.runner.invoke(
                cli, ["batch", self.pattern, "-r", str(r)]
            )
            self.assertEqual(result.exit_code, 0)
            self.assertTrue(r.is_dir())
            md_files = list(r.glob("*.md"))
            self.assertGreater(len(md_files), 0)

    def test_batch_fail_on_error_with_abnormal(self):
        abnormal = str(EXAMPLES_DIR / "boiler_data_c_abnormal.csv")
        result = self.runner.invoke(
            cli, ["batch", abnormal, "--fail-on-error"]
        )
        self.assertEqual(result.exit_code, 2)

    def test_batch_abnormal_without_fail_flag(self):
        abnormal = str(EXAMPLES_DIR / "boiler_data_c_abnormal.csv")
        result = self.runner.invoke(cli, ["batch", abnormal])
        self.assertEqual(result.exit_code, 0)

    def test_batch_no_match_exits(self):
        result = self.runner.invoke(
            cli, ["batch", "/no/match/here/*.csv"]
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("未找到任何CSV文件", result.output)


class TestCLIConfig(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        self.good_csv = str(EXAMPLES_DIR / "boiler_data_a.csv")

    def test_analyze_with_yaml_config(self):
        yaml_cfg = str(CONFIG_DIR / "default.yaml")
        result = self.runner.invoke(
            cli, ["-c", yaml_cfg, "analyze", self.good_csv, "--no-preview"]
        )
        self.assertEqual(result.exit_code, 0)

    def test_analyze_with_json_config(self):
        json_cfg = str(CONFIG_DIR / "default.json")
        self.assertTrue(Path(json_cfg).exists())
        result = self.runner.invoke(
            cli, ["-c", json_cfg, "analyze", self.good_csv, "--no-preview"]
        )
        self.assertEqual(result.exit_code, 0)

    def test_validate_with_json_config(self):
        json_cfg = str(CONFIG_DIR / "default.json")
        result = self.runner.invoke(
            cli, ["-c", json_cfg, "validate", self.good_csv]
        )
        self.assertEqual(result.exit_code, 0)


if __name__ == "__main__":
    unittest.main()
