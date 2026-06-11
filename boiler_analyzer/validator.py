import math
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
from .config import Config
from .calculator import Calculator


class DotDict(dict):
    def __getattr__(self, name):
        try:
            val = self[name]
        except KeyError:
            raise AttributeError(name)
        if isinstance(val, dict) and not isinstance(val, DotDict):
            return DotDict(val)
        return val

    def __setattr__(self, name, value):
        self[name] = value

    def __delattr__(self, name):
        try:
            del self[name]
        except KeyError:
            raise AttributeError(name)


FIELD_LABELS = {
    "timestamp": "采样时间",
    "fuel_type": "燃料类型",
    "oxygen_content": "氧含量",
    "exhaust_temp": "排烟温度",
    "fuel_flow": "燃料流量",
    "steam_flow": "蒸汽流量",
    "load_rate": "负荷率",
    "feedwater_temp": "给水温度",
    "ambient_temp": "环境温度",
    "co_content": "CO含量",
    "fuel_lhv_override": "燃料低位发热量",
    "excess_air_ratio": "过量空气系数",
    "combustion_efficiency": "燃烧效率",
    "so2_emission": "SO₂排放",
    "nox_emission": "NOx排放",
    "co_emission": "CO排放",
    "dust_emission": "烟尘排放",
    "analysis": "分析计算",
    "unit": "单位",
}


VOLUME_BASED_FUELS = ["natural_gas"]

FUEL_EXPECTED_FLOW_UNIT = {
    "natural_gas": ["m3/h", "m³/h", "NM3/h", "Nm³/h", "m^3/h"],
    "bituminous_coal": ["kg/h", "t/h"],
    "anthracite": ["kg/h", "t/h"],
    "diesel": ["kg/h", "L/h", "t/h"],
    "biomass": ["kg/h", "t/h"],
}


VALID_FUEL_TYPES = [
    "bituminous_coal",
    "anthracite",
    "natural_gas",
    "diesel",
    "biomass",
]


class ValidationError:
    def __init__(self, row_index: Optional[int], field: str,
                 message: str, severity: str = "error",
                 value: Any = None, rule_name: Optional[str] = None):
        self.row_index = row_index
        self.field = field
        self.message = message
        self.severity = severity
        self.value = value
        self.rule_name = rule_name

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "row_index": self.row_index,
            "field": self.field,
            "message": self.message,
            "severity": self.severity,
            "value": self.value,
        }
        if self.rule_name:
            d["rule_name"] = self.rule_name
        return d

    def __repr__(self) -> str:
        prefix = f"[{self.severity.upper()}]"
        location = f"Row {self.row_index}" if self.row_index is not None else "全局"
        rule = f" ({self.rule_name})" if self.rule_name else ""
        return f"{prefix} {location} | {self.field}{rule}: {self.message}"


class Validator:
    def __init__(self, config: Config):
        self.config = config
        self.calculator = Calculator(config)
        self.errors: List[ValidationError] = []
        self.warnings: List[ValidationError] = []

    def reset(self) -> None:
        self.errors.clear()
        self.warnings.clear()

    def validate_schema(self, columns: List[str]) -> List[ValidationError]:
        errors = []
        required = self.config.required_fields
        valid_field_units = self.config.field_units
        available_fields = set(required + self.config.optional_fields)

        for field in required:
            if field not in columns:
                errors.append(ValidationError(
                    row_index=None,
                    field=field,
                    message=f"缺少必填字段: {field}",
                    severity="error"
                ))

        for col in columns:
            if col not in available_fields and col not in valid_field_units:
                errors.append(ValidationError(
                    row_index=None,
                    field=col,
                    message=f"未知字段: {col}",
                    severity="warning"
                ))

        return errors

    def validate_fuel_type(self, fuel_type: str, row_index: int) -> List[ValidationError]:
        result = []
        if not fuel_type or not isinstance(fuel_type, str):
            result.append(ValidationError(
                row_index=row_index,
                field="fuel_type",
                message="燃料类型不能为空",
                severity="error",
                value=fuel_type
            ))
            return result

        fuel_prop = self.config.get_fuel_property(fuel_type)
        if fuel_prop is None:
            result.append(ValidationError(
                row_index=row_index,
                field="fuel_type",
                message=f"未知燃料类型: {fuel_type}, 可用类型: {', '.join(VALID_FUEL_TYPES)}",
                severity="error",
                value=fuel_type
            ))
        return result

    def validate_numeric_field(self, field: str, value: Any,
                                row_index: int,
                                min_val: Optional[float] = None,
                                max_val: Optional[float] = None) -> List[ValidationError]:
        result = []

        if value is None or (isinstance(value, float) and math.isnan(value)):
            if field in self.config.required_fields:
                result.append(ValidationError(
                    row_index=row_index,
                    field=field,
                    message=f"必填字段缺失值",
                    severity="error",
                    value=value
                ))
            return result

        try:
            numeric_val = float(value)
        except (ValueError, TypeError):
            result.append(ValidationError(
                row_index=row_index,
                field=field,
                message=f"数值类型无效: {value}",
                severity="error",
                value=value
            ))
            return result

        if min_val is not None and numeric_val < min_val:
            result.append(ValidationError(
                row_index=row_index,
                field=field,
                message=f"数值低于最小值 {min_val}: {numeric_val}",
                severity="error",
                value=numeric_val
            ))

        if max_val is not None and numeric_val > max_val:
            result.append(ValidationError(
                row_index=row_index,
                field=field,
                message=f"数值高于最大值 {max_val}: {numeric_val}",
                severity="error",
                value=numeric_val
            ))

        return result

    def validate_threshold(self, field: str, value: float,
                            row_index: int) -> List[ValidationError]:
        result = []
        thresholds = self.config.get_threshold_config(field)

        if not isinstance(thresholds, dict) or not thresholds:
            return result

        label = FIELD_LABELS.get(field, field)

        val_min = thresholds.get("min")
        val_max = thresholds.get("max")
        warning_min = thresholds.get("warning_min")
        warning_max = thresholds.get("warning_max")

        if val_min is not None and value < val_min:
            result.append(ValidationError(
                row_index=row_index,
                field=field,
                message=f"{label}={value} 严重超出下限 {val_min}",
                severity="critical",
                value=value
            ))
        elif warning_min is not None and value < warning_min:
            result.append(ValidationError(
                row_index=row_index,
                field=field,
                message=f"{label}={value} 接近下限阈值 {warning_min}",
                severity="warning",
                value=value
            ))

        if val_max is not None and value > val_max:
            result.append(ValidationError(
                row_index=row_index,
                field=field,
                message=f"{label}={value} 严重超出上限 {val_max}",
                severity="critical",
                value=value
            ))
        elif warning_max is not None and value > warning_max:
            result.append(ValidationError(
                row_index=row_index,
                field=field,
                message=f"{label}={value} 接近上限阈值 {warning_max}",
                severity="warning",
                value=value
            ))

        return result

    def validate_record(self, record: Dict[str, Any],
                        row_index: Optional[int] = None,
                        with_analysis: bool = True) -> List[ValidationError]:
        result = []

        fuel_type = record.get("fuel_type")
        result.extend(self.validate_fuel_type(fuel_type, row_index))

        numeric_fields = {
            "oxygen_content": (0, 21),
            "exhaust_temp": (0, 500),
            "fuel_flow": (0, None),
            "steam_flow": (0, None),
            "load_rate": (0, 150),
            "feedwater_temp": (0, 200),
            "ambient_temp": (-50, 60),
            "co_content": (0, 10000),
            "fuel_lhv_override": (0, None),
        }

        for field, (fmin, fmax) in numeric_fields.items():
            if field in record:
                value = record.get(field)
                result.extend(self.validate_numeric_field(
                    field, value, row_index, fmin, fmax
                ))

        if with_analysis:
            try:
                analyzed = self.calculator.analyze_record(record)
                check_fields = [
                    "excess_air_ratio",
                    "combustion_efficiency",
                    "exhaust_temp",
                    "oxygen_content",
                    "so2_emission",
                    "nox_emission",
                    "co_emission",
                    "dust_emission",
                ]
                for f in check_fields:
                    if f in analyzed and analyzed[f] is not None:
                        try:
                            val = float(analyzed[f])
                            result.extend(self.validate_threshold(f, val, row_index))
                        except (ValueError, TypeError):
                            pass
            except Exception as e:
                result.append(ValidationError(
                    row_index=row_index,
                    field="analysis",
                    message=f"分析计算出错: {str(e)}",
                    severity="error"
                ))

        return result

    @staticmethod
    def _normalize_unit(unit: str) -> str:
        if unit is None:
            return ""
        u = str(unit).strip().lower()
        replacements = {
            "°c": "c",
            "℃": "c",
            "％": "%",
            "m³": "m3",
            "m^3": "m3",
            "nm³": "nm3",
            "nm^3": "nm3",
            "·": "",
            ".": "",
            " ": "",
        }
        for k, v in replacements.items():
            u = u.replace(k, v)
        return u

    @staticmethod
    def _units_match(declared: str, expected: str) -> bool:
        d = Validator._normalize_unit(declared)
        e = Validator._normalize_unit(expected)
        if not d or not e:
            return False
        if d == e:
            return True
        return d == e

    def validate_column_units(self,
                                column_units: Dict[str, str],
                                df: Optional[Any] = None) -> List[ValidationError]:
        issues = []
        expected_units = self.config.field_units
        for field, declared_unit in column_units.items():
            if field not in expected_units:
                continue
            exp_unit = expected_units[field]
            if field == "fuel_flow" and df is not None and "fuel_type" in df.columns:
                unique_fuels = list(
                    set(str(x) for x in df["fuel_type"].dropna().unique() if x)
                )
                all_volume = len(unique_fuels) > 0 and all(
                    f in VOLUME_BASED_FUELS for f in unique_fuels
                )
                all_mass = len(unique_fuels) > 0 and all(
                    f not in VOLUME_BASED_FUELS for f in unique_fuels
                )
                if all_volume:
                    expected_list = [
                        "m3/h", "m³/h", "nm3/h", "nm³/h", "m^3/h", "nm^3/h"
                    ]
                    declared_norm = self._normalize_unit(declared_unit)
                    if not any(
                        declared_norm == self._normalize_unit(e)
                        for e in expected_list
                    ):
                        issues.append(ValidationError(
                            row_index=None,
                            field=field,
                            message=(
                                f"单位声明不一致: 体积类燃料流量列声明为 "
                                f"'{declared_unit}', 期望为 m3/h 类单位"
                            ),
                            severity="error",
                            value=declared_unit,
                        ))
                    continue
                elif all_mass:
                    expected_list = ["kg/h", "t/h", "ton/h"]
                    declared_norm = self._normalize_unit(declared_unit)
                    if not any(
                        declared_norm == self._normalize_unit(e)
                        for e in expected_list
                    ):
                        issues.append(ValidationError(
                            row_index=None,
                            field=field,
                            message=(
                                f"单位声明不一致: 质量类燃料流量列声明为 "
                                f"'{declared_unit}', 期望为 kg/h 或 t/h"
                            ),
                            severity="error",
                            value=declared_unit,
                        ))
                    continue
                else:
                    continue
            if not self._units_match(declared_unit, exp_unit):
                issues.append(ValidationError(
                    row_index=None,
                    field=field,
                    message=(
                        f"单位声明不一致: 列声明为 '{declared_unit}', "
                        f"配置期望为 '{exp_unit}'"
                    ),
                    severity="error",
                    value=declared_unit,
                ))
        return issues

    def validate_fuel_flow_unit_match(
        self, fuel_type: str, declared_flow_unit: Optional[str],
        row_index: Optional[int]
    ) -> List[ValidationError]:
        issues = []
        if not declared_flow_unit or not fuel_type:
            return issues
        fuel_prop = self.config.get_fuel_property(fuel_type)
        if not fuel_prop:
            return issues
        lhv_unit = fuel_prop.get("lhv_unit", "kJ/kg")
        fuel_is_volume_based = "m3" in lhv_unit.lower() or "m^3" in lhv_unit.lower()
        normalized = self._normalize_unit(declared_flow_unit)

        if fuel_is_volume_based:
            if "m3" in normalized or "nm3" in normalized:
                return issues
            issues.append(ValidationError(
                row_index=row_index,
                field="fuel_flow",
                message=(
                    f"燃料 '{fuel_type}' 为体积发热量燃料, "
                    f"期望流量体积单位 (如 m3/h), 实际声明 '{declared_flow_unit}'"
                ),
                severity="warning",
                value=declared_flow_unit,
                rule_name="燃料流量单位不匹配",
            ))
        else:
            if "m3" in normalized:
                issues.append(ValidationError(
                    row_index=row_index,
                    field="fuel_flow",
                    message=(
                        f"燃料 '{fuel_type}' 为质量发热量燃料, "
                        f"期望流量质量单位 (如 kg/h), 实际声明 '{declared_flow_unit}'"
                    ),
                    severity="warning",
                    value=declared_flow_unit,
                    rule_name="燃料流量单位不匹配",
                ))
        return issues

    def evaluate_condition(self, condition_expr: str, record: Dict[str, Any]) -> bool:
        try:
            safe_dict: Dict[str, Any] = {
                "thresholds": DotDict(self.config.thresholds)
            }
            for k, v in record.items():
                if isinstance(v, dict) and not isinstance(v, DotDict):
                    safe_dict[k] = DotDict(v)
                else:
                    safe_dict[k] = v
            return bool(eval(condition_expr, {"__builtins__": {}}, safe_dict))
        except Exception:
            return False

    def check_abnormal_conditions(self, record: Dict[str, Any],
                                    row_index: Optional[int]
                                    ) -> List[ValidationError]:
        issues = []
        conditions = self.config.abnormal_conditions
        if not conditions:
            return issues
        for cond in conditions:
            name = cond.get("name", "未命名规则")
            expr = cond.get("condition", "")
            severity = cond.get("severity", "warning")
            if not expr:
                continue
            try:
                if self.evaluate_condition(expr, record):
                    issues.append(ValidationError(
                        row_index=row_index,
                        field="abnormal_condition",
                        message=f"触发异常规则: {name}",
                        severity=severity,
                        value=expr,
                        rule_name=name,
                    ))
            except Exception:
                continue
        return issues

    def validate_dataframe(self, df: Any,
                            with_analysis: bool = True) -> Dict[str, Any]:
        self.reset()
        errors: List[ValidationError] = []
        critical_count = 0
        warning_count = 0
        error_count = 0

        schema_errors = self.validate_schema(list(df.columns))
        errors.extend(schema_errors)
        for e in schema_errors:
            if e.severity == "critical":
                critical_count += 1
            elif e.severity == "warning":
                warning_count += 1
            else:
                error_count += 1

        column_units = {}
        if hasattr(df, "attrs") and isinstance(df.attrs, dict):
            column_units = df.attrs.get("column_units", {}) or {}

        unit_errors = self.validate_column_units(column_units, df=df)
        errors.extend(unit_errors)
        for e in unit_errors:
            if e.severity == "critical":
                critical_count += 1
            elif e.severity == "warning":
                warning_count += 1
            else:
                error_count += 1

        has_required_schema = not any(
            e.severity == "error" and e.row_index is None
            for e in schema_errors
        )

        if has_required_schema:
            flow_unit_declared = column_units.get("fuel_flow")
            for idx, row in df.iterrows():
                record = row.to_dict()
                row_errors = self.validate_record(
                    record, row_index=int(idx), with_analysis=with_analysis
                )
                errors.extend(row_errors)
                for e in row_errors:
                    if e.severity == "critical":
                        critical_count += 1
                    elif e.severity == "warning":
                        warning_count += 1
                    else:
                        error_count += 1

                if with_analysis:
                    try:
                        analyzed = self.calculator.analyze_record(record)
                        cond_issues = self.check_abnormal_conditions(
                            analyzed, int(idx)
                        )
                        errors.extend(cond_issues)
                        for e in cond_issues:
                            if e.severity == "critical":
                                critical_count += 1
                            elif e.severity == "warning":
                                warning_count += 1
                            else:
                                error_count += 1
                    except Exception:
                        pass

                if flow_unit_declared and "fuel_type" in record:
                    ft = record.get("fuel_type")
                    if isinstance(ft, str) and ft:
                        flow_issues = self.validate_fuel_flow_unit_match(
                            ft, flow_unit_declared, int(idx)
                        )
                        errors.extend(flow_issues)
                        for e in flow_issues:
                            if e.severity == "critical":
                                critical_count += 1
                            elif e.severity == "warning":
                                warning_count += 1
                            else:
                                error_count += 1

        self.errors = [e for e in errors if e.severity in ("error", "critical")]
        self.warnings = [e for e in errors if e.severity == "warning"]

        return {
            "total_records": len(df),
            "critical_count": critical_count,
            "error_count": error_count,
            "warning_count": warning_count,
            "is_valid": critical_count == 0 and error_count == 0,
            "errors": [e.to_dict() for e in errors if e.severity == "critical" or e.severity == "error"],
            "warnings": [e.to_dict() for e in errors if e.severity == "warning"],
            "all_issues": [e.to_dict() for e in errors],
            "column_units": column_units,
        }
