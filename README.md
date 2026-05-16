# WebCollector - 网页信息采集工具

## 功能特性

- **采集单页** — 获取网页标题、正文、元数据、链接、图片
- **CSS 选择器提取** — 精准提取指定元素内容
- **批量采集** — 从文件读取 URL 列表批量抓取
- **多格式导出** — 支持 Markdown / JSON / 纯文本
- **链接提取** — 提取页面所有超链接

## 安装

```bash
# 1. 安装 Python 3.8+
# 2. 安装依赖
pip install -r requirements.txt
```

## 用法

```bash
# 采集单页，输出到终端
python cli.py fetch https://example.com

# 采集单页，导出 Markdown 文件
python cli.py fetch https://example.com -f markdown -o output.md

# 采集单页，导出 JSON
python cli.py fetch https://example.com -f json -o output.json

# CSS 选择器提取标题
python cli.py select https://example.com "h1"

# 提取所有链接
python cli.py links https://example.com -o links.md

# 批量采集
python cli.py batch urls.txt -o results.json
```

## 文件结构

```
vscode_project/
├── cli.py            # 命令行入口
├── web_collector.py  # 核心采集模块
├── requirements.txt  # Python 依赖
└── README.md         # 本文件
```
