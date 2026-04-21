import os
from openai import OpenAI
from typing import List, Dict
from datetime import datetime
import PyPDF2


class PaperSummarizer:
    """使用Qwen-Plus总结论文，支持用户自定义prompt，每篇即时导出MD"""
    
    def __init__(self, api_key: str, base_url: str, model: str = "qwen-plus",
                 prompts_dir: str = './prompts', reports_dir: str = './reports'):
        self.client = OpenAI(
            api_key=api_key,
            base_url=base_url,
        )
        self.model = model
        self.reports_dir = reports_dir
        os.makedirs(reports_dir, exist_ok=True)
        
        # 加载prompt模板
        self.summary_system_prompt = self._load_prompt(prompts_dir, 'summary_system.txt',
            default='你是一个专业的学术论文分析助手，擅长阅读和总结科研论文。')
        self.summary_user_prompt = self._load_prompt(prompts_dir, 'summary_user.txt',
            default='请对以下学术论文进行详细摘要。论文标题：{title}\n\n论文内容：\n{text}')
        self.report_system_prompt = self._load_prompt(prompts_dir, 'report_system.txt',
            default='你是一个资深的科研顾问，擅长分析学术趋势并提供战略建议。')
        self.report_user_prompt = self._load_prompt(prompts_dir, 'report_user.txt',
            default='请对以下{count}篇论文生成综合报告：\n\n{papers_text}')
        
        print(f"✓ Prompt模板已加载 (目录: {prompts_dir})")
    
    def _load_prompt(self, prompts_dir: str, filename: str, default: str) -> str:
        """从文件加载prompt模板，文件不存在则用默认值"""
        filepath = os.path.join(prompts_dir, filename)
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if content:
                    return content
        except FileNotFoundError:
            print(f"  ⚠️ Prompt文件不存在: {filepath}，使用默认值")
        except Exception as e:
            print(f"  ⚠️ 读取Prompt文件失败: {filepath}, {e}，使用默认值")
        return default
    
    def summarize_papers(self, papers: List[Dict], source_name: str = "arXiv") -> List[Dict]:
        """批量总结论文，每完成一篇即时写入MD报告文件
        
        Args:
            papers: 论文列表
            source_name: 论文来源名称
        
        Returns:
            摘要列表
        """
        summaries = []
        
        # 创建报告文件
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_filename = f"daily_report_{timestamp}.md"
        report_path = os.path.join(self.reports_dir, report_filename)
        self._report_path = report_path
        
        # 写入报告头部
        header = f"# 每日论文报告\n\n"
        header += f"**生成时间**: {datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')}\n\n"
        header += f"**论文来源**: {source_name}\n\n"
        header += f"**论文总数**: {len(papers)} 篇\n\n"
        header += "=" * 80 + "\n\n"
        header += "# 📚 各篇论文详细摘要\n\n"
        
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(header)
        
        print(f"📄 报告文件: {report_path}\n")
        
        for idx, paper in enumerate(papers, 1):
            print(f"[{idx}/{len(papers)}] 总结论文: {paper['title'][:60]}...")
            
            # 提取PDF文本
            text = self._extract_text_from_pdf(paper['filepath'])
            
            if not text or len(text.strip()) < 100:
                print(f"  ✗ 无法提取有效文本")
                paper_result = {
                    **paper,
                    'summary': '无法提取论文内容',
                    'success': False
                }
                summaries.append(paper_result)
                self._append_paper_to_report(report_path, idx, paper_result)
                continue
            
            # 生成摘要
            summary = self._generate_summary(text, paper['title'])
            
            if summary:
                print(f"  ✓ 摘要生成成功，已写入报告")
                paper_result = {
                    **paper,
                    'summary': summary,
                    'success': True
                }
            else:
                print(f"  ✗ 摘要生成失败")
                paper_result = {
                    **paper,
                    'summary': '摘要生成失败',
                    'success': False
                }
            
            summaries.append(paper_result)
            # 即时追加写入MD
            self._append_paper_to_report(report_path, idx, paper_result)
        
        return summaries
    
    def _append_paper_to_report(self, report_path: str, idx: int, paper: Dict):
        """将单篇论文摘要追加写入MD报告"""
        with open(report_path, 'a', encoding='utf-8') as f:
            f.write(f"## {idx}. {paper['title']}\n\n")
            f.write(f"**原文链接**: {paper['url']}\n\n")
            if paper.get('pdf_url'):
                f.write(f"**PDF链接**: {paper['pdf_url']}\n\n")
            f.write(f"**本地文件**: {os.path.basename(paper['filepath'])}\n\n")
            
            if paper.get('success', False):
                f.write(f"{paper['summary']}\n\n")
            else:
                f.write(f"⚠️ {paper['summary']}\n\n")
            
            f.write("-" * 80 + "\n\n")
    
    def get_report_path(self) -> str:
        """获取当前报告文件路径"""
        return getattr(self, '_report_path', '')
    
    def _extract_text_from_pdf(self, pdf_path: str, max_pages: int = 10) -> str:
        """从PDF中提取文本（只读前几页以节省token）"""
        try:
            with open(pdf_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                num_pages = len(pdf_reader.pages)
                pages_to_read = min(num_pages, max_pages)
                
                text = ""
                for page_num in range(pages_to_read):
                    page = pdf_reader.pages[page_num]
                    text += page.extract_text()
                
                return text.strip()
                
        except Exception as e:
            print(f"  ✗ PDF文本提取失败: {e}")
            return ""
    
    def _generate_summary(self, text: str, title: str) -> str:
        """使用LLM生成论文摘要（使用用户配置的prompt）"""
        try:
            max_chars = 20000
            if len(text) > max_chars:
                text = text[:max_chars] + "...\n[文本已截断]"
            
            user_prompt = self.summary_user_prompt.format(title=title, text=text)
            
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {'role': 'system', 'content': self.summary_system_prompt},
                    {'role': 'user', 'content': user_prompt},
                ],
                temperature=0.3,
                max_tokens=1500,
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            print(f"  ✗ Qwen API调用失败: {e}")
            return None
    
    def generate_daily_report(self, summaries: List[Dict]) -> str:
        """生成每日总结报告并追加到MD文件"""
        print(f"\n生成每日总结报告...")
        
        if not summaries:
            return "今日没有论文需要总结。"
        
        # 准备所有论文的摘要文本
        papers_text = ""
        for idx, paper in enumerate(summaries, 1):
            if paper.get('success', False):
                papers_text += f"\n## 论文 {idx}: {paper['title']}\n\n"
                papers_text += f"{paper['summary']}\n\n"
                papers_text += f"原文链接: {paper['url']}\n\n"
                papers_text += "-" * 80 + "\n"
        
        if not papers_text:
            return "今日的论文均无法成功总结。"
        
        try:
            user_prompt = self.report_user_prompt.format(
                count=len(summaries),
                papers_text=papers_text
            )
            
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {'role': 'system', 'content': self.report_system_prompt},
                    {'role': 'user', 'content': user_prompt},
                ],
                temperature=0.5,
                max_tokens=2500,
            )
            
            daily_report = response.choices[0].message.content.strip()
            print(f"  ✓ 每日报告生成成功")
            
            # 追加到MD文件
            report_path = self.get_report_path()
            if report_path:
                with open(report_path, 'a', encoding='utf-8') as f:
                    f.write("=" * 80 + "\n\n")
                    f.write("# 📊 每日综合分析\n\n")
                    f.write(daily_report + "\n")
            
            return daily_report
            
        except Exception as e:
            print(f"  ✗ 生成每日报告失败: {e}")
            return self._generate_simple_report(summaries)
    
    def _generate_simple_report(self, summaries: List[Dict]) -> str:
        """生成简单的汇总报告（备用方案）"""
        report = f"# 每日论文报告\n\n"
        report += f"今日共处理 {len(summaries)} 篇论文\n\n"
        
        for idx, paper in enumerate(summaries, 1):
            report += f"## {idx}. {paper['title']}\n\n"
            if paper.get('success', False):
                report += f"{paper['summary']}\n\n"
            else:
                report += f"摘要生成失败\n\n"
            report += f"链接: {paper['url']}\n\n"
            report += "-" * 80 + "\n\n"
        
        return report
