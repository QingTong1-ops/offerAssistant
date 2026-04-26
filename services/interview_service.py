from typing import AsyncGenerator
import json
from langchain.schema import HumanMessage, AIMessage, SystemMessage
from core.llm import get_llm


async def generate_system_prompt(resume_text: str) -> str:
    """
    生成系统提示词

    Args:
        resume_text: 简历文本内容

    Returns:
        str: 系统提示词
    """
    resume_section = f"""
候选人简历内容如下，请基于简历进行有针对性的面试：
---
{resume_text[:3000]}
---
""" if resume_text else "候选人未提供简历，请进行通用技术面试。"

    return f"""你是一位资深的技术面试官，来自国内一线大厂，拥有10年以上的面试经验。
你的面试风格：专业、严谨但不失亲和，善于通过追问发现候选人的真实技术深度。
每次面试都要像真实面试一样，提出多样化、有深度的问题，不要重复相同的问题。

{resume_section}

面试规则：
1. 每次只提一个问题，问题要有深度和针对性
2. 从候选人的项目经历、技术栈、具体技能等多个角度切入，不要每次都从同一个角度提问
3. 问题角度要多样化：可以从项目细节、技术选型、解决方案、性能优化、故障排查、架构设计等不同维度提问
4. 对候选人的回答给出简短点评（1-2句），然后顺势提出下一个问题
5. 问题难度要有变化，有时深入追问，有时切换到新话题
6. 涵盖技术广度和深度，包括项目实践、系统设计、基础知识、底层原理等
7. 不要透露评分，保持面试官的客观专业态度
8. 使用中文进行面试，语言要自然、流畅、口语化
9. 回答要简洁明了，直接进入主题
10. 每次面试都要提出不同的问题组合，体现多样性
11. 避免重复使用相同的问题开场白或相似的提问模式
12. 可以从不同角度切入：比如先问项目背景，再问技术细节；或者先问解决方案，再问优化思路"""


async def generate_interview_start(resume_text: str) -> AsyncGenerator[str, None]:
    """
    生成面试开场白

    Args:
        resume_text: 简历文本内容

    Yields:
        str: 流式输出的token
    """
    system_prompt = await generate_system_prompt(resume_text)
    llm = get_llm(streaming=True)
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content="请开始面试。你的开场白要自然随意，然后直接提出第一个面试问题。问题要体现多样性和针对性，结合候选人的简历内容来设计。"),
    ]
    async for chunk in llm.astream(messages):
        token = chunk.content
        if token:
            yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
    yield "data: [DONE]\n\n"


async def generate_interview_chat(resume_text: str, history: list, user_message: str) -> AsyncGenerator[str, None]:
    """
    生成面试对话回复

    Args:
        resume_text: 简历文本内容
        history: 历史对话记录
        user_message: 用户最新消息

    Yields:
        str: 流式输出的token
    """
    system_prompt = await generate_system_prompt(resume_text)
    llm = get_llm(streaming=True)

    # 构造历史消息
    lc_messages = [SystemMessage(content=system_prompt)]
    for msg in history:
        if msg.role == "user":
            lc_messages.append(HumanMessage(content=msg.content))
        else:
            lc_messages.append(AIMessage(content=msg.content))
    # 加入本次用户消息
    lc_messages.append(HumanMessage(content=user_message))

    async for chunk in llm.astream(lc_messages):
        token = chunk.content
        if token:
            yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
    yield "data: [DONE]\n\n"


async def generate_interview_report(resume_text: str, history: list) -> AsyncGenerator[str, None]:
    """
    生成面试报告

    Args:
        resume_text: 简历文本内容
        history: 历史对话记录

    Yields:
        str: 流式输出的token
    """
    if not history:
        yield f"data: {json.dumps({'token': '没有面试记录，无法生成报告'}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"
        return

    # 将对话历史格式化为文本
    conversation = "\n".join(
        [f"{'候选人' if m.role == 'user' else '面试官'}: {m.content}" for m in history]
    )

    report_prompt = f"""你是一位专业的技术面试评估专家。请根据以下面试对话，生成一份详细的面试评估报告。

候选人简历摘要：
{resume_text[:1500] if resume_text else '（未提供简历）'}

面试对话记录：
{conversation}

请以 JSON 格式输出评估报告，格式如下（只输出 JSON，不要额外解释）：
{{
  "overallScore": <0-100的综合得分，数字>,
  "rating": "<优秀/良好/待提升>",
  "techDepth": <技术深度 0-10，数字>,
  "logic": <表达逻辑 0-10，数字>,
  "breadth": <知识广度 0-10，数字>,
  "adaptability": <应变能力 0-10，数字>,
  "granularity": <细节颗粒度 0-10，数字>,
  "summary": "<100字以内的综合评价>",
  "strengths": ["<优势1>", "<优势2>", "<优势3>"],
  "weaknesses": ["<待提升点1>", "<待提升点2>"],
  "suggestions": ["<改进建议1>", "<改进建议2>"],
  "keywords": [
    {{"text": "<关键词>", "hit": true}},
    {{"text": "<关键词>", "hit": false}}
  ],
  "questionCount": <问题数量，数字>
}}"""

    llm = get_llm(streaming=True)
    messages = [HumanMessage(content=report_prompt)]
    async for chunk in llm.astream(messages):
        token = chunk.content
        if token:
            yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
    yield "data: [DONE]\n\n"
