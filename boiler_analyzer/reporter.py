import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd
from tabulate import tabulate
from .config import Config


FIELD_LABELS = {
    "timestamp": "采样时间",
    "fuel_type": "燃料类型",
    "oxygen_content": "氧含量 (%)",
    "exhaust_temp": "排烟温度 (°C)",
    "fuel_flow": "燃料流量 (kg/h)",
    "steam_flow": "蒸汽流量 (t/h)",
    "load_rate": "负荷率 (%)",
    "feedwater_temp": "给水温度 (°C)",
    "ambient_temp": "环境温度 (°C)",
    "co_content": "CO含量 (ppm)",
    "fuel_lhv_override": "燃料低位发热量 (kJ/kg)",
    "excess_air_ratio": "过量空气系数",
    "combustion_efficiency": "燃烧效率 (%)",
    "so2_emission": "SO₂排放 (mg/m³)",
    "nox_emission": "NOx排放 (mg/m³)",
    "co_emission": "CO排放 (mg/m³)",
    "dust_emission": "烟尘排放 (mg/m³)",
    "heat_input": "热量输入 (kJ/h)",
    "heat_output": "热量输出 (kJ/h)",
    "theoretical_air": "理论空气量 (m³/kg)",
}


class Reporter:
    def __init__(self, config: Config):
        self.config = config

    def generate_markdown(self, batch_result: Dict[str, Any],
                         include_details: bool = True,
                         title: str = "工业锅炉运行数据分析报告") -> str:
        lines = []
        lines.append(f"# {title}")
        lines.append("")
        lines.append(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")

        summary = batch_result.get("summary", {})
        lines.append("## 一、汇总统计")
        lines.append("")
        lines.append("| 指标 | 数值 |")
        lines.append("|------|------|")
        lines.append(f"| 处理文件数 | {batch_result.get('total_files', 0)} |")
        lines.append(f"| 成功文件数 | {batch_result.get('successful_files', 0)} |")
        lines.append(f"| 失败文件数 | {batch_result.get('failed_files', 0)} |")
        lines.append(f"| 总采样记录数 | {summary.get('total_records', 0)} |")
        lines.append(f"| 校验通过文件数 | {summary.get('valid_files', 0)} |")
        lines.append(f"| 严重异常数 | {summary.get('total_critical', 0)} |")
        lines.append(f"| 错误数 | {summary.get('total_error', 0)} |")
        lines.append(f"| 警告数 | {summary.get('total_warning', 0)} |")
        lines.append(f"| 平均燃烧效率 | {summary.get('avg_combustion_efficiency', 'N/A')}% |")
        lines.append(f"| 平均过量空气系数 | {summary.get('avg_excess_air_ratio', 'N/A')} |")
        lines.append(f"| 平均SO₂排放 | {summary.get('avg_so2_emission', 'N/A')} mg/m³ |")
        lines.append(f"| 平均NOx排放 | {summary.get('avg_nox_emission', 'N/A')} mg/m³ |")
        lines.append("")

        load_errors = batch_result.get("load_errors", {})
        if load_errors:
            lines.append("## 二、文件加载错误")
            lines.append("")
            lines.append("| 文件 | 错误信息 |")
            lines.append("|------|----------|")
            for fp, err in load_errors.items():
                lines.append(f"| {fp} | {err} |")
            lines.append("")

        files = batch_result.get("files", [])
        lines.append("## 三、各文件分析详情")
        lines.append("")
        for idx, fr in enumerate(files, 1):
            file_path = fr.get("file_path", "N/A")
            validation = fr.get("validation", {})
            statistics = fr.get("statistics", {})
            lines.append(f"### 3.{idx} {Path(file_path).name}")
            lines.append("")
            lines.append(f"**路径**: `{file_path}`")
            lines.append("")
            lines.append("| 指标 | 数值 |")
            lines.append("|------|------|")
            lines.append(f"| 采样记录数 | {validation.get('total_records', 0)} |")
            lines.append(f"| 严重异常数 | {validation.get('critical_count', 0)} |")
            lines.append(f"| 错误数 | {validation.get('error_count', 0)} |")
            lines.append(f"| 警告数 | {validation.get('warning_count', 0)} |")
            lines.append(f"| 校验是否通过 | {'是' if validation.get('is_valid') else '否'} |")
            lines.append("")

            if statistics:
                lines.append("#### 统计指标")
                lines.append("")
                stat_rows = []
                for field, stats in statistics.items():
                    if field == "total_records" or field == "fuel_type_distribution":
                        continue
                    if isinstance(stats, dict):
                        label = FIELD_LABELS.get(field, field)
                        stat_rows.append([
                            label,
                            stats.get("count", 0),
                            f"{stats.get('mean', 'N/A')}",
                            f"{stats.get('min', 'N/A')}",
                            f"{stats.get('max', 'N/A')}",
                        ])
                if stat_rows:
                    lines.append(tabulate(
                        stat_rows,
                        headers=["指标", "样本数", "平均值", "最小值", "最大值"],
                        tablefmt="pipe"
                    ))
                    lines.append("")

                if "fuel_type_distribution" in statistics:
                    lines.append("**燃料类型分布**:")
                    lines.append("")
                    for ftype, cnt in statistics["fuel_type_distribution"].items():
                        lines.append(f"- {ftype}: {cnt} 条")
                    lines.append("")

            if include_details:
                errors_list = validation.get("errors", [])
                warnings_list = validation.get("warnings", [])
                if errors_list or warnings_list:
                    lines.append("#### 异常记录")
                    lines.append("")
                    lines.append("| 行号 | 字段 | 级别 | 规则 | 描述 | 值 |")
                    lines.append("|------|------|------|------|------|----|")
                    for issue in (errors_list + warnings_list):
                        sev = issue.get("severity", "")
                        sev_label = {
                            "critical": "🔴 严重",
                            "error": "🟠 错误",
                            "warning": "🟡 警告"
                        }.get(sev, sev)
                        rule = issue.get("rule_name", "") or "-"
                        lines.append(
                            f"| {issue.get('row_index', '全局')} | "
                            f"{issue.get('field', '')} | {sev_label} | "
                            f"{rule} | {issue.get('message', '')} | {issue.get('value', '')} |"
                        )
                    lines.append("")

            if include_details and fr.get("analyzed_data") is not None:
                df = fr["analyzed_data"]
                if not df.empty:
                    lines.append("#### 分析数据预览 (前10条)")
                    lines.append("")
                    preview_cols = [
                        "timestamp", "fuel_type", "oxygen_content",
                        "exhaust_temp", "excess_air_ratio",
                        "combustion_efficiency", "so2_emission",
                        "nox_emission"
                    ]
                    available_cols = [c for c in preview_cols if c in df.columns]
                    preview = df[available_cols].head(10).copy()
                    for c in preview.columns:
                        if pd.api.types.is_datetime64_any_dtype(preview[c]):
                            preview[c] = preview[c].dt.strftime("%Y-%m-%d %H:%M")
                    md_table = tabulate(
                        preview.values.tolist(),
                        headers=[FIELD_LABELS.get(c, c) for c in available_cols],
                        tablefmt="pipe",
                        floatfmt=".4f"
                    )
                    lines.append(md_table)
                    lines.append("")

        thresholds = self.config.thresholds
        lines.append("## 四、配置阈值参考")
        lines.append("")
        lines.append("| 指标 | 最小值 | 警告下限 | 警告上限 | 最大值 | 单位 |")
        lines.append("|------|--------|----------|----------|--------|------|")
        threshold_labels = {
            "excess_air_ratio": "过量空气系数",
            "combustion_efficiency": "燃烧效率 (%)",
            "exhaust_temp": "排烟温度 (°C)",
            "oxygen_content": "氧含量 (%)",
            "so2_emission": "SO₂排放",
            "nox_emission": "NOx排放",
            "co_emission": "CO排放",
            "dust_emission": "烟尘排放",
        }
        for field, label in threshold_labels.items():
            t = thresholds.get(field, {})
            unit = t.get("unit", "") if isinstance(t, dict) else ""
            min_v = t.get("min", "") if isinstance(t, dict) else ""
            warn_min = t.get("warning_min", "") if isinstance(t, dict) else ""
            warn_max = t.get("warning_max", "") if isinstance(t, dict) else ""
            max_v = t.get("max", "") if isinstance(t, dict) else ""
            lines.append(f"| {label} | {min_v} | {warn_min} | {warn_max} | {max_v} | {unit} |")
        lines.append("")

        abnormal_rules = self.config.abnormal_conditions
        if abnormal_rules:
            lines.append("## 五、异常判定规则")
            lines.append("")
            lines.append("| 规则名称 | 判定表达式 | 级别 |")
            lines.append("|----------|------------|------|")
            for rule in abnormal_rules:
                name = rule.get("name", "未命名")
                cond = rule.get("condition", "-")
                sev = rule.get("severity", "warning")
                sev_label = {"critical": "严重", "warning": "警告", "error": "错误"}.get(sev, sev)
                lines.append(f"| {name} | `{cond}` | {sev_label} |")
            lines.append("")

        return "\n".join(lines)

    def generate_json(self, batch_result: Dict[str, Any],
                      include_data: bool = False,
                      pretty: bool = True) -> str:
        output: Dict[str, Any] = {
            "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "summary": batch_result.get("summary", {}),
            "total_files": batch_result.get("total_files", 0),
            "successful_files": batch_result.get("successful_files", 0),
            "failed_files": batch_result.get("failed_files", 0),
            "load_errors": batch_result.get("load_errors", {}),
            "files": [],
            "config": {
                "thresholds": self.config.thresholds,
            }
        }

        for fr in batch_result.get("files", []):
            file_entry = {
                "file_path": fr.get("file_path"),
                "validation": fr.get("validation", {}),
                "statistics": fr.get("statistics"),
            }
            if include_data and fr.get("analyzed_data") is not None:
                df = fr["analyzed_data"]
                df_clean = df.copy()
                for c in df_clean.columns:
                    if pd.api.types.is_datetime64_any_dtype(df_clean[c]):
                        df_clean[c] = df_clean[c].dt.strftime("%Y-%m-%dT%H:%M:%S")
                file_entry["data"] = df_clean.where(pd.notnull(df_clean), None).to_dict(orient="records")
            output["files"].append(file_entry)

        if pretty:
            return json.dumps(output, ensure_ascii=False, indent=2, default=str)
        return json.dumps(output, ensure_ascii=False, default=str)

    def generate_csv(self, analyzed_df: Any, output_path: str) -> None:
        analyzed_df.to_csv(output_path, index=False, encoding="utf-8-sig")

    def generate_summary_table(self, batch_result: Dict[str, Any]) -> str:
        rows = []
        files = batch_result.get("files", [])
        for fr in files:
            fp = Path(fr.get("file_path", "")).name
            validation = fr.get("validation", {})
            stats = fr.get("statistics", {}) or {}
            eff_stat = stats.get("combustion_efficiency") or {}
            alpha_stat = stats.get("excess_air_ratio") or {}
            valid = "✓" if validation.get("is_valid") else "✗"
            rows.append([
                fp,
                validation.get("total_records", 0),
                valid,
                validation.get("critical_count", 0),
                validation.get("error_count", 0),
                validation.get("warning_count", 0),
                f"{eff_stat.get('mean', 'N/A')}",
                f"{alpha_stat.get('mean', 'N/A')}",
            ])
        headers = [
            "文件名", "记录数", "通过", "严重",
            "错误", "警告", "平均效率%", "平均α"
        ]
        return tabulate(rows, headers=headers, tablefmt="github")

    def save_report(self, content: str, output_path: str) -> None:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
