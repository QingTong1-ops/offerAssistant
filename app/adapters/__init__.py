"""后端基础设施适配层：把 agent 层的端口接到具体实现（数据库 / LLM）。"""

from app.adapters.agent_adapters import build_agent_dependencies

__all__ = ["build_agent_dependencies"]
