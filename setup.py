from setuptools import setup, find_packages

setup(
    name="boiler-analyzer",
    version="1.0.0",
    description="工业锅炉运行数据分析命令行工具",
    author="Boiler Analytics Team",
    packages=find_packages(),
    include_package_data=True,
    package_data={
        "boiler_analyzer": ["config/*.yaml", "config/*.yml"],
    },
    install_requires=[
        "PyYAML>=6.0",
        "pandas>=1.5.0",
        "numpy>=1.23.0",
        "click>=8.1.0",
        "tabulate>=0.9.0",
    ],
    entry_points={
        "console_scripts": [
            "boiler=boiler_analyzer.cli:cli",
        ],
    },
    python_requires=">=3.8",
)
