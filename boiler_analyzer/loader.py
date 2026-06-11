import os
import re
import glob
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
from .config import Config
from .calculator import Calculator
from .validator import Validator


class DataLoader:
    SUPPORTED_EXTENSIONS = [".csv", ".CSV"]
    COLUMN_UNIT_PATTERN = re.compile(r'^(.+?)\s*[\(\[（【]\s*(.+?)\s*[\)\]）】]$')

    def __init__(self, config: Config):
        self.config = config

    @staticmethod
    def parse_column_with_unit(column_name: str) -> Tuple[str, Optional[str]]:
        m = DataLoader.COLUMN_UNIT_PATTERN.match(column_name.strip())
        if m:
            field = m.group(1).strip()
            unit = m.group(2).strip()
            return field, unit
        return column_name.strip(), None

    @staticmethod
    def parse_column_units(columns: List[str]) -> Tuple[List[str], Dict[str, str]]:
        new_columns = []
        unit_map: Dict[str, str] = {}
        for col in columns:
            field, unit = DataLoader.parse_column_with_unit(col)
            new_columns.append(field)
            if unit is not None:
                unit_map[field] = unit
        return new_columns, unit_map

    @staticmethod
    def _coerce_types(df: pd.DataFrame) -> pd.DataFrame:
        numeric_fields = [
            "oxygen_content", "exhaust_temp", "fuel_flow",
            "steam_flow", "load_rate", "feedwater_temp",
            "ambient_temp", "co_content", "fuel_lhv_override"
        ]
        for col in numeric_fields:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        return df

    def load_csv(self, file_path: str) -> pd.DataFrame:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")
        if path.suffix not in self.SUPPORTED_EXTENSIONS:
            raise ValueError(f"不支持的文件格式: {path.suffix}, 仅支持 CSV")
        df = pd.read_csv(path, encoding="utf-8")
        new_columns, unit_map = self.parse_column_units(list(df.columns))
        df.columns = new_columns
        if not hasattr(df, "attrs"):
            df.attrs = {}
        df.attrs["column_units"] = unit_map
        df.attrs["source_file"] = str(path)
        df = self._coerce_types(df)
        return df

    def discover_csv_files(self, pattern_or_dir: str,
                        recursive: bool = True) -> List[str]:
        path = Path(pattern_or_dir)
        files = []
        if path.is_dir():
            pattern = "**/*.csv" if recursive else "*.csv"
            files = sorted(
                [str(p) for p in path.glob(pattern)
                if p.is_file()]
            )
        else:
            for ext in ["*.csv", "*.CSV"]:
                files.extend(glob.glob(pattern_or_dir))
            if "*" in pattern_or_dir or "?" in pattern_or_dir:
                files = sorted([f for f in files if Path(f).is_file()])
            elif path.is_file() and path.suffix.lower() == ".csv":
                files = [pattern_or_dir]
        return files

    def load_multiple(self, file_paths: List[str]) -> Dict[str, Any]:
        results = {}
        errors = {}
        for fp in file_paths:
            try:
                results[fp] = self.load_csv(fp)
            except Exception as e:
                errors[fp] = str(e)
        return {"data": results, "errors": errors}


class BatchProcessor:
    def __init__(self, config: Config):
        self.config = config
        self.loader = DataLoader(config)
        self.calculator = Calculator(config)
        self.validator = Validator(config)

    def process_single(self, file_path: str,
                      with_analysis: bool = True) -> Dict[str, Any]:
        df = self.loader.load_csv(file_path)
        validation_result = self.validator.validate_dataframe(df, with_analysis=with_analysis)
        analyzed_df = None
        if with_analysis and validation_result["total_records"] > 0:
            analyzed_df = self.calculator.analyze_dataframe(df)
        return {
            "file_path": file_path,
            "original_data": df,
            "analyzed_data": analyzed_df,
            "validation": validation_result,
            "statistics": self._compute_statistics(analyzed_df) if analyzed_df is not None else None,
        }

    def _compute_statistics(self, df: pd.DataFrame) -> Dict[str, Any]:
        stats = {}
        numeric_cols = [
            "oxygen_content", "exhaust_temp", "fuel_flow", "steam_flow",
            "load_rate", "excess_air_ratio", "combustion_efficiency",
            "so2_emission", "nox_emission", "co_emission", "dust_emission",
            "heat_input", "heat_output"
        ]
        available = [c for c in numeric_cols if c in df.columns]
        for col in available:
            series = pd.to_numeric(df[col], errors="coerce")
            stats[col] = {
                "count": int(series.count()),
                "mean": float(series.mean()) if series.count() > 0 else None,
                "min": float(series.min()) if series.count() > 0 else None,
                "max": float(series.max()) if series.count() > 0 else None,
                "std": float(series.std()) if series.count() > 1 else None,
            }
        if "fuel_type" in df.columns:
            stats["fuel_type_distribution"] = df["fuel_type"].value_counts().to_dict()
        stats["total_records"] = len(df)
        return stats

    def process_batch(self, file_paths: List[str],
                        with_analysis: bool = True) -> Dict[str, Any]:
        file_results = []
        load_errors = {}
        for fp in file_paths:
            try:
                res = self.process_single(fp, with_analysis=with_analysis)
                file_results.append(res)
            except Exception as e:
                load_errors[fp] = str(e)
        summary = self._aggregate_summary(file_results)
        return {
            "files": file_results,
            "load_errors": load_errors,
            "summary": summary,
            "total_files": len(file_results),
            "successful_files": len(file_results),
            "failed_files": len(load_errors),
        }

    def _aggregate_summary(self, file_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        total_records = 0
        total_critical = 0
        total_error = 0
        total_warning = 0
        valid_files = 0
        efficiency_values = []
        alpha_values = []
        so2_values = []
        nox_values = []

        for fr in file_results:
            val = fr.get("validation", {})
            total_records += val.get("total_records", 0)
            total_critical += val.get("critical_count", 0)
            total_error += val.get("error_count", 0)
            total_warning += val.get("warning_count", 0)
            if val.get("is_valid", False):
                valid_files += 1

            stats = fr.get("statistics")
            if isinstance(stats, dict):
                eff_stat = stats.get("combustion_efficiency")
                if isinstance(eff_stat, dict):
                    if eff_stat.get("mean") is not None:
                        efficiency_values.append(eff_stat["mean"])
                alpha_stat = stats.get("excess_air_ratio")
                if isinstance(alpha_stat, dict):
                    if alpha_stat.get("mean") is not None:
                        alpha_values.append(alpha_stat["mean"])
                so2_stat = stats.get("so2_emission")
                if isinstance(so2_stat, dict):
                    if so2_stat.get("mean") is not None:
                        so2_values.append(so2_stat["mean"])
                nox_stat = stats.get("nox_emission")
                if isinstance(nox_stat, dict):
                    if nox_stat.get("mean") is not None:
                        nox_values.append(nox_stat["mean"])

        def avg(lst):
                    return round(sum(lst) / len(lst), 4) if lst else None

        return {
            "total_records": total_records,
            "total_critical": total_critical,
            "total_error": total_error,
            "total_warning": total_warning,
            "valid_files": valid_files,
            "avg_combustion_efficiency": avg(efficiency_values),
            "avg_excess_air_ratio": avg(alpha_values),
            "avg_so2_emission": avg(so2_values),
            "avg_nox_emission": avg(nox_values),
            "all_valid": valid_files == len(file_results) and len(file_results) > 0,
        }

    def process_directory(self, directory: str,
                            recursive: bool = True,
                            with_analysis: bool = True) -> Dict[str, Any]:
        files = self.loader.discover_csv_files(directory, recursive=recursive)
        return self.process_batch(files, with_analysis=with_analysis)
