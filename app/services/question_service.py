"""题库服务：选题策略、自动批改、错题本管理、掌握度追踪"""

from sqlalchemy.ext.asyncio import AsyncSession


class QuestionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_questions(self, direction: str | None = None, category: str | None = None,
                             difficulty: str | None = None, page: int = 1, size: int = 20):
        ...

    async def get_question(self, question_id: int):
        ...

    async def submit_answer(self, user_id: int, question_id: int, answer: str):
        ...

    async def list_wrong_questions(self, user_id: int):
        ...

    async def retry_wrong_question(self, user_id: int, wrong_id: int, answer: str):
        ...

    async def create_question(self, req):
        ...

    async def update_question(self, question_id: int, req):
        ...
