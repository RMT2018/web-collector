"""
WebCollector CLI - 命令行入口

用法:
  # 采集单页，自动导出 markdown
  python cli.py fetch https://example.com

  # 采集单页，导出 JSON
  python cli.py fetch https://example.com -f json -o result.json

  # CSS 选择器精准提取
  python cli.py select https://example.com "h2.title" --attr text

  # 采集并导出为指定格式
  python cli.py fetch https://example.com -f markdown -o output.md

  # 批量采集（URLs 从文件读取）
  python cli.py batch urls.txt -f json -o results.json
"""

import argparse
import sys
import json
import logging
import io

# Windows GBK 终端兼容
if sys.stdout.encoding and sys.stdout.encoding.upper() != "UTF-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from web_collector import WebCollector, BrowserCollector, export_json, export_markdown, export_text, export_excel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def setup_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="webcollector",
        description="🌐 网页信息采集工具 - 采集网页内容、链接、图片、元数据",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # fetch
    p_fetch = sub.add_parser("fetch", help="采集单页")
    p_fetch.add_argument("url", help="目标 URL")
    p_fetch.add_argument("-f", "--format", choices=["markdown", "json", "text", "excel"],
                         default="markdown", help="输出格式 (默认 markdown)")
    p_fetch.add_argument("-o", "--output", help="输出文件路径 (默认输出到终端)")
    p_fetch.add_argument("--encoding", help="强制指定编码 (如 gbk, utf-8)")
    p_fetch.add_argument("--timeout", type=int, default=30, help="请求超时秒数 (默认 30)")
    p_fetch.add_argument("--browser", action="store_true", help="使用浏览器采集 (应对 JS 反爬)")

    # select
    p_sel = sub.add_parser("select", help="CSS 选择器提取")
    p_sel.add_argument("url", help="目标 URL")
    p_sel.add_argument("selector", help='CSS 选择器，如 "h1.title"')
    p_sel.add_argument("--attr", help='提取属性而非文本，如 "href", "src"')
    p_sel.add_argument("--encoding", help="强制指定编码")
    p_sel.add_argument("-o", "--output", help="输出文件路径")

    # batch
    p_batch = sub.add_parser("batch", help="批量采集 (从文件读取 URL)")
    p_batch.add_argument("file", help="包含 URL 的文本文件 (每行一个)")
    p_batch.add_argument("-f", "--format", choices=["json", "markdown", "excel"],
                         default="json", help="输出格式 (默认 json)")
    p_batch.add_argument("-o", "--output", required=True, help="输出文件路径")
    p_batch.add_argument("--encoding", help="强制指定编码")
    p_batch.add_argument("--timeout", type=int, default=30, help="请求超时秒数 (默认 30)")
    p_batch.add_argument("--browser", action="store_true", help="使用浏览器采集 (应对 JS 反爬)")

    # links
    p_links = sub.add_parser("links", help="提取页面所有链接")
    p_links.add_argument("url", help="目标 URL")
    p_links.add_argument("-o", "--output", help="输出文件路径")

    return parser


def cmd_fetch(args: argparse.Namespace):
    if args.browser:
        collector = BrowserCollector(timeout=args.timeout)
        page = collector.fetch(args.url)
        collector.close()
    else:
        collector = WebCollector(timeout=args.timeout)
        page = collector.fetch(args.url, encoding=args.encoding)
        collector.close()

    if page.error:
        sys.exit(1)

    if args.output:
        if args.format == "json":
            export_json(page, args.output)
        elif args.format == "markdown":
            export_markdown(page, args.output)
        elif args.format == "excel":
            export_excel(page, args.output)
        else:
            export_text(page, args.output)
        print(f"✅ 已保存到: {args.output}")
    else:
        # 终端输出
        print(f"\n{'='*60}")
        print(f"URL:   {page.url}")
        print(f"标题:  {page.title}")
        print(f"状态:  {page.status_code}")
        if page.meta.get("description"):
            print(f"描述:  {page.meta['description']}")
        print(f"链接数: {len(page.links)}")
        print(f"图片数: {len(page.images)}")
        print(f"{'='*60}\n")
        print(page.markdown[:3000])
        if len(page.markdown) > 3000:
            print(f"\n... (共 {len(page.markdown)} 字符，仅展示前 3000)")


def cmd_select(args: argparse.Namespace):
    collector = WebCollector()
    results = collector.fetch_with_selector(
        args.url, args.selector, attr=args.attr, encoding=args.encoding
    )
    collector.close()

    output = "\n".join(results) if results else "(无匹配结果)"
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output + "\n")
        print(f"✅ 已保存到: {args.output}")
    else:
        print(output)


def cmd_batch(args: argparse.Namespace):
    with open(args.file, "r", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    if not urls:
        print("❌ URL 文件为空")
        sys.exit(1)

    print(f"📋 准备批量采集 {len(urls)} 个 URL...")
    if args.browser:
        collector = BrowserCollector(timeout=args.timeout)
        results = collector.fetch_batch(urls)
    else:
        collector = WebCollector()
        results = collector.fetch_batch(urls, encoding=args.encoding)
    collector.close()

    success = [r for r in results if not r.error]
    failed = [r for r in results if r.error]
    print(f"✅ 成功: {len(success)}  |  ❌ 失败: {len(failed)}")

    if args.format == "json":
        data = {
            "total": len(results),
            "success": len(success),
            "failed": len(failed),
            "results": [
                {"url": r.url, "title": r.title, "text_length": len(r.text),
                 "links_count": len(r.links), "error": r.error}
                for r in results
            ],
        }
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    elif args.format == "excel":
        export_excel(results, args.output)
    else:
        combined = []
        for r in results:
            combined.append(f"# {r.title}\n\nURL: {r.url}\n\n{r.markdown}")
        with open(args.output, "w", encoding="utf-8") as f:
            f.write("\n\n---\n\n".join(combined))
    print(f"✅ 已保存到: {args.output}")


def cmd_links(args: argparse.Namespace):
    collector = WebCollector()
    page = collector.fetch(args.url)
    collector.close()

    if page.error:
        sys.exit(1)

    lines = [f"# 链接提取 - {page.title}", f"来源: {page.url}", f"总数: {len(page.links)}\n"]
    for i, link in enumerate(page.links, 1):
        lines.append(f"{i}. [{link['text']}]({link['url']})")

    output = "\n".join(lines)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output + "\n")
        print(f"✅ 已保存到: {args.output}")
    else:
        print(output)


def main():
    parser = setup_parser()
    args = parser.parse_args()

    handlers = {
        "fetch": cmd_fetch,
        "select": cmd_select,
        "batch": cmd_batch,
        "links": cmd_links,
    }

    handler = handlers.get(args.command)
    if handler:
        handler(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
