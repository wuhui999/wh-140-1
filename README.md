# 工业锅炉运行数据分析工具 (boiler-analyzer)

工业锅炉燃烧效率、过量空气系数与排放估算命令行工具。支持批量 CSV 导入、数据校验、异常标记和 Markdown/JSON 报告输出。

## 功能特性

- **燃烧效率计算**：基于反平衡法（η = 100 - Σq），包含排烟、不完全燃烧、固体可燃、散热损失
- **过量空气系数 α**：基于排烟氧含量 O₂ 计算（α = 21 / (21 - O₂)）
- **排放估算**：SO₂、NOₓ、CO、烟尘原始排放浓度估算
- **数据校验**：字段完整性、数值合法性、阈值超限、单位一致性、燃料流量单位匹配
- **异常规则**：可配置的异常判定（低氧燃烧、排烟温度过高、效率偏低等）
- **批量处理**：多文件批处理、单文件分析、目录扫描
- **报告输出**：Markdown 报告（含表格和异常明细）和结构化 JSON

## 安装

```bash
# 从项目根目录以可编辑模式安装
pip install -e .

# 或仅安装依赖后以模块方式运行
pip install -r requirements.txt
python -m boiler_analyzer.cli --help
```

安装后会生成 `boiler` 命令（如在 PATH 中），否则使用 `python -m boiler_analyzer.cli`。

## 命令用法

### 1. `analyze` — 单文件效率与排放计算

```bash
# 分析并在控制台打印预览
python -m boiler_analyzer.cli analyze examples/boiler_data_a.csv

# 保存分析结果为 CSV
python -m boiler_analyzer.cli analyze examples/boiler_data_a.csv -o analyzed_result.csv

# 不打印预览
python -m boiler_analyzer.cli analyze examples/boiler_data_a.csv --no-preview
```

新增字段：
- `excess_air_ratio`：过量空气系数
- `combustion_efficiency`：燃烧效率 (%)
- `so2_emission` / `nox_emission` / `co_emission` / `dust_emission`：排放 (mg/m³)
- `heat_input` / `heat_output`：热量输入/输出
- `theoretical_air`：理论空气量

### 2. `validate` — 字段、单位、阈值校验

```bash
# 基础校验
python -m boiler_analyzer.cli validate examples/boiler_data_a.csv

# 输出校验结果为 JSON
python -m boiler_analyzer.cli validate examples/boiler_data_a.csv -j validation.json
```

校验范围：
- **必填字段**：`timestamp`, `fuel_type`, `oxygen_content`, `exhaust_temp`, `fuel_flow`, `steam_flow`
- **数值合法性**：类型、取值范围
- **阈值超限**：依据配置 `thresholds`，区分 `critical`/`warning` 两级
- **单位一致性**：支持列名带单位声明（如 `oxygen_content(%)`、`exhaust_temp(C)`），会与 `field_units` 配置比对
- **燃料流量单位匹配**：例如天然气（体积发热量）若流量声明为 `kg/h` 将触发警告
- **异常规则**：匹配 `abnormal_conditions` 中的规则，显示规则名称

### 3. `report` — 生成 Markdown / JSON 报告

```bash
# 生成单个文件的 Markdown 报告
python -m boiler_analyzer.cli report examples/boiler_data_a.csv -o single_report.md

# 生成整个目录的汇总 Markdown 报告
python -m boiler_analyzer.cli report examples -o summary_report.md

# 生成 JSON 报告，包含完整分析数据
python -m boiler_analyzer.cli report examples/boiler_data_a.csv \
  -o detailed.json -f json --include-data
```

格式选择：
- 默认根据 `-o` 后缀自动判断（`.md`/`.markdown` → Markdown，`.json` → JSON）
- 使用 `-f markdown` 或 `-f json` 显式指定

报告包含：
- 汇总统计（文件数、记录数、平均效率、平均 α 等）
- 各文件详情（统计指标、异常明细、数据预览）
- 配置阈值参考表
- 异常判定规则列表（Markdown）

### 4. `batch` — 多文件批处理

```bash
# 匹配多个 CSV 并在控制台打印汇总表
python -m boiler_analyzer.cli batch "examples/*.csv"

# 为每个文件单独生成报告到指定目录
python -m boiler_analyzer.cli batch "examples/*.csv" -r output_reports/

# 生成总汇总报告
python -m boiler_analyzer.cli batch "examples/*.csv" -s batch_summary.md

# 遇到错误立即终止
python -m boiler_analyzer.cli batch "examples/*.csv" --fail-on-error

# 处理整个目录（默认递归）
python -m boiler_analyzer.cli batch examples/
```

## CSV 输入格式

### 基本字段

| 列名 | 类型 | 必填 | 说明 |
|------|------|:----:|------|
| `timestamp` | datetime | ✓ | 采样时间 |
| `fuel_type` | string | ✓ | 燃料类型 |
| `oxygen_content` | float | ✓ | 排烟氧含量 (%) |
| `exhaust_temp` | float | ✓ | 排烟温度 (°C) |
| `fuel_flow` | float | ✓ | 燃料流量 |
| `steam_flow` | float | ✓ | 蒸汽流量 (t/h) |
| `load_rate` | float | ✗ | 锅炉负荷率 (%) |
| `feedwater_temp` | float | ✗ | 给水温度 (°C) |
| `ambient_temp` | float | ✗ | 环境温度 (°C) |
| `co_content` | float | ✗ | CO实测含量 (ppm) |
| `fuel_lhv_override` | float | ✗ | 覆盖配置的燃料低位发热量 (kJ/kg 或 kJ/m³) |

### 支持的燃料类型

| ID | 名称 | 低位发热量 | 发热量单位 |
|----|------|-----------|-----------|
| `bituminous_coal` | 烟煤 | 23000 | kJ/kg |
| `anthracite` | 无烟煤 | 25000 | kJ/kg |
| `natural_gas` | 天然气 | 36000 | kJ/m³ |
| `diesel` | 柴油 | 42600 | kJ/kg |
| `biomass` | 生物质 | 16000 | kJ/kg |

### 列名带单位声明

可在列名中附加单位，工具会自动提取并与配置比对：

```csv
timestamp,fuel_type,oxygen_content(%),exhaust_temp(C),fuel_flow(m3/h),steam_flow(t/h)
```

合法的单位括号：`()`、`[]`、`（）`、`【】`。

若天然气等**体积发热量燃料**在 `fuel_flow(kg/h)` 中声明了质量单位，会触发警告。

## 配置说明

配置文件为 YAML 或 JSON，通过 `--config` 或 `-c` 指定，默认为 `boiler_analyzer/config/default.yaml`。

```bash
python -m boiler_analyzer.cli -c my_config.json analyze data.csv
```

配置结构：

| 分组 | 说明 |
|------|------|
| `fuel_properties` | 各燃料工业分析参数（C/H/S/Moisture/Ash 及发热量、密度） |
| `thresholds` | 各指标阈值，支持 `min`/`warning_min`/`warning_max`/`max`/`unit` |
| `formula_params` | 计算参数（环境温度、NOₓ因子等） |
| `required_fields` / `optional_fields` | 字段列表 |
| `field_units` | 字段期望单位，用于列单位校验 |
| `abnormal_conditions` | 异常规则列表（`name`, `condition`, `severity`） |

`condition` 支持以 Python 表达式书写，可直接引用字段名和 `thresholds`。

示例规则：
```yaml
abnormal_conditions:
  - name: 低氧燃烧
    condition: oxygen_content < thresholds.oxygen_content.warning_min
    severity: warning
  - name: 排烟温度过高
    condition: exhaust_temp > thresholds.exhaust_temp.warning_max
    severity: warning
  - name: 排烟温度严重过高
    condition: exhaust_temp > thresholds.exhaust_temp.max
    severity: critical
```

## 测试

```bash
# 运行全部测试
pytest tests/ -v

# 仅运行 CLI 测试
pytest tests/test_cli.py -v
```

## 项目结构

```
wh-140-1/
├── boiler_analyzer/
│   ├── __init__.py
│   ├── cli.py              # CLI (analyze / validate / report / batch)
│   ├── config.py           # YAML/JSON 配置加载
│   ├── calculator.py       # 燃烧效率、α、排放计算公式
│   ├── validator.py        # 字段/数值/单位/阈值/异常规则校验
│   ├── loader.py           # CSV 加载 (支持列单位解析) + 批处理
│   ├── reporter.py         # Markdown / JSON / CSV 报告
│   └── config/
│       ├── default.yaml    # 默认配置 (YAML)
│       └── default.json    # 默认配置 (等价 JSON)
├── examples/               # 示例 CSV
├── tests/                  # pytest 测试
├── setup.py
└── requirements.txt
```
