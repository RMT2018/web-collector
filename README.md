# WebCollector - 网页信息采集工具

## 功能特性

- **采集单页** — 获取网页标题、正文、元数据、链接、图片
- **CSS 选择器提取** — 精准提取指定元素内容
- **批量采集** — 从文件读取 URL 列表批量抓取
- **浏览器采集** — 基于 Playwright，可处理 JS 反爬挑战
- **多格式导出** — 支持 Markdown / JSON / 纯文本 / Excel
- **链接提取** — 提取页面所有链接

## 安装

```bash
# 1. 安装 Python 3.8+
# 2. 安装依赖
pip install -r requirements.txt

# 3. 浏览器模式需要额外安装 Chromium
python -m playwright install chromium
```

## 用法

```bash
# 采集单页，输出到终端
python cli.py fetch https://example.com

# 采集单页，导出 Markdown
python cli.py fetch https://example.com -f markdown -o output.md

# 采集单页，导出 JSON
python cli.py fetch https://example.com -f json -o output.json

# 采集单页，导出 Excel（4 个工作表）
python cli.py fetch https://example.com -f excel -o output.xlsx

# 浏览器模式（应对 JS 反爬挑战，如和讯网）
python cli.py fetch https://www.hexun.com --browser -f markdown -o hexun.md

# CSS 选择器提取
python cli.py select https://example.com "h1"

# 提取所有链接
python cli.py links https://example.com -o links.md

# 批量采集
python cli.py batch urls.txt -f json -o results.json

# 批量采集（浏览器模式）
python cli.py batch urls.txt --browser -f excel -o results.xlsx
```

## 导出格式说明

| 格式 | 命令 | 说明 |
|------|------|------|
| Markdown | `-f markdown` | 标题 + 元数据 + 链接 + 正文 |
| JSON | `-f json` | 完整结构化数据 |
| 纯文本 | `-f text` | 精简纯文本 |
| Excel | `-f excel` | 概况 / 链接 / 图片 / 元数据 四个工作表 |

## 文件结构

```
vscode_project/
├── cli.py              # 命令行入口
├── web_collector.py    # 核心采集模块（WebCollector + BrowserCollector）
├── requirements.txt    # Python 依赖
├── output/             # 导出文件目录
└── README.md           # 本文件
```

## 调用方式

**命令行**（如上所述）或作为 **Python 模块**导入：

```python
from web_collector import WebCollector, BrowserCollector, export_excel

# 普通采集
c = WebCollector()
page = c.fetch("https://example.com")
export_excel(page, "output.xlsx")

# 浏览器采集（应对反爬）
b = BrowserCollector()
page = b.fetch("https://www.hexun.com")
b.close()
```
