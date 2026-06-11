"""题库服务：选题策略、自动批改、错题本管理、掌握度追踪"""

import json
from datetime import datetime

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.question import Question, UserAnswer, WrongQuestion
from app.schemas.question import (
    QuestionResponse,
    QuestionDetail,
    AnswerResponse,
    WrongQuestionResponse,
)
from app.utils.llm import get_llm


class QuestionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_questions(
        self,
        direction: str | None = None,
        category: str | None = None,
        difficulty: str | None = None,
        dimension: str | None = None,
        keyword: str | None = None,
        unanswered_only: bool = False,
        user_id: int | None = None,
        page: int = 1,
        size: int = 20,
    ) -> dict:
        """获取题目列表（支持筛选、搜索和分页），返回 {items, total}"""
        base_query = select(Question).where(Question.is_active == True)

        if direction:
            base_query = base_query.where(Question.direction == direction)
        if category:
            base_query = base_query.where(Question.category == category)
        if difficulty:
            base_query = base_query.where(Question.difficulty == difficulty)
        if dimension:
            base_query = base_query.where(Question.dimension == dimension)
        if keyword:
            base_query = base_query.where(Question.title.contains(keyword))
        if unanswered_only and user_id:
            answered_subq = select(UserAnswer.question_id).where(
                UserAnswer.user_id == user_id
            )
            base_query = base_query.where(Question.id.not_in(answered_subq))

        count_query = select(func.count()).select_from(base_query.subquery())
        total = await self.db.scalar(count_query) or 0

        query = base_query.order_by(Question.created_at.desc())
        query = query.offset((page - 1) * size).limit(size)

        result = await self.db.execute(query)
        questions = result.scalars().all()

        return {
            "items": [QuestionResponse.model_validate(q) for q in questions],
            "total": total,
        }

    async def get_question(self, question_id: int) -> QuestionDetail | None:
        """获取题目详情（不含答案）"""
        query = select(Question).where(
            and_(Question.id == question_id, Question.is_active == True)
        )
        result = await self.db.execute(query)
        question = result.scalar_one_or_none()

        if not question:
            return None

        return QuestionDetail.model_validate(question)

    async def submit_answer(
        self, user_id: int, question_id: int, answer: str
    ) -> AnswerResponse:
        """提交答案并自动批改"""
        query = select(Question).where(Question.id == question_id)
        result = await self.db.execute(query)
        question = result.scalar_one_or_none()

        if not question:
            raise ValueError("题目不存在")

        is_correct = False
        score_earned = 0
        explanation = None

        if question.question_type == "choice":
            is_correct = answer.strip().upper() == question.answer.strip().upper()
            score_earned = question.score if is_correct else 0
            explanation = f"正确答案是 {question.answer}"
        else:
            try:
                llm = get_llm(streaming=False)
                prompt = f"""你是一位技术面试官，需要评估候选人的实操题答案。

题目：{question.title}
参考答案：{question.answer}
用户答案：{answer}

请对比用户答案与参考答案，判断正确性并打分。注意：
- 如果用户答案的核心思路与参考答案一致，即使措辞不同也应判定为正确
- 分数按 {question.score} 分满分来打，按完整度比例给分

请只返回 JSON 格式，不要有其他内容：
{{"is_correct": true或false, "score_earned": 0到{question.score}的整数, "explanation": "简短评语，指出对在哪里或错在哪里"}}"""
                response = await llm.ainvoke(prompt)
                result_json = json.loads(response.content.strip().removeprefix("```json").removesuffix("```").strip())
                is_correct = result_json.get("is_correct", False)
                score_earned = result_json.get("score_earned", 0)
                explanation = result_json.get("explanation", "")
            except Exception:
                is_correct = False
                score_earned = 0
                explanation = "AI 评分异常，请联系管理员"

        user_answer = UserAnswer(
            user_id=user_id,
            question_id=question_id,
            user_answer=answer,
            is_correct=is_correct,
            score_earned=score_earned,
        )
        self.db.add(user_answer)

        if not is_correct:
            wrong_query = select(WrongQuestion).where(
                and_(
                    WrongQuestion.user_id == user_id,
                    WrongQuestion.question_id == question_id,
                )
            )
            wrong_result = await self.db.execute(wrong_query)
            existing_wrong = wrong_result.scalar_one_or_none()

            if existing_wrong:
                existing_wrong.total_attempts += 1
                existing_wrong.last_attempt_at = datetime.now()
                existing_wrong.is_mastered = False
            else:
                wrong_question = WrongQuestion(
                    user_id=user_id,
                    question_id=question_id,
                    total_attempts=1,
                    is_mastered=False,
                )
                self.db.add(wrong_question)

        await self.db.commit()

        return AnswerResponse(
            is_correct=is_correct,
            score_earned=score_earned,
            correct_answer=question.answer,
            explanation=explanation,
        )

    async def list_dimensions(self) -> list[str]:
        """获取所有不重复的维度值（用于筛选下拉框）"""
        from sqlalchemy import distinct
        query = (
            select(distinct(Question.dimension))
            .where(
                and_(
                    Question.is_active == True,
                    Question.dimension.isnot(None),
                    Question.dimension != "",
                )
            )
            .order_by(Question.dimension)
        )
        result = await self.db.execute(query)
        return [row[0] for row in result.all()]

    async def list_wrong_questions(self, user_id: int) -> list[dict]:
        """获取错题本（含题目详情）"""
        query = (
            select(WrongQuestion, Question)
            .join(Question, WrongQuestion.question_id == Question.id)
            .where(and_(WrongQuestion.user_id == user_id, WrongQuestion.is_mastered == False))
            .order_by(WrongQuestion.last_attempt_at.desc())
        )
        result = await self.db.execute(query)
        rows = result.all()

        return [
            {
                "id": wq.id,
                "question_id": wq.question_id,
                "total_attempts": wq.total_attempts,
                "is_mastered": wq.is_mastered,
                "last_attempt_at": wq.last_attempt_at,
                "title": q.title,
                "question_type": q.question_type,
                "options": q.options,
                "difficulty": q.difficulty,
                "category": q.category,
                "direction": q.direction,
                "answer": q.answer,
            }
            for wq, q in rows
        ]

    async def retry_wrong_question(
        self, user_id: int, wrong_id: int, answer: str
    ) -> AnswerResponse:
        """重做错题"""
        query = select(WrongQuestion).where(
            and_(WrongQuestion.id == wrong_id, WrongQuestion.user_id == user_id)
        )
        result = await self.db.execute(query)
        wrong_question = result.scalar_one_or_none()

        if not wrong_question:
            raise ValueError("错题记录不存在")

        answer_result = await self.submit_answer(
            user_id, wrong_question.question_id, answer
        )

        if answer_result.is_correct:
            wrong_question.is_mastered = True
            await self.db.commit()

        return answer_result

    async def create_question(self, req) -> Question:
        """创建题目（管理员）"""
        question = Question(
            direction=req.direction,
            category=req.category,
            question_type=req.question_type,
            difficulty=req.difficulty,
            title=req.title,
            options=req.options,
            answer=req.answer,
            score=req.score,
            dimension=req.dimension,
            is_active=True,
        )
        self.db.add(question)
        await self.db.commit()
        await self.db.refresh(question)
        return question

    async def update_question(self, question_id: int, req) -> Question:
        """更新题目（管理员）"""
        query = select(Question).where(Question.id == question_id)
        result = await self.db.execute(query)
        question = result.scalar_one_or_none()

        if not question:
            raise ValueError("题目不存在")

        if req.direction is not None:
            question.direction = req.direction
        if req.category is not None:
            question.category = req.category
        if req.question_type is not None:
            question.question_type = req.question_type
        if req.difficulty is not None:
            question.difficulty = req.difficulty
        if req.title is not None:
            question.title = req.title
        if req.options is not None:
            question.options = req.options
        if req.answer is not None:
            question.answer = req.answer
        if req.score is not None:
            question.score = req.score
        if req.dimension is not None:
            question.dimension = req.dimension

        await self.db.commit()
        await self.db.refresh(question)
        return question

    async def delete_question(self, question_id: int) -> None:
        """删除题目（软删除）"""
        query = select(Question).where(Question.id == question_id)
        result = await self.db.execute(query)
        question = result.scalar_one_or_none()

        if not question:
            raise ValueError("题目不存在")

        question.is_active = False
        await self.db.commit()