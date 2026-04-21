#!/usr/bin/env python3
"""
arXiv 论文获取器
根据指定的主题分类获取当天提交的论文

注意：arXiv官方推荐使用 urllib 而非 requests 库访问 API，
      使用 requests 容易触发 429 限流。
"""

import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, date, timedelta
from typing import List, Dict
import time


class ArxivFetcher:
    """从arXiv API获取论文"""
    
    # arXiv API base URL
    API_BASE = "http://export.arxiv.org/api/query"
    
    # User-Agent（arXiv要求提供合理的UA）
    USER_AGENT = "PaperSummarizer/1.0 (Research Assistant)"
    
    # 支持的主题分类
    SUPPORTED_CATEGORIES = {
        'cs.DC': 'Distributed, Parallel, and Cluster Computing',
        'cs.OS': 'Operating Systems',
        'cs.AI': 'Artificial Intelligence',
        'cs.LG': 'Machine Learning',
        'cs.CV': 'Computer Vision',
        'cs.CL': 'Computation and Language',
        'cs.DB': 'Databases',
        'cs.NE': 'Neural and Evolutionary Computing',
        'cs.SE': 'Software Engineering',
        'cs.SY': 'Systems and Control',
    }
    
    def __init__(self, categories: List[str] = None):
        """
        初始化
        
        Args:
            categories: 要获取的主题分类列表，如 ['cs.DC', 'cs.OS']
        """
        if categories is None:
            categories = ['cs.DC', 'cs.OS', 'cs.CV']
        
        # 验证分类
        for cat in categories:
            if cat not in self.SUPPORTED_CATEGORIES:
                raise ValueError(f"不支持的分类: {cat}. 支持的分类: {list(self.SUPPORTED_CATEGORIES.keys())}")
        
        self.categories = categories
    
    def fetch_today_papers(self, max_results_per_category: int = 100, days_back: int = 5) -> List[Dict]:
        """
        获取最近几天提交的论文
        
        注意：arXiv的公告日期(announcement date)和提交日期(submission date)不同。
        周一公告的论文可能是几天前提交的，所以我们查询最近5天的论文。
        
        Args:
            max_results_per_category: 每个分类最多获取的论文数
            days_back: 回溯天数（默认5天，包括周末）
        
        Returns:
            论文列表，每篇论文包含标题、作者、摘要、URL等信息
        """
        today = date.today()
        cutoff_date = today - timedelta(days=days_back)
        
        print(f"📚 获取 arXiv 最新论文...")
        print(f"   分类: {', '.join(self.categories)}")
        print(f"   查询范围: {cutoff_date.strftime('%Y-%m-%d')} 至 {today.strftime('%Y-%m-%d')} (最近{days_back}天)")
        print(f"   说明: arXiv周一公告的论文可能是上周五提交的")
        print()
        
        all_papers = []
        
        for category in self.categories:
            print(f"正在获取 {category} ({self.SUPPORTED_CATEGORIES[category]})...")
            papers = self._fetch_category_papers(category, max_results_per_category, days_back)
            
            if papers:
                print(f"  ✓ 找到 {len(papers)} 篇论文")
                all_papers.extend(papers)
            else:
                print(f"  ⚠️  最近{days_back}天没有新论文")
            
            # 避免请求过快
            time.sleep(3)
        
        print(f"\n✓ 共获取 {len(all_papers)} 篇论文")
        return all_papers
    
    def _fetch_category_papers(self, category: str, max_results: int, days_back: int = 5) -> List[Dict]:
        """
        获取单个分类的论文（使用urllib，遵循arXiv官方建议）
        
        Args:
            category: 分类名称
            max_results: 最多获取的论文数
            days_back: 回溯天数
        
        Returns:
            论文列表
        """
        # 构建查询URL
        query = f"cat:{category}"
        params = urllib.parse.urlencode({
            'search_query': query,
            'start': 0,
            'max_results': max_results,
            'sortBy': 'submittedDate',
            'sortOrder': 'descending'
        })
        url = f"{self.API_BASE}?{params}"
        
        # 重试机制（arXiv可能返回503要求等待）
        max_retries = 3
        for attempt in range(max_retries):
            try:
                req = urllib.request.Request(url)
                req.add_header('User-Agent', self.USER_AGENT)
                
                with urllib.request.urlopen(req, timeout=30) as response:
                    xml_text = response.read().decode('utf-8')
                
                # 解析XML
                papers = self._parse_arxiv_response(xml_text, category)
                
                # 只保留最近N天提交的论文
                today = date.today()
                cutoff_date = today - timedelta(days=days_back)
                
                filtered_papers = []
                for paper in papers:
                    # 优先使用updated日期，如果没有则使用published日期
                    paper_date = paper['updated_date'] or paper['published_date']
                    if paper_date and paper_date >= cutoff_date:
                        filtered_papers.append(paper)
                
                return filtered_papers
                
            except urllib.error.HTTPError as e:
                if e.code == 503:
                    # arXiv返回503时通常会在Retry-After头中告知等待时间
                    retry_after = int(e.headers.get('Retry-After', 5))
                    print(f"  ⏳ arXiv要求等待 {retry_after} 秒后重试 (第{attempt+1}次)...")
                    time.sleep(retry_after)
                elif e.code == 429:
                    wait_time = 10 * (attempt + 1)
                    print(f"  ⏳ 请求过于频繁，等待 {wait_time} 秒后重试 (第{attempt+1}次)...")
                    time.sleep(wait_time)
                else:
                    print(f"  ✗ HTTP错误 {e.code}: {e.reason}")
                    return []
            except Exception as e:
                print(f"  ✗ 获取论文失败: {e}")
                if attempt < max_retries - 1:
                    wait_time = 5 * (attempt + 1)
                    print(f"  ⏳ 等待 {wait_time} 秒后重试...")
                    time.sleep(wait_time)
                else:
                    return []
        
        print(f"  ✗ 重试 {max_retries} 次后仍然失败")
        return []
    
    def _parse_arxiv_response(self, xml_text: str, category: str) -> List[Dict]:
        """
        解析arXiv API返回的XML
        
        Args:
            xml_text: XML响应文本
            category: 论文分类
        
        Returns:
            论文列表
        """
        papers = []
        
        try:
            # 解析XML
            root = ET.fromstring(xml_text)
            
            # arXiv使用Atom命名空间
            ns = {
                'atom': 'http://www.w3.org/2005/Atom',
                'arxiv': 'http://arxiv.org/schemas/atom'
            }
            
            # 遍历所有entry
            for entry in root.findall('atom:entry', ns):
                try:
                    # 提取信息
                    title = entry.find('atom:title', ns)
                    title_text = title.text.strip().replace('\n', ' ') if title is not None else '未知标题'
                    
                    # 作者
                    authors = []
                    for author in entry.findall('atom:author', ns):
                        name = author.find('atom:name', ns)
                        if name is not None:
                            authors.append(name.text.strip())
                    
                    # 摘要
                    summary = entry.find('atom:summary', ns)
                    summary_text = summary.text.strip() if summary is not None else ''
                    
                    # arXiv ID和URL
                    arxiv_id = entry.find('atom:id', ns)
                    arxiv_url = arxiv_id.text.strip() if arxiv_id is not None else ''
                    
                    # 提取arxiv ID (例如: 2601.14434)
                    arxiv_id_short = arxiv_url.split('/')[-1] if arxiv_url else ''
                    
                    # PDF URL
                    pdf_url = f"https://arxiv.org/pdf/{arxiv_id_short}.pdf"
                    
                    # 发布日期
                    published = entry.find('atom:published', ns)
                    published_date = None
                    if published is not None:
                        try:
                            published_dt = datetime.fromisoformat(published.text.strip().replace('Z', '+00:00'))
                            published_date = published_dt.date()
                        except:
                            pass
                    
                    # 更新日期
                    updated = entry.find('atom:updated', ns)
                    updated_date = None
                    if updated is not None:
                        try:
                            updated_dt = datetime.fromisoformat(updated.text.strip().replace('Z', '+00:00'))
                            updated_date = updated_dt.date()
                        except:
                            pass
                    
                    papers.append({
                        'title': title_text,
                        'authors': authors,
                        'summary': summary_text,
                        'arxiv_id': arxiv_id_short,
                        'url': arxiv_url,
                        'pdf_url': pdf_url,
                        'category': category,
                        'published_date': published_date or updated_date,
                        'updated_date': updated_date,
                    })
                    
                except Exception as e:
                    print(f"  ⚠️  解析单篇论文失败: {e}")
                    continue
            
        except Exception as e:
            print(f"  ✗ 解析XML失败: {e}")
        
        return papers
    
    def papers_to_download_format(self, papers: List[Dict]) -> List[Dict]:
        """
        将arXiv论文格式转换为下载器需要的格式
        
        Args:
            papers: arXiv论文列表
        
        Returns:
            下载器格式的论文列表
        """
        return [
            {
                'title': paper['title'],
                'url': paper['pdf_url']
            }
            for paper in papers
        ]


if __name__ == "__main__":
    # 测试
    fetcher = ArxivFetcher(['cs.DC', 'cs.OS', 'cs.CV'])
    papers = fetcher.fetch_today_papers(max_results_per_category=50)
    
    print("\n" + "=" * 80)
    print(f"找到 {len(papers)} 篇论文:")
    print("=" * 80)
    
    for i, paper in enumerate(papers[:5], 1):  # 只显示前5篇
        print(f"\n{i}. {paper['title']}")
        print(f"   作者: {', '.join(paper['authors'][:3])}{' 等' if len(paper['authors']) > 3 else ''}")
        print(f"   分类: {paper['category']}")
        print(f"   日期: {paper['published_date']}")
        print(f"   URL: {paper['pdf_url']}")
