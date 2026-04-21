import os
import requests
from typing import List, Dict
import re
from urllib.parse import urlparse, unquote
import time


class PDFDownloader:
    """下载PDF文件"""
    
    def __init__(self, download_dir: str):
        self.download_dir = download_dir
        os.makedirs(download_dir, exist_ok=True)
    
    def download_papers(self, paper_links: List[Dict[str, str]], arxiv_only: bool = True) -> List[Dict]:
        """批量下载论文
        
        Args:
            paper_links: 论文链接列表
            arxiv_only: 是否只下载arxiv论文（默认True）
        """
        # 过滤：只保留arxiv论文
        if arxiv_only:
            original_count = len(paper_links)
            paper_links = [p for p in paper_links if 'arxiv.org' in p['url'].lower()]
            filtered_count = len(paper_links)
            
            if filtered_count < original_count:
                print(f"\n🎯 已过滤：只下载 arXiv 论文")
                print(f"  原始论文数: {original_count}")
                print(f"  arXiv论文数: {filtered_count}")
                print()
        
        if not paper_links:
            print("⚠️  没有可下载的论文")
            return []
        
        downloaded_papers = []
        
        for idx, paper in enumerate(paper_links, 1):
            print(f"\n[{idx}/{len(paper_links)}] 处理: {paper['title'][:60]}...")
            
            pdf_url = self._find_pdf_url(paper['url'])
            
            if pdf_url:
                filepath = self._download_pdf(pdf_url, paper['title'], idx)
                if filepath:
                    downloaded_papers.append({
                        'title': paper['title'],
                        'url': paper['url'],
                        'pdf_url': pdf_url,
                        'filepath': filepath
                    })
                    print(f"  ✓ 下载成功: {os.path.basename(filepath)}")
                else:
                    print(f"  ✗ 下载失败")
            else:
                print(f"  ⚠ 未找到PDF链接")
            
            # 避免请求过快
            time.sleep(1)
        
        return downloaded_papers
    
    def _find_pdf_url(self, url: str) -> str:
        """尝试找到PDF的直接下载链接"""
        # 如果URL已经是PDF
        if url.lower().endswith('.pdf'):
            return url
        
        # arXiv特殊处理
        if 'arxiv.org' in url:
            # 转换为PDF链接
            arxiv_id = re.search(r'(\d+\.\d+)', url)
            if arxiv_id:
                return f"https://arxiv.org/pdf/{arxiv_id.group(1)}.pdf"
        
        # 尝试访问页面找PDF链接
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            response = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
            
            # 检查是否直接重定向到PDF
            if 'application/pdf' in response.headers.get('Content-Type', ''):
                return response.url
            
            # 在页面中查找PDF链接
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 查找PDF链接
            for link in soup.find_all('a', href=True):
                href = link['href']
                if '.pdf' in href.lower() or 'download' in href.lower():
                    # 转换为绝对URL
                    if href.startswith('http'):
                        return href
                    elif href.startswith('/'):
                        parsed = urlparse(url)
                        return f"{parsed.scheme}://{parsed.netloc}{href}"
            
        except Exception as e:
            print(f"  ⚠ 查找PDF链接时出错: {e}")
        
        return None
    
    def _download_pdf(self, pdf_url: str, title: str, idx: int) -> str:
        """下载PDF文件"""
        try:
            # 生成安全的文件名
            safe_title = self._sanitize_filename(title)
            filename = f"{idx:03d}_{safe_title[:50]}.pdf"
            filepath = os.path.join(self.download_dir, filename)
            
            # 如果文件已存在，跳过
            if os.path.exists(filepath):
                return filepath
            
            # 下载PDF
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            response = requests.get(pdf_url, headers=headers, timeout=30, stream=True)
            response.raise_for_status()
            
            # 验证是否真的是PDF
            content_type = response.headers.get('Content-Type', '')
            if 'pdf' not in content_type.lower() and not pdf_url.lower().endswith('.pdf'):
                print(f"  ⚠ 响应类型不是PDF: {content_type}")
                return None
            
            # 保存文件
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            # 验证文件大小
            if os.path.getsize(filepath) < 1000:  # 小于1KB可能不是有效PDF
                os.remove(filepath)
                print(f"  ⚠ 文件太小，可能无效")
                return None
            
            return filepath
            
        except Exception as e:
            print(f"  ✗ 下载出错: {e}")
            return None
    
    def _sanitize_filename(self, filename: str) -> str:
        """清理文件名，移除非法字符"""
        # 移除或替换非法字符
        filename = re.sub(r'[<>:"/\\|?*]', '', filename)
        filename = re.sub(r'\s+', '_', filename)
        return filename.strip('._')
