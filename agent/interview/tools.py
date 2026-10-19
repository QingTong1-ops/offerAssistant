"""Agent 工具集：题库查询、简历上下文、简历出题、答案评分、知识库检索

工具不直接访问数据库，全部依赖由 `agent.ports` 注入：
- question_bank            — 题库检索
- resume_context_provider  — 简历结构化上下文
- knowledge_base           — 面试知识库（八股/评分锚点/追问链）
- llm_factory              — 出题/评分的模型工厂
"""

import json
import logging
import re

from langchain.tools import tool

from agent.interview.prompts import QUESTION_GEN_PROMPT, SCORE_PROMPT
from agent.ports import LLMFactory, KnowledgeBase, QuestionBank, ResumeContextProvider

logger = logging.getLogger(__name__)


def create_interview_tools(
    llm_factory: LLMFactory,
    question_bank: QuestionBank,
    resume_context_provider: ResumeContextProvider,
    knowledge_base: KnowledgeBase,
    user_id: int,
    used_question_ids: set[int] | None = None,
    allowed: list[str] | None = None,
) -> list:
    """创建面试 Agent 所需的工具。

    Args:
        llm_factory: ChatModel 工厂
        question_bank: 题库检索端口
        resume_context_provider: 简历上下文端口
        knowledge_base: 知识库检索端口
        user_id: 当前会话用户 ID
        used_question_ids: 本场面试已取用的题目 ID 集合，服务端去重（模型无需传 ID）
        allowed: 允许暴露的工具名白名单；None 表示全部，[] 表示空集

    Returns:
        裁剪后的 BaseTool 列表（顺序固定）
    """
    # 服务端去重集合：外部传入则共享，否则本工具集内部使用
    used_ids: set[int] = used_question_ids if used_question_ids is not None else set()

    @tool
    async def query_question_bank(topic: str, difficulty: int) -> dict | None:
        """从题库查询匹配的面试题。

        Args:
            topic: 技术方向，如 'Java并发', 'Redis', 'Spring Boot'
            difficulty: 难度 1-5

        Returns:
            命中时返回题目详情 dict，未命中返回 None
        """
        question = await question_bank.fetch(topic, difficulty, list(used_ids))
        if question:
            used_ids.add(question["id"])
        return question

    @tool
    async def get_resume_context(user_id_param: int | None = None) -> dict:
        """获取用户完整简历上下文，包括技能栈、项目经历、求职意向。

        Args:
            user_id_param: 用户 ID（可选，默认使用当前会话用户）

        Returns:
            结构化简历上下文 dict，包含 skills, projects, target_position 等
        """
        return await resume_context_provider.get_context(user_id_param or user_id)

    @tool
    async def search_interview_knowledge(
        query: str,
        topic: str | None = None,
        difficulty: str | None = None,
        k: int = 5,
    ) -> dict:
        """检索面试知识库，获取技术知识、标准答案要点、评分锚点与追问链。

        当需要确认某个知识点的标准说法、评分依据或追问方向时调用。
        只能基于返回片段作答；未命中时就说明资料不足，不要编造。

        Args:
            query: 检索问题，如 'Redis 持久化 RDB 和 AOF 的区别'
            topic: 限定技术主题，如 'Redis'、'MySQL'（可选）
            difficulty: 限定难度 easy/medium/hard（可选）
            k: 返回片段数量，默认 5

        Returns:
            {"found": bool, "results": [{content, title, source, score, metadata}]}
        """
        results = await knowledge_base.search(
            query,
            topic=topic,
            difficulty=difficulty,
            k=k,
        )
        return {"found": bool(results), "results": results}

    @tool
    async def generate_question_from_resume(
        resume_context: str,
        topic: str,
        difficulty: int,
        question_type: str = "scenario",
        previous_questions: list[str] | None = None,
    ) -> dict:
        """基于简历内容，由 LLM 即时生成个性化面试题。

        这是 Agent 的核心工具 — 不依赖预置题库，利用模型自身的面试知识 + 候选人简历上下文出题。

        Args:
            resume_context: 简历中提取的项目/技能描述
            topic: 要考察的技术点
            difficulty: 难度 1-5
            question_type: 题型 basic / scenario / deep_dive
            previous_questions: 已问过的问题文本，避免语义重复

        Returns:
            {question, key_points, scoring_guide, follow_up_hints, source: "llm_generated"}
        """
        previous_questions = previous_questions or []
        asked_str = "\n".join(f"- {q}" for q in previous_questions[-5:]) if previous_questions else "（无）"

        prompt = QUESTION_GEN_PROMPT.format(
            project_description=resume_context[:2000],
            tech_stack=topic,
            question_type=question_type,
            difficulty=difficulty,
            asked_questions=asked_str,
        )

        llm = llm_factory(streaming=False)
        llm.temperature = 0.8

        try:
            response = await llm.ainvoke(prompt)
            content = response.content if hasattr(response, "content") else str(response)
            result = _parse_json_response(content)
            result["source"] = "llm_generated"
            return result
        except Exception as e:
            logger.error(f"题目生成失败: {e}")
            # 降级：返回一个基础题目
            return {
                "question": f"请谈谈你对 {topic} 的理解，并结合你的项目经验说明实际应用场景。",
                "key_points": [f"{topic} 核心概念", "实际应用场景", "遇到的问题与解决思路"],
                "scoring_guide": {
                    "0-3": "概念模糊，无法结合实际",
                    "4-6": "理解基本概念，能简单结合",
                    "7-9": "深入理解，能结合实际分析",
                    "10": "有深度见解，能举一反三",
                },
                "follow_up_hints": [f"{topic} 的进阶应用", f"{topic} 的性能/安全考虑"],
                "source": "llm_generated_fallback",
            }

    @tool
    async def score_answer(
        question: str,
        expected_points: list[str] | None = None,
        scoring_guide: dict | None = None,
        candidate_answer: str = "",
    ) -> dict:
        """评估候选人回答质量，返回评分、命中/遗漏要点、反馈和追问建议。

        Args:
            question: 面试题目文本
            expected_points: 期望的回答要点列表
            scoring_guide: 评分标准 {"0-3": "...", "4-6": "...", ...}
            candidate_answer: 候选人的回答文本

        Returns:
            {score, hit_points, missed_points, feedback, suggested_follow_up}
        """
        if not candidate_answer or not candidate_answer.strip():
            return {
                "score": 0,
                "hit_points": [],
                "missed_points": expected_points or [],
                "feedback": "候选人未作答",
                "suggested_follow_up": "请候选人回答该问题",
            }

        expected_str = "\n".join(f"- {p}" for p in (expected_points or [])) or "（未预设要点）"
        guide_str = json.dumps(scoring_guide, ensure_ascii=False) if scoring_guide else "（未预设评分标准）"

        prompt = SCORE_PROMPT.format(
            question=question[:500],
            expected_points=expected_str,
            scoring_guide=guide_str,
            candidate_answer=candidate_answer[:2000],
        )

        llm = llm_factory(streaming=False)
        llm.temperature = 0.3

        try:
            response = await llm.ainvoke(prompt)
            content = response.content if hasattr(response, "content") else str(response)
            return _parse_json_response(content)
        except Exception as e:
            logger.error(f"评分失败: {e}")
            return {
                "score": 5,
                "hit_points": [],
                "missed_points": [],
                "feedback": "评分暂时不可用",
                "suggested_follow_up": "",
            }

    registry = {
        "query_question_bank": query_question_bank,
        "get_resume_context": get_resume_context,
        "search_interview_knowledge": search_interview_knowledge,
        "generate_question_from_resume": generate_question_from_resume,
        "score_answer": score_answer,
    }

    # allowed=None：返回全部；allowed=[]：返回空
    if allowed is None:
        return list(registry.values())
    return [registry[name] for name in allowed if name in registry]


# ── 辅助函数 ────────────────────────────────────────────────────

def _parse_json_response(content: str) -> dict:
    """从 LLM 响应中解析 JSON"""
    # 剥离 markdown 代码块
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)

    # 找到 JSON 对象
    match = re.search(r"\{[\s\S]*\}", content)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    # 最后尝试直接解析
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        logger.warning(f"无法解析 LLM 响应为 JSON: {content[:300]}")
        return {}
