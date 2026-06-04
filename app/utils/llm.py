from langchain_openai import ChatOpenAI

from app.config import settings


def get_llm(streaming: bool = False) -> ChatOpenAI:
    """获取 DeepSeek LLM 实例"""
    return ChatOpenAI(
        model="deepseek-v4-flash",
        openai_api_key=settings.DEEPSEEK_API_KEY,
        openai_api_base=settings.DEEPSEEK_BASE_URL,
        temperature=1.2,
        streaming=streaming,
    )
