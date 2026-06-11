import os
import unittest
import json
import tempfile
from pathlib import Path

from boiler_analyzer.config import Config
from boiler_analyzer.loader import BatchProcessor
from boiler_analyzer.reporter import Reporter


TEST_DIR = Path(__file__).parent.parent
EXAMPLES_DIR = TEST_DIR / "examples"


class TestReporter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Config()
        cls.processor = BatchProcessor(cls.config)
        cls.reporter = Reporter(cls.config)
        paths = [
            str(EXAMPLES_DIR / "boiler_data_a.csv"),
            str(EXAMPLES_DIR / "boiler_data_b.csv"),
        ]
        cls.batch_result = cls.processor.process_batch(paths)

    def test_generate_markdown_not_empty(self):
        md = self.reporter.generate_markdown(self.batch_result)
        self.assertIsInstance(md, str)
        self.assertGreater(len(md), 100)

    def test_generate_markdown_has_headers(self):
        md = self.reporter.generate_markdown(self.batch_result)
        self.assertIn("# 工业锅炉运行数据分析报告", md)
        self.assertIn("## 一、汇总统计", md)
        self.assertIn("## 三、各文件分析详情", md)
        self.assertIn("## 四、配置阈值参考", md)

    def test_generate_markdown_contains_summary(self):
        md = self.reporter.generate_markdown(self.batch_result)
        self.assertIn("处理文件数", md)
        self.assertIn("总采样记录数", md)
        self.assertIn("平均燃烧效率", md)

    def test_generate_markdown_each_file(self):
        md = self.reporter.generate_markdown(self.batch_result)
        self.assertIn("boiler_data_a.csv", md)
        self.assertIn("boiler_data_b.csv", md)

    def test_generate_markdown_table_pipes(self):
        md = self.reporter.generate_markdown(self.batch_result)
        self.assertIn("|", md)

    def test_generate_json_valid(self):
        j = self.reporter.generate_json(self.batch_result)
        parsed = json.loads(j)
        self.assertIsInstance(parsed, dict)

    def test_generate_json_has_keys(self):
        j = self.reporter.generate_json(self.batch_result)
        parsed = json.loads(j)
        for key in [
            "generated_at", "summary", "total_files",
            "successful_files", "failed_files", "files", "config"
        ]:
            self.assertIn(key, parsed)

    def test_generate_json_summary_values(self):
        j = self.reporter.generate_json(self.batch_result)
        parsed = json.loads(j)
        self.assertEqual(parsed["total_files"], 2)
        self.assertEqual(parsed["successful_files"], 2)
        self.assertEqual(parsed["failed_files"], 0)
        self.assertIn("total_records", parsed["summary"])

    def test_generate_json_with_data(self):
        j = self.reporter.generate_json(self.batch_result, include_data=True)
        parsed = json.loads(j)
        self.assertIn("files", parsed)
        for f in parsed["files"]:
            self.assertIn("data", f)
            self.assertIsInstance(f["data"], list)

    def test_generate_json_without_data(self):
        j = self.reporter.generate_json(self.batch_result, include_data=False)
        parsed = json.loads(j)
        for f in parsed["files"]:
            self.assertNotIn("data", f)

    def test_generate_json_pretty_format(self):
        j = self.reporter.generate_json(self.batch_result, pretty=True)
        self.assertIn("\n", j)

    def test_generate_summary_table(self):
        table = self.reporter.generate_summary_table(self.batch_result)
        self.assertIsInstance(table, str)
        self.assertGreater(len(table), 0)
        self.assertIn("文件名", table)
        self.assertIn("boiler_data_a.csv", table)
        self.assertIn("boiler_data_b.csv", table)

    def test_save_report(self):
        content = "# Test Report\n\nLine1\nLine2\n"
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "subdir" / "report.md"
            self.reporter.save_report(content, str(out))
            self.assertTrue(out.exists())
            with open(out, "r", encoding="utf-8") as f:
                saved = f.read()
            self.assertEqual(saved, content)

    def test_report_with_load_errors(self):
        paths = [
            str(EXAMPLES_DIR / "boiler_data_a.csv"),
            "/non_existent_file.csv",
        ]
        result = self.processor.process_batch(paths)
        md = self.reporter.generate_markdown(result)
        self.assertIn("文件加载错误", md)
        j = self.reporter.generate_json(result)
        parsed = json.loads(j)
        self.assertGreater(len(parsed["load_errors"]), 0)

    def test_generate_markdown_with_abnormal(self):
        path = str(EXAMPLES_DIR / "boiler_data_c_abnormal.csv")
        result = self.processor.process_batch([path])
        md = self.reporter.generate_markdown(result, include_details=True)
        self.assertIn("异常记录", md)
        issues = result["files"][0]["validation"]["all_issues"]
        if issues:
            for issue in issues:
                if issue["field"]:
                    self.assertIn(issue["field"], md)


if __name__ == "__main__":
    unittest.main()
