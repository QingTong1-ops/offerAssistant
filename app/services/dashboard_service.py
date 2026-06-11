"""数据看板服务：多维度成长曲线聚合、训练完成度计算、路径进度计算"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dashboard import GrowthMetric
from app.models.interview import InterviewRecord
from app.models.learning_path import LearningPath, PathTask
from app.models.question import Question, UserAnswer
from app.models.resume import ResumeDraft
from app.schemas.dashboard import (
    DataPoint,
    GrowthCurveResponse,
    PathProgressResponse,
    TrainingStatsResponse,
)


class DashboardService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def growth_curve(
        self, user_id: int, metric_type: str | None = None, days: int = 90
    ) -> list[GrowthCurveResponse]:
        since = datetime.now(timezone.utc) - timedelta(days=days)

        query = select(GrowthMetric).where(
            GrowthMetric.user_id == user_id,
            GrowthMetric.recorded_at >= since,
        )
        if metric_type:
            query = query.where(GrowthMetric.metric_type == metric_type)

        query = query.order_by(GrowthMetric.recorded_at.asc())
        result = await self.db.execute(query)
        rows = result.scalars().all()

        grouped: dict[str, list[DataPoint]] = {}
        for row in rows:
            pts = grouped.setdefault(row.metric_type, [])
            pts.append(DataPoint(
                date=row.recorded_at.strftime("%Y-%m-%d"),
                value=row.metric_value,
            ))

        return [
            GrowthCurveResponse(metric_type=mt, data_points=pts)
            for mt, pts in grouped.items()
        ]

    async def training_stats(self, user_id: int) -> TrainingStatsResponse:
        total_q = await self.db.scalar(
            select(func.count()).select_from(Question).where(Question.is_active == True)
        ) or 0

        completed_q = await self.db.scalar(
            select(func.count(func.distinct(UserAnswer.question_id))).where(
                UserAnswer.user_id == user_id,
                UserAnswer.is_correct == True,
            )
        ) or 0

        now = datetime.now(timezone.utc)
        monday = now - timedelta(days=now.weekday())
        week_start = monday.replace(hour=0, minute=0, second=0, microsecond=0)
        weekly_q = await self.db.scalar(
            select(func.count(func.distinct(UserAnswer.question_id))).where(
                UserAnswer.user_id == user_id,
                UserAnswer.created_at >= week_start,
            )
        ) or 0

        mock_interview_count = await self.db.scalar(
            select(func.count()).select_from(InterviewRecord).where(
                InterviewRecord.user_id == user_id
            )
        ) or 0

        resume_draft_count = await self.db.scalar(
            select(func.count()).select_from(ResumeDraft).where(
                ResumeDraft.user_id == user_id
            )
        ) or 0

        resume_finalized = (await self.db.scalar(
            select(func.count()).select_from(ResumeDraft).where(
                ResumeDraft.user_id == user_id,
                ResumeDraft.status == "finalized",
            )
        ) or 0) > 0

        completion_rate = (completed_q / total_q * 100) if total_q > 0 else 0.0

        return TrainingStatsResponse(
            total_questions=total_q,
            completed_questions=completed_q,
            weekly_completed=weekly_q,
            completion_rate=round(completion_rate, 1),
            mock_interview_count=mock_interview_count,
            resume_draft_count=resume_draft_count,
            resume_finalized=resume_finalized,
        )

    async def path_progress(self, user_id: int) -> PathProgressResponse:
        result = await self.db.execute(
            select(LearningPath)
            .where(LearningPath.user_id == user_id, LearningPath.is_active == True)
            .order_by(LearningPath.created_at.desc())
            .limit(1)
        )
        path = result.scalar_one_or_none()

        if not path:
            return PathProgressResponse()

        task_result = await self.db.execute(
            select(PathTask).where(PathTask.path_id == path.id)
        )
        tasks = task_result.scalars().all()

        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.is_completed)

        current_week = 0
        if tasks:
            completed_weeks = {t.week_number for t in tasks if t.is_completed}
            all_weeks = sorted({t.week_number for t in tasks})
            for w in all_weeks:
                week_tasks = [t for t in tasks if t.week_number == w]
                if all(t.is_completed for t in week_tasks):
                    current_week = w + 1
                else:
                    current_week = w
                    break
            else:
                current_week = all_weeks[-1]

        return PathProgressResponse(
            current_path_id=path.id,
            current_week=current_week,
            total_weeks=path.total_weeks,
            completed_tasks=completed_tasks,
            total_tasks=total_tasks,
        )
