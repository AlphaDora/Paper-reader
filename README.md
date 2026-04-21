# 论文自动摘要系统

自动获取论文、下载PDF并使用ChatGPT生成摘要和每日综合报告。

支持两种模式：
1. **Scholar Alerts模式**：从Google Scholar Alerts邮件获取论文
2. **arXiv模式**：从arXiv获取指定主题的最新论文

## 功能特点

- ✅ 自动从Google Scholar Alerts邮件获取论文
- ✅ 自动从arXiv API获取指定分类的最新论文
- ✅ 智能提取论文链接（解析Google Scholar重定向URL）
- ✅ 只下载arXiv论文PDF
- ✅ 使用Google Gemini生成论文摘要
- ✅ 生成每日综合分析报告
- ✅ 邮件日期智能过滤（避免时区问题）

## 安装

1. 创建虚拟环境：
```bash
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
```

2. 安装依赖：
```bash
pip install -r requirements.txt
```

3. 配置系统：
```bash
cp config.properties.example config.properties
# 编辑 config.properties，填入你的配置信息
```

### 配置说明 (`config.properties`)

```properties
# 邮箱配置（用于Scholar Alerts模式）
email_address=your_email@qq.com
email_password=your_authorization_code  # QQ邮箱需要使用授权码
imap_server=imap.qq.com
imap_port=993

# Google Scholar配置
scholar_alerts_sender=scholaralerts-noreply@google.com

# Gemini配置
gemini_api_key=your_gemini_api_key_here
gemini_model=gemini-2.0-flash-exp  # 或 gemini-1.5-flash

# 存储目录
download_dir=./papers
reports_dir=./reports
```

## 使用方法

### 1. Scholar Alerts 模式（默认）

从Google Scholar Alerts邮件获取论文：

```bash
python main.py
# 或
python main.py --mode scholar
```

这会：
1. 连接邮箱获取最近一天的Scholar Alerts邮件
2. 提取邮件中的论文链接
3. 只下载arXiv论文PDF
4. 使用Gemini生成摘要和报告

### 2. arXiv 模式

从arXiv获取指定主题的最新论文：

```bash
# 使用默认分类 (cs.DC, cs.OS)
python main.py --mode arxiv

# 自定义分类
python main.py --mode arxiv --categories cs.DC cs.OS cs.AI cs.CV
```

**支持的arXiv分类**：
- `cs.DC` - Distributed, Parallel, and Cluster Computing（分布式、并行与集群计算）
- `cs.OS` - Operating Systems（操作系统）
- `cs.AI` - Artificial Intelligence（人工智能）
- `cs.LG` - Machine Learning（机器学习）
- `cs.CV` - Computer Vision（计算机视觉）
- `cs.CL` - Computation and Language（计算与语言）
- `cs.DB` - Databases（数据库）
- `cs.NE` - Neural and Evolutionary Computing（神经与进化计算）
- `cs.SE` - Software Engineering（软件工程）
- `cs.SY` - Systems and Control（系统与控制）

### 示例

```bash
# 获取分布式计算和操作系统的最新论文
python main.py --mode arxiv --categories cs.DC cs.OS

# 获取计算机视觉和机器学习的最新论文
python main.py --mode arxiv --categories cs.CV cs.LG

# 使用Scholar Alerts模式
python main.py --mode scholar
```

## 输出

### PDF文件
下载的论文PDF保存在 `./papers/` 目录下：
```
papers/
├── 001_DataStates-LLM_Scalable_Checkpointing.pdf
├── 002_GPU-Accelerated_Selected_Basis.pdf
└── ...
```

### 报告
生成的Markdown报告保存在 `./reports/` 目录下：
```
reports/
└── daily_report_20260126_135530.md
```

报告内容包括：
- 每日综合分析
- 各篇论文详细摘要
- 论文元信息（作者、链接等）

## 工作原理

### Scholar Alerts 模式

1. **邮件搜索**：搜索所有来自Google Scholar的邮件
2. **日期过滤**：只处理最新100封邮件，找到最近一天有邮件的日期
3. **链接提取**：
   - 解析Google Scholar重定向URL
   - 过滤掉非论文链接（分享按钮、取消订阅等）
   - 只保留有实际标题的链接
4. **arXiv过滤**：只下载arXiv论文
5. **摘要生成**：使用Gemini API生成摘要

### arXiv 模式

1. **API查询**：通过arXiv API获取指定分类的最新论文
2. **日期过滤**：获取最近5天的论文（因为arXiv的公告日期和提交日期不同）
3. **PDF下载**：直接下载arXiv PDF
4. **摘要生成**：使用Gemini API生成摘要

## 注意事项

1. **QQ邮箱**：需要使用授权码，不是登录密码
2. **IMAP服务**：确保邮箱的IMAP服务已开启
3. **Gemini API**：需要有效的API密钥和足够的配额（在 https://aistudio.google.com/apikey 获取）
4. **arXiv日期**：arXiv的公告日期和提交日期不同，周一公告的论文可能是上周五提交的
5. **时区问题**：Scholar模式会智能处理时区差异

## 测试

测试邮箱连接和论文获取：
```bash
python test_connection.py
```

测试arXiv API：
```bash
python arxiv_fetcher.py
```

## 故障排除

### 邮箱连接失败
- 检查邮箱地址和授权码是否正确
- 确认IMAP服务已开启
- 检查IMAP服务器地址和端口

### 没有找到论文
- Scholar模式：确认今天是否收到Scholar Alerts邮件
- arXiv模式：尝试使用其他分类或扩大日期范围

### PDF下载失败
- 检查网络连接
- 部分论文可能需要付费或登录

### Gemini API错误
- 检查API密钥是否有效（可在 https://aistudio.google.com/apikey 获取）
- 确认账户有足够的配额
- 检查模型名称是否正确（推荐使用 gemini-2.0-flash-exp）

## 项目结构

```
RA/
├── main.py                 # 主程序
├── config.py              # 配置加载
├── email_handler.py       # 邮件处理
├── arxiv_fetcher.py       # arXiv API
├── pdf_downloader.py      # PDF下载
├── paper_summarizer.py    # ChatGPT摘要
├── report_generator.py    # 报告生成
├── test_connection.py     # 测试脚本
├── config.properties      # 配置文件（需要自己创建）
├── config.properties.example  # 配置模板
├── requirements.txt       # Python依赖
└── README.md             # 本文件
```

## 贡献

欢迎提交Issue和Pull Request！

## 许可

MIT License
