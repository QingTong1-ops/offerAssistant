"""AI 面试 Agent 设计层（纯逻辑，不依赖后端 `app.*`）

目录结构（按阅读/复盘顺序）：
- ports.py            — 依赖倒置的端口定义（LLM/题库/简历/画像/记录）
- core/loop.py        — 通用流式 tool-calling 循环
- interview/prompts.py— System Prompt 模板 + 面试阶段状态机
- interview/memory.py — 短期会话记忆（滑动窗口）+ 长期用户画像数据类
- interview/tools.py  — 4 个工具（题库/简历/出题/评分），依赖由端口注入
- interview/agent.py  — 编排层（生命周期、阶段裁剪工具、SSE 输出）

后端实现见 `app/adapters/agent_adapters.py`。
"""

from agent.core.loop import stream_tool_agent_loop
from agent.interview.agent import InterviewAgent
from agent.interview.memory import InterviewSessionMemory, UserInterviewProfileData
from agent.interview.tools import create_interview_tools

__all__ = [
    "InterviewAgent",
    "InterviewSessionMemory",
    "UserInterviewProfileData",
    "create_interview_tools",
    "stream_tool_agent_loop",
]
