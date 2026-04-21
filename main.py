#!/usr/bin/env python3
"""
论文自动摘要系统
支持三种模式：
1. Scholar Alerts模式：从邮箱获取Google Scholar Alerts邮件
2. arXiv API模式：从arXiv API获取指定主题的当天论文
3. arXiv邮件模式：从邮箱获取arXiv每日订阅邮件
"""

import sys
import argparse
import os
import re
from datetime import datetime, date

from config import Config
from email_handler import EmailHandler
from pdf_downloader import PDFDownloader
from paper_summarizer import PaperSummarizer
from report_generator import ReportGenerator
from arxiv_fetcher import ArxivFetcher


def _normalize_paper_url(url: str) -> str:
    """arXiv 链接归一化为 arxiv:<id>（去版本号），其他按小写+去尾斜杠。"""
    m = re.search(r'arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})', url, re.IGNORECASE)
    if m:
        return f"arxiv:{m.group(1)}"
    return url.lower().rstrip('/').removesuffix('.pdf')


def _normalize_paper_title(title: str) -> str:
    return re.sub(r'\s+', ' ', title or '').strip().lower()


def _dedupe_papers(papers):
    """按 URL + 标题 双键去重，保留首次出现的顺序。"""
    seen_url = set()
    seen_title = set()
    deduped = []
    for p in papers:
        url_key = _normalize_paper_url(p.get('url', ''))
        title_key = _normalize_paper_title(p.get('title', ''))
        if url_key and url_key in seen_url:
            continue
        if title_key and title_key in seen_title:
            continue
        if url_key:
            seen_url.add(url_key)
        if title_key:
            seen_title.add(title_key)
        deduped.append(p)
    return deduped


def _scholar_download_dir(start_date, end_date) -> str:
    """给 scholar 模式选择下载目录：指定日期时按日期建子目录，避免混淆。"""
    base = Config.DOWNLOAD_DIR
    if not start_date and not end_date:
        return base
    if start_date and end_date and start_date == end_date:
        suffix = start_date.isoformat()
    else:
        suffix = f"{start_date or 'earliest'}_to_{end_date or 'latest'}"
    path = os.path.join(base, suffix)
    os.makedirs(path, exist_ok=True)
    return path


def _parse_cli_date(s: str) -> date:
    try:
        return datetime.strptime(s, '%Y-%m-%d').date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"日期格式错误: {s}，应为 YYYY-MM-DD")


def run_scholar_mode(start_date=None, end_date=None):
    """运行 Google Scholar Alerts 模式

    Args:
        start_date: 起始日期（含），None 表示不限 / 走"最近一天"逻辑
        end_date: 结束日期（含），None 表示不限 / 走"最近一天"逻辑
    """
    print("=" * 80)
    print("🎓 Scholar Alerts 论文自动摘要系统")
    print("=" * 80)
    print(f"运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if start_date or end_date:
        print(f"指定日期范围: {start_date or '不限'} 至 {end_date or '不限'}")
    print()

    # 1. 验证配置
    print("📋 步骤 1/5: 验证配置...")
    Config.validate()
    print("✓ 配置验证通过\n")

    # 2. 连接邮箱并获取邮件
    print("📧 步骤 2/5: 连接邮箱并获取Scholar Alerts邮件...")
    email_handler = EmailHandler(
        Config.EMAIL_ADDRESS,
        Config.EMAIL_PASSWORD,
        Config.IMAP_SERVER,
        Config.IMAP_PORT
    )

    if not email_handler.connect():
        print("✗ 无法连接到邮箱，程序退出")
        return 1, None, None

    # 获取 Scholar Alerts 邮件（按日期范围或最近一天）
    emails = email_handler.get_today_scholar_alerts(
        Config.SCHOLAR_ALERTS_SENDER,
        start_date=start_date,
        end_date=end_date,
    )
    email_handler.disconnect()

    if not emails:
        if start_date or end_date:
            print(f"ℹ️  指定范围 {start_date or '不限'} 至 {end_date or '不限'} 内没有Scholar Alerts邮件")
        else:
            print("ℹ️  最近没有收到Scholar Alerts邮件")
        return 0, None, None

    # 汇总所有论文链接
    all_papers = []
    for email_data in emails:
        all_papers.extend(email_data['paper_links'])

    before_dedupe = len(all_papers)
    all_papers = _dedupe_papers(all_papers)
    if before_dedupe != len(all_papers):
        print(f"✓ 去重后 {len(all_papers)} 篇论文（原始 {before_dedupe} 篇，重复 {before_dedupe - len(all_papers)} 篇）\n")
    else:
        print(f"✓ 共找到 {len(all_papers)} 篇论文\n")

    if not all_papers:
        print("ℹ️  邮件中没有找到论文链接")
        return 0, None, None

    # 3. 下载PDF（只下载arXiv论文）
    download_dir = _scholar_download_dir(start_date, end_date)
    print(f"⬇️  步骤 3/5: 下载arXiv PDF文件到 {download_dir}...")
    downloader = PDFDownloader(download_dir)
    downloaded_papers = downloader.download_papers(all_papers, arxiv_only=True)
    
    if not downloaded_papers:
        print("⚠️  没有成功下载任何arXiv PDF文件")
        return 0, None, None
    
    print(f"\n✓ 成功下载 {len(downloaded_papers)} 篇arXiv论文\n")
    
    return 0, downloaded_papers, "Scholar Alerts"


def run_arxiv_mode(categories=None):
    """运行 arXiv API 模式
    
    Args:
        categories: arXiv分类列表，默认为 ['cs.DC', 'cs.OS']
    """
    print("=" * 80)
    print("📚 arXiv API 论文自动摘要系统")
    print("=" * 80)
    print(f"运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    if categories is None:
        categories = ['cs.DC', 'cs.OS']
    
    # 1. 验证配置
    print("📋 步骤 1/4: 验证配置...")
    Config.validate()
    print("✓ 配置验证通过\n")
    
    # 2. 从arXiv获取论文
    print("📚 步骤 2/4: 从arXiv获取论文...")
    fetcher = ArxivFetcher(categories)
    arxiv_papers = fetcher.fetch_today_papers(max_results_per_category=100, days_back=5)
    
    if not arxiv_papers:
        print("ℹ️  今天没有新论文")
        return 0, None, None
    
    print(f"✓ 共获取 {len(arxiv_papers)} 篇论文\n")
    
    # 3. 下载PDF
    print(f"⬇️  步骤 3/4: 下载PDF文件到 {Config.DOWNLOAD_DIR}...")
    
    # 转换为下载器格式
    papers_to_download = fetcher.papers_to_download_format(arxiv_papers)
    
    downloader = PDFDownloader(Config.DOWNLOAD_DIR)
    downloaded_papers = downloader.download_papers(papers_to_download, arxiv_only=False)
    
    if not downloaded_papers:
        print("✗ 没有成功下载任何PDF文件")
        return 1, None, None
    
    print(f"\n✓ 成功下载 {len(downloaded_papers)}/{len(papers_to_download)} 篇论文\n")
    
    return 0, downloaded_papers, f"arXiv API ({', '.join(categories)})"


def run_arxiv_email_mode():
    """运行 arXiv 邮件订阅模式
    
    从邮箱中获取 arXiv 每日订阅邮件，解析论文列表后下载并总结。
    """
    print("=" * 80)
    print("📬 arXiv 邮件订阅 论文自动摘要系统")
    print("=" * 80)
    print(f"运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    # 1. 验证配置
    print("📋 步骤 1/4: 验证配置...")
    Config.validate()
    print("✓ 配置验证通过\n")
    
    # 2. 连接邮箱并获取arXiv订阅邮件
    print("📬 步骤 2/4: 连接邮箱并获取arXiv每日订阅邮件...")
    email_handler = EmailHandler(
        Config.EMAIL_ADDRESS,
        Config.EMAIL_PASSWORD,
        Config.IMAP_SERVER,
        Config.IMAP_PORT
    )
    
    if not email_handler.connect():
        print("✗ 无法连接到邮箱，程序退出")
        return 1, None, None
    
    # 获取arXiv每日订阅邮件中的论文
    arxiv_papers = email_handler.get_arxiv_daily_emails(
        sender=Config.ARXIV_SENDER
    )
    email_handler.disconnect()
    
    if not arxiv_papers:
        print("ℹ️  最近没有收到arXiv每日订阅邮件，或邮件中没有解析到论文")
        return 0, None, None
    
    print(f"\n✓ 共解析到 {len(arxiv_papers)} 篇论文\n")
    download_dir = Config.DOWNLOAD_DIR + datetime.now().strftime('%Y-%m-%d')
    os.makedirs(download_dir, exist_ok=True)
    # 3. 下载PDF
    print(f"⬇️  步骤 3/4: 下载PDF文件到 {download_dir}...")
    
    # 转换为下载器需要的格式
    papers_to_download = [
        {'title': p['title'], 'url': p['pdf_url']}
        for p in arxiv_papers
    ]
    
    downloader = PDFDownloader(download_dir)
    downloaded_papers = downloader.download_papers(papers_to_download, arxiv_only=False)
    
    if not downloaded_papers:
        print("✗ 没有成功下载任何PDF文件")
        return 1, None, None
    
    print(f"\n✓ 成功下载 {len(downloaded_papers)}/{len(papers_to_download)} 篇论文\n")
    
    return 0, downloaded_papers, "arXiv 邮件订阅"


def generate_summaries_and_report(downloaded_papers, source_name):
    """生成摘要和报告（所有模式共用）
    
    每完成一篇论文摘要就即时写入MD报告文件，最后追加综合分析。
    
    Args:
        downloaded_papers: 已下载的论文列表
        source_name: 论文来源名称
    """
    # 4. 生成论文摘要（每篇即时导出到MD）
    print("🤖 使用Qwen-Plus生成论文摘要...")
    summarizer = PaperSummarizer(
        Config.DASHSCOPE_API_KEY,
        Config.DASHSCOPE_BASE_URL,
        Config.QWEN_MODEL,
        prompts_dir=Config.PROMPTS_DIR,
        reports_dir=Config.REPORTS_DIR,
    )
    summaries = summarizer.summarize_papers(downloaded_papers, source_name=source_name)
    
    # 5. 生成每日综合报告（追加到同一个MD文件）
    print("\n📝 生成每日综合报告...")
    summarizer.generate_daily_report(summaries)
    
    # 打印统计
    success_count = sum(1 for s in summaries if s.get('success', False))
    fail_count = len(summaries) - success_count
    report_path = summarizer.get_report_path()
    
    print("\n" + "=" * 80)
    print("📊 处理统计")
    print("=" * 80)
    print(f"总论文数: {len(summaries)}")
    print(f"成功总结: {success_count}")
    print(f"失败数量: {fail_count}")
    
    print("\n" + "=" * 80)
    print("✅ 所有任务完成!")
    print(f"📄 报告位置: {report_path}")
    print(f"📁 PDF位置: {Config.DOWNLOAD_DIR}")
    print(f"📊 论文来源: {source_name}")
    print("=" * 80)


def main():
    """主程序"""
    parser = argparse.ArgumentParser(
        description='论文自动摘要系统',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
模式说明:
  scholar       从Google Scholar Alerts邮件获取论文
  arxiv         从arXiv API获取指定主题的当天论文
  arxiv-email   从arXiv每日订阅邮件获取论文（默认）

示例:
  %(prog)s                                         # 默认arXiv邮件模式
  %(prog)s --mode arxiv-email                      # arXiv邮件订阅模式
  %(prog)s --mode scholar                          # Scholar模式（最近一天）
  %(prog)s --mode scholar --date 2026-04-15        # Scholar模式 指定某一天
  %(prog)s --mode scholar --start-date 2026-04-10 --end-date 2026-04-15  # Scholar模式 指定区间
  %(prog)s --mode arxiv                            # arXiv API模式(cs.DC和cs.OS)
  %(prog)s --mode arxiv --categories cs.DC cs.AI   # 自定义分类
        '''
    )
    
    parser.add_argument(
        '--mode',
        choices=['scholar', 'arxiv', 'arxiv-email'],
        default='arxiv-email',
        help='运行模式 (默认: arxiv-email)'
    )
    
    parser.add_argument(
        '--categories',
        nargs='+',
        default=['cs.DC', 'cs.OS'],
        help='arXiv分类列表，仅arXiv API模式有效 (默认: cs.DC cs.OS)'
    )

    parser.add_argument(
        '--date',
        type=_parse_cli_date,
        help='指定单天 YYYY-MM-DD（仅 scholar 模式，按邮件头原始日期过滤）'
    )
    parser.add_argument(
        '--start-date',
        type=_parse_cli_date,
        help='日期范围起始 YYYY-MM-DD（仅 scholar 模式）'
    )
    parser.add_argument(
        '--end-date',
        type=_parse_cli_date,
        help='日期范围结束 YYYY-MM-DD（仅 scholar 模式）'
    )

    args = parser.parse_args()

    # --date 与 --start-date/--end-date 互斥
    if args.date and (args.start_date or args.end_date):
        parser.error('--date 不能与 --start-date / --end-date 同时使用')

    start_date = args.date or args.start_date
    end_date = args.date or args.end_date

    if start_date and end_date and start_date > end_date:
        parser.error(f'--start-date ({start_date}) 不能晚于 --end-date ({end_date})')

    if (start_date or end_date) and args.mode != 'scholar':
        parser.error('--date / --start-date / --end-date 目前仅支持 scholar 模式')

    try:
        # 根据模式运行
        if args.mode == 'scholar':
            exit_code, downloaded_papers, source = run_scholar_mode(
                start_date=start_date, end_date=end_date
            )
        elif args.mode == 'arxiv':
            exit_code, downloaded_papers, source = run_arxiv_mode(args.categories)
        else:  # arxiv-email
            exit_code, downloaded_papers, source = run_arxiv_email_mode()
        
        # 如果有下载的论文，生成摘要和报告
        if exit_code == 0 and downloaded_papers:
            generate_summaries_and_report(downloaded_papers, source)
        
        return exit_code
        
    except KeyboardInterrupt:
        print("\n\n⚠️  用户中断程序")
        return 130
    
    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
