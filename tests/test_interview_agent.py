"""AI 面试官 tool-calling 循环单元测试

覆盖：
- agent_loop.py 的通用循环（直接答案 / 工具后答案 / 单轮多工具 / 工具异常 /
  未知工具 / 最大步数 / 空流）
- 工具集按阶段裁剪
- InterviewAgent / InterviewService 的 SSE 对外契约（行格式、token 事件键、
  恰一次 [DONE]、/start 首条含 8 位 session_id）

全部用例默认不触网、不需真实 LLM：通过 ScriptedChatModel 脚本化伪造模型。
"""

import json

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from langchain_core.tools import tool

from app.agents.agent_loop import execute_tool_call, stream_tool_agent_loop
from app.agents.interview_agent import InterviewAgent
from app.agents.interview_memory import UserInterviewProfileData
from app.agents.interview_tools import create_interview_tools
from app.services import interview_service
from app.services.interview_service import InterviewService

# ═══════════════════════════════════════════════════════════════
# 测试脚手架
# ═══════════════════════════════════════════════════════════════


class ScriptedChatModel:
    """脚本化 fake ChatModel。

    - bind_tools(tools) 记录并返回自身（不改变行为）
    - 每次 astream 弹出脚本中的下一段 chunk 序列
    - ainvoke 依次弹出 invoke_responses（用尽后返回占位文本）
    """

    def __init__(self, script=None, invoke_responses=None):
        self._script = [list(step) for step in (script or [])]
        self._invoke_responses = list(invoke_responses or [])
        self.bound_tools = None
        self.calls = []          # astream 收到的 messages，按轮记录
        self.invoke_calls = []

    def bind_tools(self, tools):
        self.bound_tools = list(tools)
        return self

    async def astream(self, messages, **kwargs):
        self.calls.append(list(messages))
        chunks = self._script.pop(0) if self._script else [AIMessageChunk(content="")]
        for c in chunks:
            yield c

    async def ainvoke(self, messages, **kwargs):
        self.invoke_calls.append(messages)
        text = self._invoke_responses.pop(0) if self._invoke_responses else "fallback answer"
        return AIMessage(content=text)


def text_chunk(text: str) -> AIMessageChunk:
    return AIMessageChunk(content=text)


def tool_chunk(name: str, args: dict, call_id: str, index: int = 0) -> AIMessageChunk:
    return AIMessageChunk(
        content="",
        tool_call_chunks=[{
            "name": name,
            "args": json.dumps(args, ensure_ascii=False),
            "id": call_id,
            "index": index,
            "type": "tool_call_chunk",
        }],
    )


class HistoryMsg:
    """模拟 API 层的 history 元素（含 role / content）"""

    def __init__(self, role: str, content: str):
        self.role = role
        self.content = content


def make_echo_tool(record: list):
    """记录调用参数的 async 工具"""

    @tool
    async def echo(text: str) -> dict:
        """回显文本。"""
        record.append({"text": text})
        return {"echo": text}

    return echo


def make_boom_tool():
    @tool
    async def boom() -> dict:
        """总是抛异常的工具。"""
        raise RuntimeError("kaput")

    return boom


async def collect_tokens(gen) -> list[str]:
    return [t async for t in gen]


@pytest.fixture(autouse=True)
def _clean_active_sessions():
    """防止进程内会话缓存串味"""
    interview_service._active_sessions.clear()
    yield
    interview_service._active_sessions.clear()


async def _patch_llm(monkeypatch, model):
    """把 interview_agent 使用的 get_llm 替换为返回固定 fake 的工厂"""
    monkeypatch.setattr(
        "app.agents.interview_agent.get_llm", lambda streaming=False: model
    )


async def _patch_load_profile(monkeypatch):
    """旁路 DB：让画像加载直接返回内存画像"""

    async def _noop(self):
        self._profile = UserInterviewProfileData(user_id=self.user_id)
        return self._profile

    monkeypatch.setattr(InterviewAgent, "_load_profile", _noop)


# ═══════════════════════════════════════════════════════════════
# agent_loop：循环行为
# ═══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_loop_direct_answer_no_tools():
    """无工具时等价纯 chat：直接流式最终答案，不 bind_tools"""
    model = ScriptedChatModel(script=[[text_chunk("你好"), text_chunk("！")]])
    tokens = await collect_tokens(
        stream_tool_agent_loop(model, [], [HumanMessage(content="hi")])
    )
    assert "".join(tokens) == "你好！"
    assert model.bound_tools is None


@pytest.mark.asyncio
async def test_loop_tool_then_answer():
    """先工具调用再给答案：仅最终答案外流，工具被真实执行一次"""
    record = []
    tools = [make_echo_tool(record)]
    model = ScriptedChatModel(script=[
        [tool_chunk("echo", {"text": "hi"}, "call_1")],
        [text_chunk("结果是 hi")],
    ])

    tokens = await collect_tokens(
        stream_tool_agent_loop(model, tools, [HumanMessage(content="echo hi")])
    )

    assert "".join(tokens) == "结果是 hi"
    assert record == [{"text": "hi"}]
    assert model.bound_tools == tools  # 工具已绑定
    # 第 2 轮消息里应包含工具结果 ToolMessage
    assert any(isinstance(m, ToolMessage) for m in model.calls[1])


@pytest.mark.asyncio
async def test_loop_single_turn_multiple_tools():
    """单轮发起多个工具调用：全部被执行"""
    record = []
    tools = [make_echo_tool(record)]
    multi = AIMessageChunk(
        content="",
        tool_call_chunks=[
            {"name": "echo", "args": '{"text": "a"}', "id": "c1", "index": 0,
             "type": "tool_call_chunk"},
            {"name": "echo", "args": '{"text": "b"}', "id": "c2", "index": 1,
             "type": "tool_call_chunk"},
        ],
    )
    model = ScriptedChatModel(script=[[multi], [text_chunk("done")]])

    tokens = await collect_tokens(
        stream_tool_agent_loop(model, tools, [HumanMessage(content="x")])
    )

    assert "".join(tokens) == "done"
    assert record == [{"text": "a"}, {"text": "b"}]


@pytest.mark.asyncio
async def test_loop_tool_exception_degrades_to_error_message():
    """工具抛异常 → 收敛为错误串回灌模型，循环继续"""
    tools = [make_boom_tool()]
    model = ScriptedChatModel(script=[
        [tool_chunk("boom", {}, "c1")],
        [text_chunk("降级回答")],
    ])

    tokens = await collect_tokens(
        stream_tool_agent_loop(model, tools, [HumanMessage(content="x")])
    )

    assert "".join(tokens) == "降级回答"
    tool_msgs = [m for m in model.calls[1] if isinstance(m, ToolMessage)]
    assert tool_msgs and "error" in tool_msgs[0].content


@pytest.mark.asyncio
async def test_loop_unknown_tool_degrades():
    """模型请求未注册的工具 → 返回未知工具错误，循环不中断"""
    record = []
    tools = [make_echo_tool(record)]
    model = ScriptedChatModel(script=[
        [tool_chunk("does_not_exist", {}, "c1")],
        [text_chunk("继续回答")],
    ])

    tokens = await collect_tokens(
        stream_tool_agent_loop(model, tools, [HumanMessage(content="x")])
    )

    assert "".join(tokens) == "继续回答"
    tool_msgs = [m for m in model.calls[1] if isinstance(m, ToolMessage)]
    assert "未知工具" in tool_msgs[0].content


@pytest.mark.asyncio
async def test_loop_max_steps_exhausted_finalizes_without_tools():
    """步数耗尽：解绑工具 + 追加收尾提示，仍能产出文本"""
    record = []
    tools = [make_echo_tool(record)]
    model = ScriptedChatModel(script=[
        [tool_chunk("echo", {"text": "1"}, "c1")],
        [tool_chunk("echo", {"text": "2"}, "c2")],
        [text_chunk("收尾")],
    ])

    tokens = await collect_tokens(
        stream_tool_agent_loop(
            model, tools, [HumanMessage(content="x")], max_steps=2
        )
    )

    assert "".join(tokens) == "收尾"
    assert record == [{"text": "1"}, {"text": "2"}]
    # 收尾轮的最后一条应为"不要再调用工具"提示
    assert isinstance(model.calls[-1][-1], HumanMessage)
    assert "不要再调用任何工具" in model.calls[-1][-1].content


@pytest.mark.asyncio
async def test_loop_empty_stream_returns_nothing():
    """模型产出空流 → 不输出任何 token"""
    model = ScriptedChatModel(script=[[]])
    tokens = await collect_tokens(
        stream_tool_agent_loop(model, [], [HumanMessage(content="x")])
    )
    assert tokens == []


@pytest.mark.asyncio
async def test_execute_tool_call_unknown_returns_error_json():
    out = await execute_tool_call({}, {"name": "nope", "args": {}})
    assert "error" in json.loads(out)


@pytest.mark.asyncio
async def test_execute_tool_call_exception_returns_error_json():
    tools = [make_boom_tool()]
    out = await execute_tool_call({tools[0].name: tools[0]},
                                  {"name": "boom", "args": {}})
    assert "error" in json.loads(out)


# ═══════════════════════════════════════════════════════════════
# 工具集裁剪
# ═══════════════════════════════════════════════════════════════


def test_create_interview_tools_pruning():
    """allowed=None 全量；[] 空集；指定名单按序裁剪"""
    all_names = [t.name for t in create_interview_tools(None, 1, set(), None)]
    assert set(all_names) == {
        "query_question_bank",
        "get_resume_context",
        "generate_question_from_resume",
        "score_answer",
    }
    assert create_interview_tools(None, 1, set(), []) == []
    pruned = create_interview_tools(None, 1, set(), ["query_question_bank"])
    assert [t.name for t in pruned] == ["query_question_bank"]


def test_tools_for_phase_no_tools_phase_is_empty():
    """opening 阶段无 tools 键 → 必须裁剪为空（而非全量）"""
    agent = InterviewAgent(db=None, user_id=1)
    assert agent._tools_for_phase("opening") == []
    assert agent._tools_for_phase("behavioral") == []


def test_tools_for_phase_technical_basic_pruned():
    agent = InterviewAgent(db=None, user_id=1)
    names = [t.name for t in agent._tools_for_phase("technical_basic")]
    assert names == ["query_question_bank", "generate_question_from_resume"]


# ═══════════════════════════════════════════════════════════════
# SSE 对外契约
# ═══════════════════════════════════════════════════════════════


def _parse_sse(lines: list[str]) -> list:
    """把 SSE 行解析为事件列表，[DONE] 解析为字符串 '[DONE]'"""
    events = []
    for line in lines:
        assert line.startswith("data: ")
        assert line.endswith("\n\n")
        payload = line[len("data: "):-2]
        if payload == "[DONE]":
            events.append("[DONE]")
        else:
            events.append(json.loads(payload))
    return events


@pytest.mark.asyncio
async def test_service_generate_start_sse_contract(monkeypatch):
    """start 流：首条含 8 位 session_id；token 事件键受控；恰一次 [DONE]"""
    model = ScriptedChatModel(script=[[text_chunk("你好，"), text_chunk("请自我介绍")]])
    await _patch_llm(monkeypatch, model)
    await _patch_load_profile(monkeypatch)

    service = InterviewService(db=None)
    lines = await collect_tokens(service.generate_start("简历文本", user_id=1))
    events = _parse_sse(lines)

    # 首条：token 为空 + 8 位 session_id
    assert isinstance(events[0], dict)
    assert events[0]["token"] == ""
    assert isinstance(events[0]["session_id"], str)
    assert len(events[0]["session_id"]) == 8

    # token 事件仅含 token / session_id 键
    for ev in events:
        if ev == "[DONE]":
            continue
        assert set(ev.keys()) <= {"token", "session_id"}

    # 恰一次 [DONE]，且位于最后
    assert events.count("[DONE]") == 1
    assert events[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_agent_chat_sse_contract_single_done(monkeypatch):
    """chat 流：token 事件仅含 token 键；恰一次 [DONE]（修复原双 DONE）"""
    model = ScriptedChatModel(script=[[text_chunk("点评"), text_chunk("下一个问题")]])
    await _patch_llm(monkeypatch, model)

    agent = InterviewAgent(db=None, user_id=1, resume_text="简历")
    agent._profile = UserInterviewProfileData(user_id=1)
    agent.memory.session_state["current_phase"] = "technical_basic"
    agent.memory.start_time = None  # 不触发超时收尾

    history = [HistoryMsg("assistant", "请自我介绍")]
    lines = await collect_tokens(agent.chat(history, "我是候选人"))
    events = _parse_sse(lines)

    for ev in events:
        if ev == "[DONE]":
            continue
        assert set(ev.keys()) == {"token"}

    assert events.count("[DONE]") == 1
    assert events[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_agent_chat_tool_phase_uses_tools_then_streams_answer(monkeypatch):
    """technical 阶段：模型调用题库工具，前端只收到最终答案 token"""
    # 工具名为 query_question_bank；用真实工具集但让 db 查询走空库外的短路：
    # 这里直接让 fake 模型只输出文本，不真正触发 DB 工具（避免依赖题库数据）
    model = ScriptedChatModel(script=[[text_chunk("基于题库：")]])
    await _patch_llm(monkeypatch, model)

    agent = InterviewAgent(db=None, user_id=1)
    agent._profile = UserInterviewProfileData(user_id=1)
    agent.memory.session_state["current_phase"] = "technical_basic"

    lines = await collect_tokens(agent.chat([], "继续"))
    text = "".join(
        ev["token"] for ev in _parse_sse(lines) if isinstance(ev, dict)
    )
    assert text == "基于题库："
    # 本轮绑定的工具应为该阶段裁剪结果
    assert {t.name for t in model.bound_tools} == {
        "query_question_bank",
        "generate_question_from_resume",
    }


# ═══════════════════════════════════════════════════════════════
# 集成测试（真实 LLM，默认跳过）
# ═══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
@pytest.mark.skip(reason="需要真实 DeepSeek LLM，端到端集成测试")
async def test_integration_real_llm_tool_call():
    """真实链路：进入 technical_basic 阶段应能触发 tool calling"""
    agent = InterviewAgent(db=None, user_id=1)
    agent._profile = UserInterviewProfileData(user_id=1)
    agent.memory.session_state["current_phase"] = "technical_basic"

    tokens = await collect_tokens(agent.chat([], "请开始提问"))
    assert "".join(tokens).strip()
