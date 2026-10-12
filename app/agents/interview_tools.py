"""Agent 工具集：题库查询、简历出题、答案评分、简历上下文"""

import json
import logging
import re

from langchain.tools import tool
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.question import Question
from app.models.resume import ResumeDraft, ResumeSection
from app.models.user import User, UserProfile
from app.utils.llm import get_llm
from app.agents.interview_prompts import QUESTION_GEN_PROMPT, SCORE_PROMPT

logger = logging.getLogger(__name__)


# ── 题库查询（async 核心，供工具与流式对话共用） ───────────────

async def fetch_question_from_bank(
    db: AsyncSession,
    topic: str,
    difficulty: int,
    exclude_ids: list[int] | None = None,
) -> dict | None:
    """从题库查询匹配的面试题（async 版本）。

    流式对话（InterviewAgent.chat）在已运行的事件循环中直接 await 本函数，
    避免经由同步工具桥接（run_until_complete/asyncio.run）导致事件循环冲突。

    Args:
        topic: 技术方向，如 'Java并发', 'Redis', 'Spring Boot'
        difficulty: 难度 1-5
        exclude_ids: 已问过的题目 ID 列表，避免重复

    Returns:
        命中时返回题目详情 dict，未命中返回 None
    """
    exclude_ids = exclude_ids or []

    # 构建查询：按 category/difficulty 匹配
    query = select(Question).where(
        and_(
            Question.is_active == True,
            Question.question_type == "practice",  # 面试用实操题
        )
    )

    topic_lower = topic.lower().strip()

    if exclude_ids:
        query = query.where(Question.id.notin_(exclude_ids))

    # 按难度匹配（将 1-5 映射到 easy/medium/hard）
    diff_map = {1: "easy", 2: "easy", 3: "medium", 4: "hard", 5: "hard"}
    diff_str = diff_map.get(difficulty, "medium")
    query = query.where(Question.difficulty == diff_str)

    result = await db.execute(query.limit(10))
    questions = result.scalars().all()

    if not questions:
        return None

    # 在结果中找 topic 最匹配的
    best_match = None
    for q in questions:
        q_category = (q.category or "").lower()
        q_title = (q.title or "").lower()
        if topic_lower in q_category or topic_lower in q_title:
            best_match = q
            break

    if not best_match:
        best_match = questions[0]  # 降级：返回第一个

    return {
        "id": best_match.id,
        "title": best_match.title,
        "category": best_match.category,
        "difficulty": best_match.difficulty,
        "answer": best_match.answer,
        "dimension": best_match.dimension,
        "source": "question_bank",
    }


# ── 工具工厂：将 db session 注入工具 ─────────────────────────────

def create_interview_tools(
    db: AsyncSession,
    user_id: int,
    used_question_ids: set[int] | None = None,
    allowed: list[str] | None = None,
) -> list:
    """创建面试 Agent 所需的工具（闭包注入 db / user_id / 去重集合）

    Args:
        db: 当前请求的活动 AsyncSession
        user_id: 用户 ID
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
        question = await fetch_question_from_bank(
            db, topic, difficulty, list(used_ids)
        )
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
        uid = user_id_param or user_id

        # 查用户基本信息
        user_result = await db.execute(
            select(UserProfile).where(UserProfile.user_id == uid)
        )
        profile = user_result.scalar_one_or_none()

        # 查最新简历草稿
        draft_result = await db.execute(
            select(ResumeDraft)
            .where(ResumeDraft.user_id == uid)
            .order_by(ResumeDraft.updated_at.desc())
            .limit(1)
        )
        latest_draft = draft_result.scalar_one_or_none()

        # 收集技能
        skills = []
        if profile and profile.target_position:
            skills.append(profile.target_position)

        # 解析简历段落
        projects = []
        if latest_draft:
            sections_result = await db.execute(
                select(ResumeSection)
                .where(ResumeSection.draft_id == latest_draft.id)
                .order_by(ResumeSection.order_index)
            )
            sections = sections_result.scalars().all()

            for s in sections:
                content = s.optimized_text or s.original_text or ""
                if s.section_type == "skill":
                    # 技能段落按行拆分
                    for line in content.split("\n"):
                        line = line.strip().strip("-").strip("·").strip()
                        if line and len(line) < 80:
                            skills.append(line)
                elif s.section_type == "project":
                    projects.append({
                        "name": content[:50] if content else "未命名项目",
                        "description": content,
                        "tech_stack": _extract_tech_stack(content),
                        "highlights": _extract_highlights(content),
                    })

        return {
            "skills": list(set(skills))[:15],
            "projects": projects[:5],
            "years_of_experience": _estimate_experience(profile),
            "target_position": profile.target_position if profile else "未设置",
        }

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

        llm = get_llm(streaming=False)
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

        llm = get_llm(streaming=False)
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


def _extract_tech_stack(text: str) -> list[str]:
    """从项目描述中提取技术栈关键词"""
    tech_keywords = [
        "Java", "Spring", "Spring Boot", "Spring Cloud", "MyBatis", "Hibernate",
        "MySQL", "PostgreSQL", "Redis", "MongoDB", "Elasticsearch",
        "Kafka", "RabbitMQ", "RocketMQ", "Docker", "Kubernetes", "K8s",
        "Nginx", "Tomcat", "Netty", "Dubbo", "gRPC", "RESTful",
        "Vue", "React", "Angular", "Node.js", "Python", "Go", "C++",
        "微服务", "分布式", "Linux", "Git", "CI/CD", "Jenkins",
        "JVM", "多线程", "并发", "设计模式", "DDD",
    ]
    found = []
    text_lower = text.lower()
    for kw in tech_keywords:
        if kw.lower() in text_lower:
            found.append(kw)
    return found[:10]


def _extract_highlights(text: str) -> list[str]:
    """从项目描述中提取亮点"""
    highlights = []
    for line in text.split("\n"):
        line = line.strip()
        # 包含量化描述的优先级高
        if any(word in line for word in ["提升", "优化", "减少", "降低", "万", "千", "%", "倍"]):
            if len(line) < 120:
                highlights.append(line)
    return highlights[:5]


def _estimate_experience(profile: UserProfile | None) -> int:
    """根据毕业年份估算经验年限"""
    if not profile or not profile.graduation_year:
        return 0
    try:
        year = int(profile.graduation_year.strip())
        from datetime import datetime
        current = datetime.now().year
        return max(0, current - year)
    except (ValueError, TypeError):
        return 0
