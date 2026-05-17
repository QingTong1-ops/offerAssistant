"""简历优化服务：STAR 引导拆解、AI 润色、夸大/虚假检测（AI 驱动）"""

from sqlalchemy.ext.asyncio import AsyncSession


class ResumeService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_draft(self, user_id: int):
        ...

    async def list_drafts(self, user_id: int):
        ...

    async def get_draft(self, user_id: int, draft_id: int):
        ...

    async def update_section(self, user_id: int, draft_id: int, section_id: int, req):
        ...

    async def optimize_section(self, user_id: int, draft_id: int, section_id: int, req):
        ...

    async def risk_check_section(self, user_id: int, draft_id: int, section_id: int):
        ...

    async def export_draft(self, user_id: int, draft_id: int):
        ...
