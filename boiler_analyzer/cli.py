import sys
import json
from pathlib import Path
from typing import Optional

import click
import pandas as pd

from .config import Config
from .calculator import Calculator
from .validator import Validator
from .loader import DataLoader, BatchProcessor
from .reporter import Reporter


def _load_config(config_path: Optional[str]) -> Config:
    if config_path:
        return Config(config_path)
    return Config()


@click.group()
@click.version_option(version="1.0.0", prog_name="boiler")
@click.option("--config", "-c", type=click.Path(exists=True, dir_okay=False),
              help="自定义配置文件 (YAML)")
@click.pass_context
def cli(ctx: click.Context, config: Optional[str]) -> None:
    """工业锅炉运行数据分析工具

    支持燃烧效率、过量空气系数和排放估算，以及多文件批处理。
    """
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config
    ctx.obj["config"] = _load_config(config)


@cli.command()
@click.argument("csv_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--output", "-o", type=click.Path(dir_okay=False),
              help="输出分析结果CSV")
@click.option("--show-preview/--no-preview", default=True,
              help="是否显示预览表格")
@click.pass_context
def analyze(ctx: click.Context, csv_file: str, output: Optional[str],
            show_preview: bool) -> None:
    """计算单个CSV文件的效率与排放估算"""
    config = ctx.obj["config"]
    loader = DataLoader(config)
    calculator = Calculator(config)

    try:
        df = loader.load_csv(csv_file)
    except Exception as e:
        click.echo(f"[错误] 加载文件失败: {e}", err=True)
        sys.exit(1)

    click.echo(f"[信息] 已加载 {len(df)} 条记录")

    analyzed = calculator.analyze_dataframe(df)

    display_cols = [
        "timestamp", "fuel_type", "oxygen_content", "exhaust_temp",
        "excess_air_ratio", "combustion_efficiency",
        "so2_emission", "nox_emission", "co_emission", "dust_emission"
    ]
    available = [c for c in display_cols if c in analyzed.columns]

    if show_preview and not analyzed.empty:
        preview = analyzed[available].head(20).copy()
        for c in preview.columns:
            if pd.api.types.is_datetime64_any_dtype(preview[c]):
                preview[c] = preview[c].dt.strftime("%Y-%m-%d %H:%M")
        click.echo("\n[分析结果预览]")
        click.echo(preview.to_string(index=False))

    if output:
        try:
            analyzed.to_csv(output, index=False, encoding="utf-8-sig")
            click.echo(f"\n[成功] 分析结果已保存至: {output}")
        except Exception as e:
            click.echo(f"[错误] 保存失败: {e}", err=True)
            sys.exit(1)
    else:
        stats_cols = ["combustion_efficiency", "excess_air_ratio",
                    "so2_emission", "nox_emission"]
        click.echo("\n[关键指标汇总]")
        for col in stats_cols:
            if col in analyzed.columns:
                s = pd.to_numeric(analyzed[col], errors="coerce")
                click.echo(
                    f"  {col:25s}  平均: {s.mean():.4f}  "
                    f"最小: {s.min():.4f}  最大: {s.max():.4f}"
                )


@cli.command()
@click.argument("csv_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--json-output", "-j", type=click.Path(dir_okay=False),
              help="输出校验结果JSON")
@click.pass_context
def validate(ctx: click.Context, csv_file: str,
             json_output: Optional[str]) -> None:
    """校验CSV字段完整性、单位和阈值"""
    config = ctx.obj["config"]
    loader = DataLoader(config)
    validator = Validator(config)

    try:
        df = loader.load_csv(csv_file)
    except Exception as e:
        click.echo(f"[错误] 加载文件失败: {e}", err=True)
        sys.exit(1)

    result = validator.validate_dataframe(df, with_analysis=True)

    click.echo("=" * 60)
    click.echo(f"[校验报告] {csv_file}")
    click.echo("=" * 60)
    click.echo(f"记录总数: {result['total_records']}")
    click.echo(f"严重异常: {result['critical_count']}")
    click.echo(f"错误数  : {result['error_count']}")
    click.echo(f"警告数  : {result['warning_count']}")
    click.echo(f"是否通过: {'✓ 通过' if result['is_valid'] else '✗ 未通过'}")
    click.echo("-" * 60)

    if result["all_issues"]:
        click.echo("\n[问题明细]")
        for issue in result["all_issues"]:
            sev = issue["severity"].upper()
            prefix = {"CRITICAL": "🔴", "ERROR": "🟠", "WARNING": "🟡"}.get(sev, "  ")
            row = f"行{issue['row_index']}" if issue["row_index"] is not None else "全局"
            rule = f" [{issue['rule_name']}]" if issue.get("rule_name") else ""
            click.echo(
                f"{prefix} [{sev:8s}] {row:8s} | "
                f"{issue['field']:20s} |{rule} {issue['message']}"
            )

    if json_output:
        try:
            with open(json_output, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2, default=str)
            click.echo(f"\n[成功] 校验结果已保存至: {json_output}")
        except Exception as e:
            click.echo(f"[错误] 保存失败: {e}", err=True)
            sys.exit(1)

    sys.exit(0 if result["is_valid"] else 2)


@cli.command()
@click.argument("source", type=click.Path())
@click.option("--output", "-o", required=True, type=click.Path(dir_okay=False),
              help="输出报告路径 (.md 或 .json)")
@click.option("--format", "-f", type=click.Choice(["markdown", "json", "md", "json"]),
              help="报告格式 (默认根据后缀自动判断)")
@click.option("--include-data/--no-data", default=False,
              help="JSON格式是否包含完整数据")
@click.pass_context
def report(ctx: click.Context, source: str, output: str,
           format: Optional[str], include_data: bool) -> None:
    """生成分析报告 (Markdown/JSON)"""
    config = ctx.obj["config"]
    processor = BatchProcessor(config)
    rep = Reporter(config)

    source_path = Path(source)
    if source_path.is_dir():
        result = processor.process_directory(source)
        files_count = len(result.get("files", []))
        if files_count == 0:
            click.echo(f"[警告] 目录中未找到CSV文件: {source}", err=True)
    else:
        result = processor.process_batch([source])

    click.echo(f"[信息] 处理 {result.get('total_files', 0)} 个文件")

    ext = Path(output).suffix.lower()
    if format in ["md", "markdown"]:
        report_content = rep.generate_markdown(result)
    elif format in ["json"]:
        report_content = rep.generate_json(result, include_data=include_data)
    elif ext in [".md", ".markdown"]:
        report_content = rep.generate_markdown(result)
    elif ext in [".json"]:
        report_content = rep.generate_json(result, include_data=include_data)
    else:
        report_content = rep.generate_markdown(result)

    try:
        rep.save_report(report_content, output)
        click.echo(f"[成功] 报告已生成: {output}")
    except Exception as e:
        click.echo(f"[错误] 保存失败: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.argument("pattern", nargs=-1, required=True)
@click.option("--recursive/--no-recursive", default=True,
              help="目录是否递归搜索CSV (默认递归)")
@click.option("--report-dir", "-r", type=click.Path(file_okay=False),
              help="报告输出目录")
@click.option("--summary", "-s", type=click.Path(dir_okay=False),
              help="汇总Markdown报告路径")
@click.option("--fail-on-error/--no-fail", default=False,
              help="遇到错误时终止")
@click.pass_context
def batch(ctx: click.Context, pattern, recursive: bool,
           report_dir: Optional[str], summary: Optional[str],
           fail_on_error: bool) -> None:
    """多文件批处理分析、校验、报告"""
    config = ctx.obj["config"]
    loader = DataLoader(config)
    processor = BatchProcessor(config)
    rep = Reporter(config)

    all_files = []
    for p in pattern:
        found = loader.discover_csv_files(p, recursive=recursive)
        all_files.extend(found)

    if not all_files:
        click.echo("[错误] 未找到任何CSV文件", err=True)
        sys.exit(1)

    click.echo(f"[信息] 发现 {len(all_files)} 个文件")
    for f in all_files:
        click.echo(f"  - {f}")
    click.echo()

    result = processor.process_batch(all_files, with_analysis=True)

    summary_table = rep.generate_summary_table(result)
    click.echo("\n[批处理汇总]\n")
    click.echo(summary_table)

    s = result.get("summary", {})
    click.echo(f"\n[汇总] 总记录: {s.get('total_records')}  "
                f"严重: {s.get('total_critical')}  "
                f"错误: {s.get('total_error')}  "
                f"警告: {s.get('total_warning')}")
    if result.get("load_errors"):
        click.echo(f"\n[加载失败: {len(result['load_errors'])} 个错误")
        for fp, err in result["load_errors"].items():
            click.echo(f"  ✗ {fp}: {err}")

    if report_dir:
        report_path = Path(report_dir)
        report_path.mkdir(parents=True, exist_ok=True)
        for fr in result.get("files", []):
            fp = Path(fr["file_path"])
            md_name = f"{fp.stem}_report.md"
            md_content = rep.generate_markdown({
                "summary": result.get("summary", {}),
                "files": [fr],
                "total_files": 1,
                "successful_files": 1,
                "failed_files": 0,
                "load_errors": {},
            }, include_details=True)
            try:
                out_path = report_path / md_name
                rep.save_report(md_content, str(out_path))
                click.echo(f"[报告] 已生成: {out_path}")
            except Exception as e:
                click.echo(f"[错误] 生成失败 {fp.name}: {e}", err=True)
                if fail_on_error:
                    sys.exit(1)

    if summary:
        try:
            md_content = rep.generate_markdown(result)
            rep.save_report(md_content, summary)
            click.echo(f"\n[成功] 汇总报告已生成: {summary}")
        except Exception as e:
            click.echo(f"[错误] 汇总报告保存失败: {e}", err=True)
            if fail_on_error:
                sys.exit(1)

    all_valid = s.get("all_valid", False)
    if fail_on_error and not all_valid:
        click.echo("[结果] 存在校验失败的文件", err=True)
        sys.exit(2)


def main() -> None:
    cli(obj={})


if __name__ == "__main__":
    main()
