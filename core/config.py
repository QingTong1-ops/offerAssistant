import os
from dotenv import load_dotenv


load_dotenv()


class Config:
    """应用配置"""
    # DeepSeek API 配置
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    
    # 服务器配置
    HOST = os.getenv("HOST", "0.0.0.0")
    PORT = int(os.getenv("PORT", 8000))
    
    # PDF 解析配置
    MAX_PDF_SIZE = 10 * 1024 * 1024  # 10MB
