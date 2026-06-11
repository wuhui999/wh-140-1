import math
from typing import Any, Dict, List, Optional, Tuple
from .config import Config


class Calculator:
    def __init__(self, config: Config):
        self.config = config
        self.formula_params = config.formula_params

    def calculate_excess_air_ratio(self, o2_content: float) -> float:
        if o2_content >= 21:
            return float("inf")
        if o2_content <= 0:
            return 1.0
        alpha = 21.0 / (21.0 - o2_content)
        return round(alpha, 4)

    def calculate_theoretical_air(self, fuel_props: Dict[str, Any]) -> float:
        C = fuel_props.get("carbon", 0) / 100
        H = fuel_props.get("hydrogen", 0) / 100
        S = fuel_props.get("sulfur", 0) / 100
        O = fuel_props.get("oxygen", 0) / 100
        V0 = 8.89 * C + 26.5 * H + 3.33 * S - 3.33 * O
        return max(0.0, round(V0, 4))

    def calculate_exhaust_heat_loss(self,
                                    exhaust_temp: float,
                                    ambient_temp: Optional[float],
                                    alpha: float,
                                    fuel_props: Dict[str, Any]) -> float:
        Tamb = ambient_temp if ambient_temp is not None else self.formula_params.get("ambient_temp", 20)
        dT = max(0, exhaust_temp - Tamb)
        Cpg = 1.38 + 0.0001 * dT
        V0 = self.calculate_theoretical_air(fuel_props)
        Vgy = V0 * alpha
        lhv = fuel_props.get("lhv", 25000)
        if lhv <= 0 or V0 <= 0:
            return 0.0
        q2_kJ = Vgy * Cpg * dT
        q2_percent = (q2_kJ / lhv) * 100.0
        return round(max(0.0, min(80.0, q2_percent)), 4)

    def calculate_incomplete_combustion_loss(self,
                                             co_content: Optional[float],
                                             alpha: float) -> float:
        if co_content is None:
            if alpha < 1.2:
                base = 2.0 + (1.2 - alpha) * 10
            elif alpha < 1.5:
                base = 0.8 + (1.5 - alpha) * 0.8
            else:
                base = 0.5
            return round(min(8.0, max(0.2, base)), 4)
        co_ppm = max(0.0, co_content)
        co_pct = co_ppm / 1000000.0
        Vco = 236.0
        q3 = Vco * co_pct * alpha * 100.0
        return round(min(8.0, max(0.0, q3)), 4)

    def calculate_solid_combustible_loss(self, fuel_props: Dict[str, Any]) -> float:
        ash = fuel_props.get("ash", 10)
        moisture = fuel_props.get("moisture", 8)
        base_loss = 1.0
        if ash > 20:
            base_loss += (ash - 20) * 0.05
        if moisture > 15:
            base_loss += (moisture - 15) * 0.08
        return round(base_loss, 4)

    def calculate_radiation_loss(self, load_rate: Optional[float]) -> float:
        if load_rate is None:
            load = 80
        else:
            load = max(10.0, min(120.0, load_rate))
        q5 = 2.5 * (100.0 / load)
        return round(min(10.0, max(0.5, q5)), 4)

    def calculate_combustion_efficiency(self, record: Dict[str, Any]) -> float:
        fuel_type = record.get("fuel_type", "bituminous_coal")
        fuel_props = self.config.get_fuel_property(fuel_type) or {}
        if not fuel_props:
            fuel_props = self.config.get_fuel_property("bituminous_coal") or {}

        lhv_override = record.get("fuel_lhv_override")
        if lhv_override is not None:
            fuel_props = dict(fuel_props)
            fuel_props["lhv"] = lhv_override

        o2 = record.get("oxygen_content", 8.0)
        exhaust_temp = record.get("exhaust_temp", 180.0)
        ambient_temp = record.get("ambient_temp")
        co_content = record.get("co_content")
        load_rate = record.get("load_rate")

        alpha = self.calculate_excess_air_ratio(o2)
        q2 = self.calculate_exhaust_heat_loss(exhaust_temp, ambient_temp, alpha, fuel_props)
        q3 = self.calculate_incomplete_combustion_loss(co_content, alpha)
        q4 = self.calculate_solid_combustible_loss(fuel_props)
        q5 = self.calculate_radiation_loss(load_rate)

        total_loss = q2 + q3 + q4 + q5
        efficiency = max(0.0, min(100.0, 100.0 - total_loss))
        return round(efficiency, 4)

    def calculate_so2_emission(self, record: Dict[str, Any]) -> float:
        fuel_type = record.get("fuel_type", "bituminous_coal")
        fuel_props = self.config.get_fuel_property(fuel_type) or {}
        sulfur = fuel_props.get("sulfur", 1.0) / 100
        fuel_flow = record.get("fuel_flow", 0)
        lhv = fuel_props.get("lhv", 25000)
        alpha = self.calculate_excess_air_ratio(record.get("oxygen_content", 8.0))
        V0 = self.calculate_theoretical_air(fuel_props)
        Vgy = V0 * alpha
        S_content = fuel_flow * sulfur * 2 * 0.85 * 1000
        emission = S_content / Vgy if Vgy > 0 else 0
        return round(emission, 4)

    def calculate_nox_emission(self, record: Dict[str, Any]) -> float:
        exhaust_temp = record.get("exhaust_temp", 180.0)
        nox_factor = self.formula_params.get("nox_factor", 1.2)
        alpha = self.calculate_excess_air_ratio(record.get("oxygen_content", 8.0))
        base = 120.0
        temp_factor = 1.0
        if exhaust_temp > 150:
            temp_factor = 1.0 + 0.02 * (exhaust_temp - 150)
        elif exhaust_temp > 100:
            temp_factor = 0.6 + 0.008 * (exhaust_temp - 100)
        else:
            temp_factor = 0.4
        base_nox = base * nox_factor * temp_factor
        alpha_factor = 1.0 + 0.25 * max(0, alpha - 1.4)
        emission = base_nox * max(alpha_factor, 0.5)
        return round(max(0, emission), 4)

    def calculate_co_emission(self, record: Dict[str, Any]) -> float:
        co_content = record.get("co_content")
        if co_content is not None:
            return round(co_content * 1.25, 4)
        alpha = self.calculate_excess_air_ratio(record.get("oxygen_content", 8.0))
        if alpha < 1.2:
            return round(500 * (1.2 - alpha) / 0.2, 4)
        elif alpha < 1.5:
            return round(100 + 300 * (1.5 - alpha) / 0.3, 4)
        else:
            return round(80.0, 4)

    def calculate_dust_emission(self, record: Dict[str, Any]) -> float:
        fuel_type = record.get("fuel_type", "bituminous_coal")
        fuel_props = self.config.get_fuel_property(fuel_type) or {}
        ash = fuel_props.get("ash", 10) / 100
        fuel_flow = record.get("fuel_flow", 0)
        dust_factor = self.formula_params.get("dust_factor", 0.8)
        alpha = self.calculate_excess_air_ratio(record.get("oxygen_content", 8.0))
        V0 = self.calculate_theoretical_air(fuel_props)
        Vgy = V0 * alpha
        dust_total = fuel_flow * ash * 0.2 * 1000 * dust_factor
        emission = dust_total / Vgy if Vgy > 0 else 0
        return round(emission, 4)

    def calculate_steam_heat(self, record: Dict[str, Any]) -> float:
        steam_flow = record.get("steam_flow", 0)
        feedwater_temp = record.get("feedwater_temp", 100)
        if steam_flow <= 0:
            return 0.0
        h_steam = 2777
        h_water = 4.186 * feedwater_temp
        Q_steam = steam_flow * 1000 * (h_steam - h_water) / 1000
        return round(Q_steam, 4)

    def calculate_heat_input(self, record: Dict[str, Any]) -> float:
        fuel_type = record.get("fuel_type", "bituminous_coal")
        fuel_props = self.config.get_fuel_property(fuel_type) or {}
        lhv = fuel_props.get("lhv", 25000)
        lhv_override = record.get("fuel_lhv_override")
        if lhv_override is not None:
            lhv = lhv_override
        fuel_flow = record.get("fuel_flow", 0)
        return round(fuel_flow * lhv, 4)

    def analyze_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        result = record.copy()
        fuel_type = record.get("fuel_type", "bituminous_coal")
        fuel_props = self.config.get_fuel_property(fuel_type) or {}
        if not fuel_props:
            fuel_props = self.config.get_fuel_property("bituminous_coal") or {}

        o2 = record.get("oxygen_content", 0)
        alpha = self.calculate_excess_air_ratio(o2)

        result["excess_air_ratio"] = alpha
        result["combustion_efficiency"] = self.calculate_combustion_efficiency(record)
        result["so2_emission"] = self.calculate_so2_emission(record)
        result["nox_emission"] = self.calculate_nox_emission(record)
        result["co_emission"] = self.calculate_co_emission(record)
        result["dust_emission"] = self.calculate_dust_emission(record)
        result["heat_input"] = self.calculate_heat_input(record)
        result["heat_output"] = self.calculate_steam_heat(record)
        result["theoretical_air"] = self.calculate_theoretical_air(fuel_props)

        return result

    def analyze_dataframe(self, df: Any) -> Any:
        import pandas as pd
        results = []
        for _, row in df.iterrows():
            record = row.to_dict()
            analyzed = self.analyze_record(record)
            results.append(analyzed)
        return pd.DataFrame(results)
