import imaplib
import email
from email.header import decode_header
from email.utils import parsedate_to_datetime
from datetime import datetime, date
from typing import List, Dict, Optional
import re
from bs4 import BeautifulSoup


class EmailHandler:
    """处理邮箱连接和邮件获取"""
    
    def __init__(self, email_address: str, password: str, 
                 imap_server: str, imap_port: int):
        self.email_address = email_address
        self.password = password
        self.imap_server = imap_server
        self.imap_port = imap_port
        self.mail = None
    
    def connect(self):
        """连接到IMAP服务器"""
        try:
            self.mail = imaplib.IMAP4_SSL(self.imap_server, self.imap_port)
            self.mail.login(self.email_address, self.password)
            print(f"✓ 成功连接到邮箱: {self.email_address}")
            return True
        except Exception as e:
            print(f"✗ 连接邮箱失败: {e}")
            return False
    
    def disconnect(self):
        """断开连接"""
        if self.mail:
            try:
                self.mail.close()
                self.mail.logout()
            except:
                pass
    
    # =====================================================
    # arXiv 每日订阅邮件处理
    # =====================================================
    
    def get_arxiv_daily_emails(self, sender: str = 'no-reply@arXiv.org') -> List[Dict]:
        """获取最近一次的arXiv cs每日订阅邮件
        
        注意：QQ邮箱IMAP搜索不支持条件过滤，所有搜索都返回全部邮件。
        因此改为从最新邮件往回逐封检查 FROM 和 SUBJECT 头，
        找到第一封匹配的 arXiv cs daily mailing 即停止。
        
        Args:
            sender: arXiv发件人地址
        
        Returns:
            论文列表，每篇包含 title, authors, arxiv_id, url, pdf_url, abstract
        """
        if not self.mail:
            raise Exception("未连接到邮箱，请先调用connect()")
        
        self.mail.select('INBOX')
        
        try:
            # 获取所有邮件ID
            status, messages = self.mail.search(None, 'ALL')
            if status != 'OK':
                print("✗ 获取邮件列表失败")
                return []
            
            email_ids = messages[0].split()
            total_emails = len(email_ids)
            
            if total_emails == 0:
                print("✗ 收件箱为空")
                return []
            
            print(f"收件箱共 {total_emails} 封邮件，从最新开始查找arXiv cs订阅...")
            
            # 从最新往回找，最多检查100封
            max_check = min(100, total_emails)
            target_email_id = None
            
            for i in range(max_check):
                eid = email_ids[-(i + 1)]
                try:
                    status, data = self.mail.fetch(
                        eid, '(BODY[HEADER.FIELDS (FROM SUBJECT)])'
                    )
                    if status != 'OK':
                        continue
                    
                    header = data[0][1].decode('utf-8', errors='ignore')
                    from_line = ''
                    subj_line = ''
                    
                    from_m = re.search(r'From: (.+)', header, re.IGNORECASE)
                    if from_m:
                        from_line = from_m.group(1).strip()
                    
                    subj_m = re.search(r'Subject: (.+)', header, re.IGNORECASE)
                    if subj_m:
                        subj_line = subj_m.group(1).strip()
                    
                    # 匹配条件：发件人含 arXiv + 主题含 cs daily
                    if 'arxiv' in from_line.lower() and 'cs daily' in subj_line.lower():
                        target_email_id = eid
                        print(f"✓ 第{i+1}封找到匹配! Subject: {subj_line}")
                        break
                        
                except Exception:
                    pass
            
            if not target_email_id:
                print(f"✗ 最近 {max_check} 封邮件中没有找到arXiv cs订阅")
                return []
            
            # 解析这封邮件中的论文
            print(f"  正在解析论文列表...")
            papers = self._parse_arxiv_email(target_email_id)
            
            if papers:
                print(f"✓ 共解析到 {len(papers)} 篇论文")
            else:
                print("⚠️  未解析到论文")
            
            return papers
            
        except Exception as e:
            print(f"✗ 获取arXiv邮件时出错: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def _parse_arxiv_email(self, email_id) -> List[Dict]:
        """解析单封arXiv每日订阅邮件，提取论文信息
        
        arXiv每日邮件的典型格式（纯文本）：
        
        ------------------------------------------------------------------------------
        \\
        arXiv:2601.12345
        Date: ...
        
        Title: Some Paper Title
        Authors: Author1, Author2
        Categories: cs.DC
        \\
          Abstract text here...
        \\
        ------------------------------------------------------------------------------
        """
        try:
            status, msg_data = self.mail.fetch(email_id, '(RFC822)')
            if status != 'OK':
                return []
            
            email_body = msg_data[0][1]
            email_message = email.message_from_bytes(email_body)
            
            # 获取纯文本内容
            body = self._get_plain_text_body(email_message)
            
            if not body:
                # 如果没有纯文本，尝试从HTML中提取
                body = self._get_email_body(email_message)
                # 去掉HTML标签
                if '<' in body:
                    soup = BeautifulSoup(body, 'html.parser')
                    body = soup.get_text()
            
            if not body:
                return []
            
            return self._parse_arxiv_text(body)
            
        except Exception as e:
            print(f"    ✗ 解析邮件失败: {e}")
            return []
    
    def _get_plain_text_body(self, email_message) -> str:
        """优先获取邮件的纯文本内容"""
        if email_message.is_multipart():
            for part in email_message.walk():
                if part.get_content_type() == "text/plain":
                    try:
                        payload = part.get_payload(decode=True)
                        if payload:
                            return self._decode_payload(payload, part)
                    except:
                        pass
        else:
            if email_message.get_content_type() == "text/plain":
                try:
                    payload = email_message.get_payload(decode=True)
                    if payload:
                        return self._decode_payload(payload, email_message)
                except:
                    pass
        return ""
    
    def _parse_arxiv_text(self, text: str) -> List[Dict]:
        """解析arXiv每日邮件的纯文本内容，提取论文信息
        
        支持多种arXiv邮件格式：
        1. 带 arXiv:XXXX.XXXXX 标识的格式
        2. 带 Title: / Authors: 字段的格式
        3. 带 https://arxiv.org/abs/XXXX.XXXXX 链接的格式
        """
        papers = []
        
        # 策略1：通过 arXiv ID 标记分割论文块
        # 匹配 arXiv:XXXX.XXXXX 或 Paper: arXiv:XXXX.XXXXX
        arxiv_id_pattern = re.compile(
            r'(?:^|\n)\s*(?:arXiv:|Paper:\s*arXiv:)\s*(\d{4}\.\d{4,5}(?:v\d+)?)',
            re.MULTILINE
        )
        
        # 查找所有arXiv ID的位置
        matches = list(arxiv_id_pattern.finditer(text))
        
        if matches:
            for i, match in enumerate(matches):
                arxiv_id = match.group(1)
                # 提取该论文的文本块（到下一个论文或文本末尾）
                start = match.start()
                end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
                block = text[start:end]
                
                paper = self._parse_paper_block(block, arxiv_id)
                if paper:
                    papers.append(paper)
        
        # 策略2：如果策略1没找到，尝试通过URL提取
        if not papers:
            url_pattern = re.compile(
                r'https?://arxiv\.org/abs/(\d{4}\.\d{4,5}(?:v\d+)?)',
                re.MULTILINE
            )
            url_matches = list(url_pattern.finditer(text))
            
            if url_matches:
                for i, match in enumerate(url_matches):
                    arxiv_id = match.group(1)
                    start = max(0, match.start() - 500)
                    end = url_matches[i + 1].start() if i + 1 < len(url_matches) else min(len(text), match.end() + 1000)
                    block = text[start:end]
                    
                    paper = self._parse_paper_block(block, arxiv_id)
                    if paper:
                        papers.append(paper)
        
        # 策略3：如果前两种都没找到，尝试用分隔符分割
        if not papers:
            # 按常见分隔符分割
            blocks = re.split(r'-{10,}|={10,}|\\\\', text)
            for block in blocks:
                # 在块中查找arXiv ID
                id_match = re.search(r'(\d{4}\.\d{4,5}(?:v\d+)?)', block)
                if id_match:
                    paper = self._parse_paper_block(block, id_match.group(1))
                    if paper:
                        papers.append(paper)
        
        return papers
    
    def _parse_paper_block(self, block: str, arxiv_id: str) -> Optional[Dict]:
        """从文本块中解析单篇论文信息"""
        # 清理arXiv ID中的版本号
        base_id = re.sub(r'v\d+$', '', arxiv_id)
        
        # 提取标题
        title = None
        title_match = re.search(r'Title:\s*(.+?)(?:\n(?!\s)|$)', block, re.DOTALL)
        if title_match:
            title = title_match.group(1).strip()
            # 处理多行标题
            title = re.sub(r'\s+', ' ', title)
        
        # 提取作者
        authors = []
        authors_match = re.search(r'Authors?:\s*(.+?)(?:\nCategor|\nComment|\nJournal|\nDOI|\n\s*\\\\|\n\n)', block, re.DOTALL)
        if authors_match:
            authors_text = authors_match.group(1).strip()
            authors_text = re.sub(r'\s+', ' ', authors_text)
            authors = [a.strip() for a in re.split(r',\s*(?:and\s+)?|(?:\s+and\s+)', authors_text) if a.strip()]
        
        # 提取摘要
        abstract = ''
        # 尝试匹配 \\ 之间的摘要文本
        abstract_match = re.search(r'\\\\\s*\n(.+?)(?:\\\\\s*\n|$)', block, re.DOTALL)
        if abstract_match:
            abstract = abstract_match.group(1).strip()
            abstract = re.sub(r'\s+', ' ', abstract)
        
        # 如果没有标题，跳过
        if not title or len(title) < 5:
            return None
        
        return {
            'title': title,
            'authors': authors,
            'abstract': abstract,
            'arxiv_id': base_id,
            'url': f'https://arxiv.org/abs/{base_id}',
            'pdf_url': f'https://arxiv.org/pdf/{base_id}.pdf',
        }
    
    def get_today_scholar_alerts(self, sender: str,
                                 start_date: Optional[date] = None,
                                 end_date: Optional[date] = None) -> List[Dict]:
        """获取Scholar Alerts邮件

        - 不指定 start_date/end_date：返回最近一个有邮件的日期的所有邮件（按邮件头原始日期分组）
        - 指定日期范围：返回 [start_date, end_date] 闭区间内的所有邮件（按邮件头原始日期过滤）
          区间内没有邮件的日子会被自动跳过，返回空不报错
        """
        if not self.mail:
            raise Exception("未连接到邮箱，请先调用connect()")

        # 选择收件箱
        self.mail.select('INBOX')

        # 简单搜索：只搜索发件人，不使用IMAP的日期过滤（因为不准确）
        search_criteria = f'(FROM "{sender}")'

        try:
            status, messages = self.mail.search(None, search_criteria)

            if status != 'OK':
                print("✗ 搜索邮件失败")
                return []

            email_ids = messages[0].split()
            total_emails = len(email_ids)
            print(f"✓ 收件箱中共 {total_emails} 封邮件（含非目标发件人，将逐封过滤）")

            if total_emails == 0:
                print("✗ 没有找到任何邮件")
                return []

            if start_date is not None or end_date is not None:
                return self._fetch_alerts_in_date_range(
                    email_ids, sender, start_date, end_date
                )
            
            # 只处理最新的N封邮件（邮件ID通常按时间排序，越靠后越新）
            # 这个数量要足够大以确保能覆盖"最近一天"的所有邮件
            max_recent = 100
            if total_emails > max_recent:
                print(f"⚠️  邮件总数较多，只处理最新的 {max_recent} 封来查找最近一天的邮件")
                email_ids = email_ids[-max_recent:]  # 取最后N封（最新的）
            else:
                print(f"正在处理所有 {total_emails} 封邮件")
            
            # 快速获取所有邮件的日期（只获取邮件头）
            print(f"正在获取邮件日期...")
            email_dates = {}  # {email_id: date}
            
            for idx, email_id in enumerate(email_ids, 1):
                if idx % 20 == 0 or idx == len(email_ids):
                    print(f"  进度: {idx}/{len(email_ids)} 封...")
                
                try:
                    # 只获取邮件头中的日期字段
                    status, header_data = self.mail.fetch(email_id, '(BODY[HEADER.FIELDS (DATE)])')
                    if status != 'OK':
                        continue
                    
                    header_text = header_data[0][1].decode('utf-8', errors='ignore')
                    date_match = re.search(r'Date: (.+)', header_text, re.IGNORECASE)
                    
                    if date_match:
                        try:
                            email_date = parsedate_to_datetime(date_match.group(1))
                            email_dates[email_id] = email_date.date()
                        except Exception as e:
                            pass
                except Exception as e:
                    pass
            
            if not email_dates:
                print("✗ 无法解析任何邮件日期")
                return []
            
            # 按日期分组所有邮件
            emails_by_date = {}
            for email_id, email_date in email_dates.items():
                if email_date not in emails_by_date:
                    emails_by_date[email_date] = []
                emails_by_date[email_date].append(email_id)
            
            # 按日期从新到旧排序
            sorted_dates = sorted(emails_by_date.keys(), reverse=True)
            print(f"\n✓ 找到 {len(sorted_dates)} 个不同日期的邮件")
            
            # 尝试从最新日期开始，找到第一个有有效Scholar邮件的日期
            for date_idx, check_date in enumerate(sorted_dates[:5]):  # 最多检查最近5个日期
                email_ids_for_date = emails_by_date[check_date]
                print(f"\n检查日期: {check_date} ({len(email_ids_for_date)} 封邮件)")
                
                # 获取这些邮件的详细内容
                print(f"  正在验证邮件...")
                emails_data = []
                skip_count = 0
                error_count = 0
                
                for idx, email_id in enumerate(email_ids_for_date, 1):
                    result = self._fetch_email_with_date(email_id, sender)
                    if result == "skip_sender":
                        skip_count += 1
                    elif result is None or not result:
                        error_count += 1
                    else:
                        email_date, email_data = result
                        emails_data.append(email_data)
                
                if emails_data:
                    # 找到有效的Scholar邮件了
                    print(f"\n✓ 解析完成:")
                    print(f"  邮件日期: {check_date}")
                    print(f"  成功解析: {len(emails_data)} 封")
                    if skip_count > 0:
                        print(f"  跳过非目标: {skip_count} 封")
                    if error_count > 0:
                        print(f"  解析失败: {error_count} 封")
                    return emails_data
                else:
                    print(f"  该日期没有有效的Scholar邮件（跳过: {skip_count}, 错误: {error_count}）")
                    if date_idx < len(sorted_dates) - 1:
                        print(f"  尝试下一个日期...")
            
            print(f"\n✗ 最近 {min(5, len(sorted_dates))} 个日期内都没有找到有效的Scholar邮件")
            return []
            
        except Exception as e:
            print(f"✗ 获取邮件时出错: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def _fetch_alerts_in_date_range(self, email_ids, sender: str,
                                    start_date: Optional[date],
                                    end_date: Optional[date]) -> List[Dict]:
        """按邮件头原始日期过滤 Scholar 邮件，返回 [start_date, end_date] 闭区间内的全部邮件。

        start_date / end_date 任一为 None 时该端不设限。

        说明：QQ 邮箱 IMAP 的 `SEARCH FROM` 无效，传入的 email_ids 实际是全部收件箱邮件。
        因此这里逐封读取 FROM+DATE 头，在客户端过滤发件人和日期。
        """
        range_desc = f"{start_date or '不限'} 至 {end_date or '不限'}"
        print(f"\n按日期范围过滤: {range_desc}")
        print(f"(QQ等IMAP服务端不支持发件人过滤，在客户端逐封检查 FROM+DATE 头)")
        print(f"正在扫描邮件...")

        # 从最新往旧扫描，检查 FROM + DATE 头
        candidates = []  # [(email_id, email_date)]
        total = len(email_ids)
        sender_lower = sender.lower()
        stale_streak = 0  # 连续落在 start_date 之前的邮件数，用于早停
        STALE_BREAK = 50

        for idx, email_id in enumerate(reversed(email_ids), 1):
            if idx % 50 == 0:
                print(f"  进度: {idx}/{total} 封（已命中 {len(candidates)}）...")

            try:
                status, header_data = self.mail.fetch(
                    email_id, '(BODY[HEADER.FIELDS (FROM DATE)])'
                )
                if status != 'OK':
                    continue

                header_text = header_data[0][1].decode('utf-8', errors='ignore')

                from_match = re.search(r'^From: (.+)$', header_text, re.IGNORECASE | re.MULTILINE)
                if not from_match or sender_lower not in from_match.group(1).lower():
                    continue

                date_match = re.search(r'^Date: (.+)$', header_text, re.IGNORECASE | re.MULTILINE)
                if not date_match:
                    continue

                email_date = parsedate_to_datetime(date_match.group(1)).date()
            except Exception:
                continue

            if end_date is not None and email_date > end_date:
                continue
            if start_date is not None and email_date < start_date:
                stale_streak += 1
                if stale_streak >= STALE_BREAK:
                    print(f"  已连续 {STALE_BREAK} 封 Scholar 邮件早于 {start_date}，停止扫描")
                    break
                continue

            stale_streak = 0
            candidates.append((email_id, email_date))

        if not candidates:
            print(f"✗ 指定范围内没有 Scholar 邮件")
            return []

        print(f"\n✓ 范围内共 {len(candidates)} 封邮件，开始解析...")

        emails_data = []
        skip_count = 0
        error_count = 0
        for email_id, email_date in candidates:
            result = self._fetch_email_with_date(email_id, sender)
            if result == "skip_sender":
                skip_count += 1
            elif not result:
                error_count += 1
            else:
                _, email_data = result
                emails_data.append(email_data)

        print(f"\n✓ 解析完成:")
        print(f"  日期范围: {range_desc}")
        print(f"  成功解析: {len(emails_data)} 封")
        if skip_count > 0:
            print(f"  跳过非目标: {skip_count} 封")
        if error_count > 0:
            print(f"  解析失败: {error_count} 封")
        return emails_data

    def _fetch_email_with_date(self, email_id, expected_sender: str = None):
        """获取单封邮件的详细信息（包含日期）
        
        返回值：
        - (date, Dict): 成功解析的邮件日期和数据
        - "skip_sender": 跳过（发件人不匹配）
        - None: 错误
        """
        try:
            status, msg_data = self.mail.fetch(email_id, '(RFC822)')
            
            if status != 'OK':
                return None
            
            # 解析邮件
            email_body = msg_data[0][1]
            email_message = email.message_from_bytes(email_body)
            
            # 验证发件人（如果指定）
            if expected_sender:
                sender = email_message.get('From', '')
                if expected_sender.lower() not in sender.lower():
                    return "skip_sender"
            
            # 获取邮件日期
            date_str = email_message.get('Date', '')
            email_date = None
            if date_str:
                try:
                    email_datetime = parsedate_to_datetime(date_str)
                    email_date = email_datetime.date()
                except Exception as e:
                    print(f"  ⚠️  无法解析邮件日期: {date_str}, 错误: {e}")
                    return None
            else:
                print(f"  ⚠️  邮件缺少日期信息")
                return None
            
            # 获取主题
            subject = self._decode_subject(email_message['Subject'])
            
            # 获取邮件内容（HTML或纯文本）
            body = self._get_email_body(email_message)
            
            # 提取论文链接
            paper_links = self._extract_paper_links(body)
            
            email_data = {
                'subject': subject,
                'body': body,
                'paper_links': paper_links,
                'email_id': email_id.decode(),
                'date': email_date
            }
            
            return (email_date, email_data)
            
        except Exception as e:
            print(f"✗ 解析邮件失败: {e}")
            return None
    
    def _fetch_email(self, email_id, expected_sender: str = None, expected_date: date = None):
        """获取单封邮件的详细信息
        
        返回值：
        - Dict: 成功解析的邮件数据
        - "skip_sender": 跳过（发件人不匹配）
        - "skip_date": 跳过（日期不匹配）
        - None: 错误
        """
        try:
            status, msg_data = self.mail.fetch(email_id, '(RFC822)')
            
            if status != 'OK':
                return None
            
            # 解析邮件
            email_body = msg_data[0][1]
            email_message = email.message_from_bytes(email_body)
            
            # 验证发件人（如果指定）
            if expected_sender:
                sender = email_message.get('From', '')
                # 检查发件人地址是否包含期望的发件人
                if expected_sender.lower() not in sender.lower():
                    return "skip_sender"
            
            # 验证日期（如果指定）
            if expected_date:
                date_str = email_message.get('Date', '')
                if date_str:
                    try:
                        # 解析邮件日期
                        email_date = parsedate_to_datetime(date_str)
                        # 转换为本地日期（只比较日期，不比较时间）
                        email_date_only = email_date.date()
                        
                        # 检查是否是今天的邮件
                        if email_date_only != expected_date:
                            return "skip_date"
                    except Exception as e:
                        # 如果日期解析失败，记录但继续处理
                        print(f"  ⚠️  无法解析邮件日期: {date_str}, 错误: {e}")
            
            # 获取主题
            subject = self._decode_subject(email_message['Subject'])
            
            # 获取邮件内容（HTML或纯文本）
            body = self._get_email_body(email_message)
            
            # 提取论文链接
            paper_links = self._extract_paper_links(body)
            
            return {
                'subject': subject,
                'body': body,
                'paper_links': paper_links,
                'email_id': email_id.decode()
            }
            
        except Exception as e:
            print(f"✗ 解析邮件失败: {e}")
            return None
    
    def _decode_subject(self, subject: str) -> str:
        """解码邮件主题"""
        if subject is None:
            return ""
        
        decoded_parts = decode_header(subject)
        decoded_subject = ""
        
        for part, encoding in decoded_parts:
            if isinstance(part, bytes):
                decoded_subject += part.decode(encoding or 'utf-8', errors='ignore')
            else:
                decoded_subject += part
        
        return decoded_subject
    
    def _get_email_body(self, email_message) -> str:
        """获取邮件正文"""
        body = ""
        
        if email_message.is_multipart():
            for part in email_message.walk():
                content_type = part.get_content_type()
                
                if content_type == "text/plain":
                    try:
                        payload = part.get_payload(decode=True)
                        if payload:
                            # 尝试多种编码方式
                            body = self._decode_payload(payload, part)
                    except Exception as e:
                        print(f"  ⚠️  解析文本内容失败: {e}")
                        pass
                elif content_type == "text/html":
                    try:
                        payload = part.get_payload(decode=True)
                        if payload:
                            html_body = self._decode_payload(payload, part)
                            if not body:  # 优先使用HTML
                                body = html_body
                    except Exception as e:
                        print(f"  ⚠️  解析HTML内容失败: {e}")
                        pass
        else:
            try:
                payload = email_message.get_payload(decode=True)
                if payload:
                    body = self._decode_payload(payload, email_message)
                else:
                    body = str(email_message.get_payload())
            except Exception as e:
                print(f"  ⚠️  解析邮件内容失败: {e}")
                body = str(email_message.get_payload())
        
        return body
    
    def _decode_payload(self, payload: bytes, part) -> str:
        """智能解码邮件内容"""
        # 获取声明的字符集
        charset = part.get_content_charset()
        
        # 尝试的编码顺序
        encodings_to_try = []
        
        if charset and charset.lower() not in ['unknown-8bit', 'unknown', 'default']:
            encodings_to_try.append(charset)
        
        # 添加常见编码
        encodings_to_try.extend(['utf-8', 'gbk', 'gb2312', 'gb18030', 'iso-8859-1', 'latin1'])
        
        # 尝试各种编码
        for encoding in encodings_to_try:
            try:
                return payload.decode(encoding, errors='strict')
            except (UnicodeDecodeError, LookupError):
                continue
        
        # 如果所有编码都失败，使用 utf-8 并忽略错误
        return payload.decode('utf-8', errors='ignore')
    
    def _extract_paper_links(self, body: str) -> List[Dict[str, str]]:
        """从邮件正文中提取论文链接和标题"""
        from urllib.parse import urlparse, parse_qs
        
        papers = []
        seen_urls = set()  # 用于去重
        
        # 使用BeautifulSoup解析HTML
        soup = BeautifulSoup(body, 'html.parser')
        
        # 查找所有链接
        links = soup.find_all('a', href=True)
        
        for link in links:
            href = link['href']
            text = link.get_text(strip=True)
            
            # 排除明确的非论文链接
            exclude_patterns = [
                'scholar_share',  # 分享按钮
                'citations?',  # 引用链接
                'cancel_alert',  # 取消订阅
                'email_library_add',  # 添加到图书馆
                'view_op=',  # 操作链接
            ]
            
            if any(pattern in href for pattern in exclude_patterns):
                continue
            
            # 只保留有实际标题的链接（标题长度至少10个字符）
            if not text or len(text) < 10:
                continue
            
            # 提取真实的论文URL
            real_url = None
            
            # 情况1: Google Scholar重定向链接
            if 'scholar.google.com/scholar_url?' in href:
                try:
                    parsed = urlparse(href)
                    params = parse_qs(parsed.query)
                    if 'url' in params and params['url']:
                        real_url = params['url'][0]
                except:
                    pass
            
            # 情况2: 直接的arxiv或其他论文链接
            elif any(pattern in href for pattern in ['arxiv.org', 'doi.org', 'ieeexplore.ieee.org', 'acm.org']):
                real_url = href
            
            # 如果找到了有效URL并且未重复
            if real_url and real_url not in seen_urls:
                seen_urls.add(real_url)
                papers.append({
                    'title': text,
                    'url': real_url
                })
        
        return papers
