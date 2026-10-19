"""通用流式 tool-calling 循环

不依赖任何业务状态：接收一个已绑定的 LLM（或裸 LLM）、工具集与消息历史，
按 "模型 → (tool_calls) → 执行工具 → 回灌 → 模型 …" 的 ReAct 风格循环推进，
只把最终答案逐 token 流出，工具调用过程对调用方不可见。

设计要点（对应 langchain 0.2.6 / langchain-core 0.2.43）：
- 显式循环，不依赖 AgentExecutor / langgraph；
- 累积流式分片必须用 `+`（AIMessageChunk 没有 `.merge()`），
  `+` 会按 index 拼接 args 并自动解析出结构化 tool_calls；
- 模型决定调用工具时该轮 content 为空，因此 "只流式 content" 天然等价于
  "只流式最终答案"，无需额外过滤。
"""

import json
import logging
import time
from typing import AsyncGenerator

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)

# 步数/超时耗尽后追加的收尾提示（此时已解绑工具，模型只能给文本答案）
_EXHAUSTED_HINT = (
    "已经获取到足够的信息。请立即基于以上内容，用纯文本直接给出最终回复，"
    "不要再调用任何工具，也不要输出任何函数名或调用标记。"
)


def _stringify(result) -> str:
    """把工具返回值统一序列化为回灌给模型的字符串"""
    if isinstance(result, ToolMessage):
        return result.content if isinstance(result.content, str) else json.dumps(
            result.content, ensure_ascii=False, default=str
        )
    if isinstance(result, str):
        return result
    try:
        return json.dumps(result, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(result)


async def execute_tool_call(tool_map: dict[str, BaseTool], tool_call: dict) -> str:
    """执行单个工具调用，任何异常都收敛为 JSON 错误串回灌模型，绝不中断循环。

    Args:
        tool_map: 工具名 → BaseTool 的映射
        tool_call: 形如 {"name": ..., "args": {...}, "id": ...} 的结构化调用

    Returns:
        回灌给模型的字符串结果（成功为工具返回值序列化，失败为 {"error": ...}）
    """
    name = tool_call.get("name")
    args = tool_call.get("args") or {}

    tool = tool_map.get(name)
    if tool is None:
        logger.warning("模型请求了未知工具: %s", name)
        return json.dumps({"error": f"未知工具: {name}"}, ensure_ascii=False)

    try:
        result = await tool.ainvoke(args)
        return _stringify(result)
    except Exception as e:  # noqa: BLE001 — 工具失败需降级为文本回灌，不能冒泡中断
        logger.warning("工具 %s 执行失败: %s", name, e)
        return json.dumps({"error": f"工具 {name} 执行失败: {e}"}, ensure_ascii=False)


async def stream_tool_agent_loop(
    llm,
    tools: list[BaseTool],
    messages: list[BaseMessage],
    *,
    max_steps: int = 6,
    timeout_s: float = 90.0,
) -> AsyncGenerator[str, None]:
    """执行 tool-calling 循环，仅逐 token 产出最终答案。

    Args:
        llm: 未绑定的 ChatModel（内部按需 bind_tools）
        tools: 本轮允许使用的工具列表；为空时等价于纯 chat
        messages: 完整对话消息（system + history + 当前输入）
        max_steps: 最多工具调用轮数，防止无限循环
        timeout_s: 整体循环时间预算（秒），超时后解绑工具收尾

    Yields:
        最终答案的文本分片（工具调用过程不产出任何内容）
    """
    runnable = llm.bind_tools(list(tools)) if tools else llm
    tool_map = {t.name: t for t in tools}
    scratchpad: list[BaseMessage] = []
    deadline = time.monotonic() + timeout_s

    for _ in range(max_steps):
        if time.monotonic() > deadline:
            logger.warning("tool-calling 循环超时，转入收尾")
            break

        agg = None
        saw_tool_chunk = False

        async for chunk in runnable.astream([*messages, *scratchpad]):
            # 关键：AIMessageChunk 无 .merge()，必须用 + 累积
            agg = chunk if agg is None else agg + chunk
            if chunk.tool_call_chunks:
                saw_tool_chunk = True
            # 工具轮 content 为空；saw_tool_chunk 是纵深防御，避免"前言+工具调用"外泄
            if chunk.content and not saw_tool_chunk:
                yield chunk.content

        if agg is None:
            return

        tool_calls = getattr(agg, "tool_calls", None)
        if not tool_calls:
            return  # 无工具调用 → 本轮即最终答案

        if agg.content and saw_tool_chunk:
            logger.warning("工具轮检测到文本前言，已阻止外泄: %s", agg.content[:80])

        scratchpad.append(
            AIMessage(content=agg.content or "", tool_calls=tool_calls)
        )
        for tc in tool_calls:
            content = await execute_tool_call(tool_map, tc)
            scratchpad.append(
                ToolMessage(content=content, tool_call_id=tc.get("id") or "")
            )

    # 步数/超时耗尽：解绑工具 + 追加提示，再收尾一次
    final_messages = [*messages, *scratchpad, HumanMessage(content=_EXHAUSTED_HINT)]
    async for chunk in llm.astream(final_messages):
        if chunk.content:
            yield chunk.content
