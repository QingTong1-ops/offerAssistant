"""Agent 端口的后端实现（SQLAlchemy + LLM）。

把 `agent/ports.py` 中定义的抽象接口接到本项目的基础设施：
- QuestionBank              → questions 表
- ResumeContextProvider     → user_profiles / resume_* 表
- ProfileStore              → user_interview_profiles 表
- InterviewRecordStore      → interview_records / interview_messages 表
- LLMFactory                → app.utils.llm.get_llm

这是后端与 agent 设计层之间唯一的耦合点。
"""

import json
import logging
from datetime import datetime

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.interview.memory import UserInterviewProfileData
from agent.ports import AgentDependencies
from app.adapters.knowledge_adapters import get_knowledge_base
from app.models.question import Question
from app.models.resume import ResumeDraft, ResumeSection
from app.models.user import UserProfile
from app.models.user_interview_profile import UserInterviewProfile
from app.utils.llm import get_llm

logger = logging.getLogger(__name__)


# ── 题库 ────────────────────────────────────────────────────────

async def fetch_question_from_bank(
    db: AsyncSession,
    topic: str,
    difficulty: int,
    exclude_ids: list[int] | None = None,
) -> dict | None:
    """从题库查询匹配的面试题（async 核心实现）。"""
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


class SqlAlchemyQuestionBank:
    """`QuestionBank` 端口的 SQLAlchemy 实现"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def fetch(
        self,
        topic: str,
        difficulty: int,
        exclude_ids: list[int] | None = None,
    ) -> dict | None:
        return await fetch_question_from_bank(self.db, topic, difficulty, exclude_ids)


# ── 简历上下文 ──────────────────────────────────────────────────

class SqlAlchemyResumeContextProvider:
    """`ResumeContextProvider` 端口的 SQLAlchemy 实现"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_context(self, user_id: int) -> dict:
        # 查用户基本信息
        user_result = await self.db.execute(
            select(UserProfile).where(UserProfile.user_id == user_id)
        )
        profile = user_result.scalar_one_or_none()

        # 查最新简历草稿
        draft_result = await self.db.execute(
            select(ResumeDraft)
            .where(ResumeDraft.user_id == user_id)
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
            sections_result = await self.db.execute(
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


# ── 长期画像 ────────────────────────────────────────────────────

class SqlAlchemyProfileStore:
    """`ProfileStore` 端口的 SQLAlchemy 实现"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def load(self, user_id: int) -> UserInterviewProfileData | None:
        result = await self.db.execute(
            select(UserInterviewProfile).where(
                UserInterviewProfile.user_id == user_id
            )
        )
        orm_profile = result.scalar_one_or_none()
        if not orm_profile:
            return None

        return UserInterviewProfileData(
            user_id=orm_profile.user_id,
            total_interviews=orm_profile.total_interviews,
            avg_score=orm_profile.avg_score or 0.0,
            strong_topics=_safe_json_list(orm_profile.strong_topics),
            weak_topics=_safe_json_list(orm_profile.weak_topics),
            history_summary=orm_profile.history_summary or "",
            last_interview_at=orm_profile.last_interview_at,
        )

    async def save(self, profile: UserInterviewProfileData) -> None:
        result = await self.db.execute(
            select(UserInterviewProfile).where(
                UserInterviewProfile.user_id == profile.user_id
            )
        )
        orm_profile = result.scalar_one_or_none()

        if orm_profile:
            orm_profile.total_interviews = profile.total_interviews
            orm_profile.avg_score = profile.avg_score
            orm_profile.strong_topics = json.dumps(profile.strong_topics, ensure_ascii=False)
            orm_profile.weak_topics = json.dumps(profile.weak_topics, ensure_ascii=False)
            orm_profile.history_summary = profile.history_summary
            orm_profile.last_interview_at = profile.last_interview_at
        else:
            orm_profile = UserInterviewProfile(
                user_id=profile.user_id,
                total_interviews=profile.total_interviews,
                avg_score=profile.avg_score,
                strong_topics=json.dumps(profile.strong_topics, ensure_ascii=False),
                weak_topics=json.dumps(profile.weak_topics, ensure_ascii=False),
                history_summary=profile.history_summary,
                last_interview_at=profile.last_interview_at,
            )
            self.db.add(orm_profile)

        await self.db.commit()


# ── 面试记录 ────────────────────────────────────────────────────

class SqlAlchemyInterviewRecordStore:
    """`InterviewRecordStore` 端口的 SQLAlchemy 实现

    使用独立 session，避免与请求生命周期结束后的 session 绑定。
    """

    async def save_record(
        self,
        *,
        user_id: int,
        resume_text: str,
        resume_file_name: str | None,
        history: list,
        report_data: dict | None,
        report_text: str,
    ) -> None:
        from app.database import AsyncSessionLocal
        from app.models.interview import InterviewMessage, InterviewRecord

        async with AsyncSessionLocal() as session:
            record = InterviewRecord(
                user_id=user_id,
                resume_file_name=resume_file_name,
                resume_text=resume_text[:5000] if resume_text else None,
                duration_seconds=None,
                overall_score=report_data.get("overallScore") if report_data else None,
                rating=report_data.get("rating") if report_data else None,
                tech_depth=report_data.get("techDepth") if report_data else None,
                logic=report_data.get("logic") if report_data else None,
                breadth=report_data.get("breadth") if report_data else None,
                adaptability=report_data.get("adaptability") if report_data else None,
                granularity=report_data.get("granularity") if report_data else None,
                report_json=(
                    json.dumps(report_data, ensure_ascii=False)
                    if report_data
                    else report_text
                ),
            )
            session.add(record)
            await session.flush()

            for seq, msg in enumerate(history):
                message = InterviewMessage(
                    record_id=record.id,
                    sequence=seq,
                    role="candidate" if msg.role == "user" else "interviewer",
                    content=msg.content[:2000],
                )
                session.add(message)

            await session.commit()


# ── 依赖装配 ────────────────────────────────────────────────────

def build_agent_dependencies(db: AsyncSession) -> AgentDependencies:
    """为当前请求装配一套 Agent 依赖（DB 相关实现均绑定到该 session）"""
    return AgentDependencies(
        llm_factory=get_llm,
        question_bank=SqlAlchemyQuestionBank(db),
        resume_context_provider=SqlAlchemyResumeContextProvider(db),
        profile_store=SqlAlchemyProfileStore(db),
        record_store=SqlAlchemyInterviewRecordStore(),
        knowledge_base=get_knowledge_base(),
    )


# ── 辅助函数 ────────────────────────────────────────────────────

def _safe_json_list(raw: str | None) -> list[str]:
    """安全解析 JSON 列表字符串"""
    if not raw:
        return []
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []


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
        current = datetime.now().year
        return max(0, current - year)
    except (ValueError, TypeError):
        return 0
