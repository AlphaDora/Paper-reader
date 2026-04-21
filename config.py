import os


def load_properties(file_path='config.properties'):
    """
    读取.properties配置文件
    
    Args:
        file_path: 配置文件路径
        
    Returns:
        dict: 配置项字典
    """
    properties = {}
    
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"配置文件不存在: {file_path}")
    
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            # 去除首尾空白
            line = line.strip()
            
            # 跳过空行和注释行
            if not line or line.startswith('#'):
                continue
            
            # 解析键值对
            if '=' in line:
                key, value = line.split('=', 1)
                properties[key.strip()] = value.strip()
    
    return properties


# 加载配置文件
_properties = load_properties()


class Config:
    """应用配置类"""
    
    # 邮箱配置
    EMAIL_ADDRESS = _properties.get('EMAIL_ADDRESS')
    EMAIL_PASSWORD = _properties.get('EMAIL_PASSWORD')
    IMAP_SERVER = _properties.get('IMAP_SERVER', 'imap.gmail.com')
    IMAP_PORT = int(_properties.get('IMAP_PORT', 993))
    
    # Qwen (DashScope) 配置
    DASHSCOPE_API_KEY = _properties.get('DASHSCOPE_API_KEY')
    DASHSCOPE_BASE_URL = _properties.get('DASHSCOPE_BASE_URL', 'https://dashscope.aliyuncs.com/compatible-mode/v1')
    QWEN_MODEL = _properties.get('QWEN_MODEL', 'qwen-plus')
    
    # arXiv 邮件订阅配置
    ARXIV_SENDER = _properties.get('ARXIV_SENDER', 'no-reply@arXiv.org')
    
    # 目录配置
    DOWNLOAD_DIR = _properties.get('DOWNLOAD_DIR', './papers')
    REPORTS_DIR = _properties.get('REPORTS_DIR', './reports')
    PROMPTS_DIR = _properties.get('PROMPTS_DIR', './prompts')
    PROMPTS_DIR = _properties.get('PROMPTS_DIR', './prompts')
    
    # Scholar Alerts发件人
    SCHOLAR_ALERTS_SENDER = 'scholaralerts-noreply@google.com'
    
    @classmethod
    def validate(cls):
        """验证必需的配置项"""
        required = {
            'EMAIL_ADDRESS': cls.EMAIL_ADDRESS,
            'EMAIL_PASSWORD': cls.EMAIL_PASSWORD,
            'DASHSCOPE_API_KEY': cls.DASHSCOPE_API_KEY,
        }
        
        missing = [key for key, value in required.items() if not value]
        if missing:
            raise ValueError(f"缺少必需的配置项: {', '.join(missing)}")
        
        # 创建必要的目录
        os.makedirs(cls.DOWNLOAD_DIR, exist_ok=True)
        os.makedirs(cls.REPORTS_DIR, exist_ok=True)
