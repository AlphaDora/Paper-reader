import os
from datetime import datetime
from typing import List, Dict


class ReportGenerator:
    """生成和保存报告"""
    
    def __init__(self, reports_dir: str):
        self.reports_dir = reports_dir
        os.makedirs(reports_dir, exist_ok=True)
    
    def save_report(self, daily_report: str, summaries: List[Dict], source: str = "Scholar Alerts") -> str:
        """保存每日报告到文件
        
        Args:
            daily_report: 每日综合报告
            summaries: 论文摘要列表
            source: 论文来源（例如："Scholar Alerts" 或 "arXiv (cs.DC, cs.OS)"）
        """
        # 生成文件名
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"daily_report_{timestamp}.md"
        filepath = os.path.join(self.reports_dir, filename)
        
        # 构建完整报告
        full_report = self._build_full_report(daily_report, summaries, source)
        
        # 保存到文件
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(full_report)
        
        print(f"\n✓ 报告已保存到: {filepath}")
        return filepath
    
    def _build_full_report(self, daily_report: str, summaries: List[Dict], source: str = "Scholar Alerts") -> str:
        """构建完整的报告文档"""
        report = f"# 每日论文报告\n\n"
        report += f"**生成时间**: {datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')}\n\n"
        report += f"**论文来源**: {source}\n\n"
        report += f"**论文总数**: {len(summaries)} 篇\n\n"
        report += f"**成功总结**: {sum(1 for s in summaries if s.get('success', False))} 篇\n\n"
        report += "=" * 80 + "\n\n"
        
        # 添加每日综合报告
        report += "# 📊 每日综合分析\n\n"
        report += daily_report + "\n\n"
        report += "=" * 80 + "\n\n"
        
        # 添加各篇论文的详细摘要
        report += "# 📚 各篇论文详细摘要\n\n"
        
        for idx, paper in enumerate(summaries, 1):
            report += f"## {idx}. {paper['title']}\n\n"
            
            # 论文元信息
            report += f"**原文链接**: {paper['url']}\n\n"
            if paper.get('pdf_url'):
                report += f"**PDF链接**: {paper['pdf_url']}\n\n"
            report += f"**本地文件**: {os.path.basename(paper['filepath'])}\n\n"
            
            # 摘要内容
            if paper.get('success', False):
                report += f"{paper['summary']}\n\n"
            else:
                report += f"⚠️ {paper['summary']}\n\n"
            
            report += "-" * 80 + "\n\n"
        
        return report
    
    def print_summary_to_console(self, summaries: List[Dict]):
        """在控制台打印摘要统计"""
        print("\n" + "=" * 80)
        print("📊 处理统计")
        print("=" * 80)
        print(f"总论文数: {len(summaries)}")
        print(f"成功总结: {sum(1 for s in summaries if s.get('success', False))}")
        print(f"失败数量: {sum(1 for s in summaries if not s.get('success', False))}")
        
        if summaries:
            print("\n论文列表:")
            for idx, paper in enumerate(summaries, 1):
                status = "✓" if paper.get('success', False) else "✗"
                print(f"  {status} [{idx}] {paper['title'][:70]}")
