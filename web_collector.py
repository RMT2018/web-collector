"""
WebCollector - 网页信息采集核心模块
支持内容提取、链接采集、图片采集、元数据采集、CSS选择器精准提取
"""

import re
import json
import logging
from urllib.parse import urljoin, urlparse
from dataclasses import dataclass, field, asdict
from typing import Optional, Union

import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter

import requests
from bs4 import BeautifulSoup, Tag
from markdownify import markdownify as md

logger = logging.getLogger(__name__)

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)


def _parse_html(page: "CollectedPage", html: str, base_url: str):
    """解析 HTML 并填充 page 的各个字段"""
    soup = BeautifulSoup(html, "lxml")

    if soup.title and soup.title.string:
        page.title = soup.title.string.strip()

    for tag in soup.find_all("meta"):
        name = tag.get("name") or tag.get("property") or ""
        content = tag.get("content", "")
        if name and content:
            page.meta[name.strip()] = content.strip()

    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()

    body = soup.find("body")
    if body:
        page.text = body.get_text(separator="\n", strip=True)
    else:
        page.text = soup.get_text(separator="\n", strip=True)

    body_html = str(soup.find("body")) if soup.find("body") else html
    page.markdown = md(body_html, heading_style="ATX", strip=["script", "style"])

    seen_links = set()
    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"].strip()
        full_url = urljoin(base_url, href)
        parsed = urlparse(full_url)
        if parsed.scheme in ("http", "https") and full_url not in seen_links:
            seen_links.add(full_url)
            page.links.append({
                "url": full_url,
                "text": a_tag.get_text(strip=True) or parsed.path,
            })

    seen_images = set()
    for img in soup.find_all("img", src=True):
        src = img["src"].strip()
        full_url = urljoin(base_url, src)
        if full_url not in seen_images:
            seen_images.add(full_url)
            page.images.append({"url": full_url, "alt": img.get("alt", "")})


class BrowserCollector:
    """基于 Playwright 的浏览器采集器，可处理 JS 反爬挑战"""

    def __init__(self, headless: bool = True, timeout: int = 30):
        self.headless = headless
        self.timeout_ms = timeout * 1000
        self._playwright = None
        self._browser = None

    def _ensure_browser(self):
        if self._playwright is None:
            from playwright.sync_api import sync_playwright
            self._playwright = sync_playwright().start()
        if self._browser is None:
            self._browser = self._playwright.chromium.launch(
                headless=self.headless,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
            )
        return self._browser

    def fetch(self, url: str, wait_until: str = "networkidle",
              wait_time: int = 3000) -> "CollectedPage":
        browser = self._ensure_browser()
        context = browser.new_context(user_agent=DEFAULT_UA, locale="zh-CN")
        page = context.new_page()
        result = CollectedPage(url=url)

        try:
            page.goto(url, wait_until=wait_until, timeout=self.timeout_ms)
            page.wait_for_timeout(wait_time)

            result.status_code = 200
            result.html = page.content()
            _parse_html(result, result.html, url)
            logger.info(f"浏览器采集成功: {url} ({len(result.text)} chars)")
        except Exception as e:
            result.error = str(e)
            logger.error(f"浏览器采集失败: {url} - {e}")
        finally:
            context.close()

        return result

    def fetch_batch(self, urls: list[str], max_workers: int = 3) -> list["CollectedPage"]:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        results = [None] * len(urls)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(self.fetch, url): i for i, url in enumerate(urls)}
            for f in as_completed(futures):
                results[futures[f]] = f.result()
        return results

    def close(self):
        if self._browser:
            self._browser.close()
            self._browser = None
        if self._playwright:
            self._playwright.stop()
            self._playwright = None


@dataclass
class CollectedPage:
    """单页采集结果"""
    url: str
    title: str = ""
    text: str = ""
    markdown: str = ""
    html: str = ""
    links: list = field(default_factory=list)
    images: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    status_code: int = 0
    error: Optional[str] = None


class WebCollector:
    """网页采集器"""

    def __init__(self, headers: Optional[dict] = None, timeout: int = 30, verify_ssl: bool = True):
        self.session = requests.Session()
        self.session.headers.update(headers or {
            "User-Agent": DEFAULT_UA,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        })
        self.timeout = timeout
        self.verify_ssl = verify_ssl

    def fetch(self, url: str, encoding: Optional[str] = None) -> CollectedPage:
        """抓取单页"""
        page = CollectedPage(url=url)
        try:
            resp = self.session.get(url, timeout=self.timeout, verify=self.verify_ssl)
            page.status_code = resp.status_code
            resp.raise_for_status()

            # 自动检测编码
            if encoding:
                resp.encoding = encoding
            elif resp.apparent_encoding:
                resp.encoding = resp.apparent_encoding

            page.html = resp.text
            self._parse_page(page, resp.text, url)
            logger.info(f"采集成功: {url} ({len(page.text)} chars)")
        except requests.RequestException as e:
            page.error = str(e)
            logger.error(f"采集失败: {url} - {e}")
        return page

    def fetch_batch(self, urls: list[str], encoding: Optional[str] = None) -> list[CollectedPage]:
        """批量抓取"""
        results = []
        for url in urls:
            results.append(self.fetch(url, encoding))
        return results

    def fetch_with_selector(self, url: str, selector: str, attr: Optional[str] = None,
                            encoding: Optional[str] = None) -> list[str]:
        """用 CSS 选择器提取特定元素"""
        page = self.fetch(url, encoding)
        if page.error:
            return []
        soup = BeautifulSoup(page.html, "lxml")
        elements = soup.select(selector)
        if attr:
            return [e.get(attr, "") for e in elements if isinstance(e, Tag)]
        return [e.get_text(strip=True) for e in elements]

    def _parse_page(self, page: CollectedPage, html: str, base_url: str):
        _parse_html(page, html, base_url)

    def close(self):
        self.session.close()


def export_json(page: CollectedPage, filepath: str):
    """导出为 JSON"""
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(asdict(page), f, ensure_ascii=False, indent=2)
    logger.info(f"导出 JSON: {filepath}")


def export_markdown(page: CollectedPage, filepath: str, include_meta: bool = True):
    """导出为 Markdown"""
    lines = []
    if page.title:
        lines.append(f"# {page.title}\n")
    if include_meta and page.meta:
        lines.append("## 元数据\n")
        for k, v in page.meta.items():
            lines.append(f"- **{k}**: {v}")
        lines.append("")
    if page.links:
        lines.append(f"## 链接 ({len(page.links)} 个)\n")
        for link in page.links[:50]:
            lines.append(f"- [{link['text']}]({link['url']})")
        if len(page.links) > 50:
            lines.append(f"\n*...共 {len(page.links)} 个链接，仅展示前 50 个*\n")
        lines.append("")
    lines.append("## 正文\n")
    lines.append(page.markdown)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    logger.info(f"导出 Markdown: {filepath}")


def export_text(page: CollectedPage, filepath: str):
    """导出为纯文本"""
    lines = []
    if page.title:
        lines.append(f"Title: {page.title}")
    if page.meta.get("description"):
        lines.append(f"Description: {page.meta['description']}")
    lines.append(f"URL: {page.url}")
    lines.append(f"Status: {page.status_code}")
    lines.append("=" * 60)
    lines.append(page.text)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    logger.info(f"导出纯文本: {filepath}")


def export_excel(pages: Union[CollectedPage, list[CollectedPage]], filepath: str):
    """导出为 Excel 文件（xlsx），包含概况/链接/图片/元数据 四个工作表"""
    if isinstance(pages, CollectedPage):
        pages = [pages]

    wb = openpyxl.Workbook()

    _excel_write_summary(wb, pages)
    _excel_write_links(wb, pages)
    _excel_write_images(wb, pages)
    _excel_write_meta(wb, pages)

    wb.save(filepath)
    logger.info(f"导出 Excel: {filepath} ({len(pages)} 页)")


# ── Excel 内部辅助 ──────────────────────────────────────────

def _excel_style_header(ws, headers: list[str]):
    """写入表头并应用样式"""
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = Font(bold=True, color="ffffff")
        cell.fill = PatternFill("solid", fgColor="4472C4")
        cell.alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A2"


def _excel_auto_width(ws):
    """自动调整列宽"""
    for col_cells in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col_cells), default=0)
        ws.column_dimensions[get_column_letter(col_cells[0].column)].width = min(max_len + 4, 80)


def _excel_write_summary(wb, pages: list[CollectedPage]):
    """概况工作表"""
    ws = wb.active
    ws.title = "概况"
    headers = ["URL", "标题", "状态码", "描述", "链接数", "图片数", "正文字数"]
    _excel_style_header(ws, headers)

    for i, p in enumerate(pages, 2):
        ws.cell(row=i, column=1, value=p.url)
        ws.cell(row=i, column=2, value=p.title)
        ws.cell(row=i, column=3, value=p.status_code)
        ws.cell(row=i, column=4, value=p.meta.get("description", ""))
        ws.cell(row=i, column=5, value=len(p.links))
        ws.cell(row=i, column=6, value=len(p.images))
        ws.cell(row=i, column=7, value=len(p.text))

    _excel_auto_width(ws)


def _excel_write_links(wb, pages: list[CollectedPage]):
    """链接工作表"""
    ws = wb.create_sheet("链接")
    headers = ["来源URL", "序号", "链接文字", "URL"]
    _excel_style_header(ws, headers)

    row = 2
    for p in pages:
        for idx, link in enumerate(p.links, 1):
            ws.cell(row=row, column=1, value=p.url)
            ws.cell(row=row, column=2, value=idx)
            ws.cell(row=row, column=3, value=link["text"])
            ws.cell(row=row, column=4, value=link["url"])
            row += 1

    _excel_auto_width(ws)


def _excel_write_images(wb, pages: list[CollectedPage]):
    """图片工作表"""
    ws = wb.create_sheet("图片")
    headers = ["来源URL", "序号", "URL", "Alt文字"]
    _excel_style_header(ws, headers)

    row = 2
    for p in pages:
        for idx, img in enumerate(p.images, 1):
            ws.cell(row=row, column=1, value=p.url)
            ws.cell(row=row, column=2, value=idx)
            ws.cell(row=row, column=3, value=img["url"])
            ws.cell(row=row, column=4, value=img.get("alt", ""))
            row += 1

    _excel_auto_width(ws)


def _excel_write_meta(wb, pages: list[CollectedPage]):
    """元数据工作表"""
    ws = wb.create_sheet("元数据")
    headers = ["来源URL", "名称", "内容"]
    _excel_style_header(ws, headers)

    row = 2
    for p in pages:
        for k, v in p.meta.items():
            ws.cell(row=row, column=1, value=p.url)
            ws.cell(row=row, column=2, value=k)
            ws.cell(row=row, column=3, value=v)
            row += 1

    _excel_auto_width(ws)
