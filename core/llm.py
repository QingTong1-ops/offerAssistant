from langchain_openai import ChatOpenAI
from .config import Config


def get_llm(streaming: bool = False) -> ChatOpenAI:
    """获取LLM实例"""
    return ChatOpenAI(
        model="deepseek-chat",
        openai_api_key=Config.DEEPSEEK_API_KEY,
        openai_api_base=Config.DEEPSEEK_BASE_URL,
        temperature=1.2,
        streaming=streaming,
    )
