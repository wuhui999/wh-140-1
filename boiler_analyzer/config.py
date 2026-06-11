import json
import os
import yaml
from pathlib import Path
from typing import Any, Dict, Optional


DEFAULT_CONFIG_PATH_YAML = Path(__file__).parent / "config" / "default.yaml"
DEFAULT_CONFIG_PATH_JSON = Path(__file__).parent / "config" / "default.json"


class Config:
    def __init__(self, config_path: Optional[str] = None):
        if config_path:
            self.config_path = Path(config_path)
        else:
            self.config_path = (
                DEFAULT_CONFIG_PATH_YAML
                if DEFAULT_CONFIG_PATH_YAML.exists()
                else DEFAULT_CONFIG_PATH_JSON
            )
        self._config: Dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        if not self.config_path.exists():
            raise FileNotFoundError(f"配置文件不存在: {self.config_path}")
        ext = self.config_path.suffix.lower()
        with open(self.config_path, "r", encoding="utf-8") as f:
            if ext in (".yaml", ".yml"):
                self._config = yaml.safe_load(f) or {}
            elif ext == ".json":
                self._config = json.load(f) or {}
            else:
                raise ValueError(
                    f"不支持的配置文件格式: {ext}, 仅支持 .yaml/.yml/.json"
                )

    @property
    def abnormal_conditions(self) -> list:
        return self.get("abnormal_conditions", [])

    def get(self, key: str, default: Any = None) -> Any:
        keys = key.split(".")
        value = self._config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value

    @property
    def fuel_properties(self) -> Dict[str, Any]:
        return self.get("fuel_properties", {})

    @property
    def thresholds(self) -> Dict[str, Any]:
        return self.get("thresholds", {})

    @property
    def formula_params(self) -> Dict[str, Any]:
        return self.get("formula_params", {})

    @property
    def required_fields(self) -> list:
        return self.get("required_fields", [])

    @property
    def optional_fields(self) -> list:
        return self.get("optional_fields", [])

    @property
    def field_units(self) -> Dict[str, str]:
        return self.get("field_units", {})

    def get_fuel_property(self, fuel_type: str) -> Optional[Dict[str, Any]]:
        fuel_map = self.fuel_properties
        return fuel_map.get(fuel_type)

    def get_threshold(self, field: str, param: str) -> Optional[float]:
        thresholds = self.thresholds.get(field, {})
        if param is None:
            return thresholds
        return thresholds.get(param)

    def get_threshold_config(self, field: str) -> Dict[str, Any]:
        return self.thresholds.get(field, {})

    def to_dict(self) -> Dict[str, Any]:
        return self._config.copy()

    def update_from_dict(self, overrides: Dict[str, Any]) -> None:
        def deep_update(target: Dict, source: Dict) -> None:
            for k, v in source.items():
                if isinstance(v, dict) and isinstance(target.get(k), dict):
                    deep_update(target[k], v)
                else:
                    target[k] = v
        deep_update(self._config, overrides)
