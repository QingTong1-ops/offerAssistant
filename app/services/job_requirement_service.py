"""岗位门槛库服务：门槛数据查询、筛选、CRUD"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_requirement import JobRequirement
from app.schemas.job_requirement import JobRequirementCreate, JobRequirementUpdate


class JobRequirementService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_requirements(
        self,
        direction: str | None = None,
        tier: str | None = None,
        keyword: str | None = None,
    ) -> list[JobRequirement]:
        stmt = select(JobRequirement).where(JobRequirement.is_active == True)
        if direction:
            stmt = stmt.where(JobRequirement.direction == direction)
        if tier:
            stmt = stmt.where(JobRequirement.company_tier == tier)
        if keyword:
            stmt = stmt.where(JobRequirement.company_name.contains(keyword))
        stmt = stmt.order_by(JobRequirement.id.desc())
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_requirement(self, requirement_id: int) -> JobRequirement | None:
        result = await self.db.execute(
            select(JobRequirement).where(
                JobRequirement.id == requirement_id,
                JobRequirement.is_active == True,
            )
        )
        return result.scalar_one_or_none()

    async def create_requirement(self, req: JobRequirementCreate) -> JobRequirement:
        jr = JobRequirement(**req.model_dump())
        self.db.add(jr)
        await self.db.commit()
        await self.db.refresh(jr)
        return jr

    async def update_requirement(
        self, requirement_id: int, req: JobRequirementUpdate
    ) -> JobRequirement | None:
        result = await self.db.execute(
            select(JobRequirement).where(JobRequirement.id == requirement_id)
        )
        jr = result.scalar_one_or_none()
        if not jr:
            return None
        update_data = req.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(jr, field, value)
        await self.db.commit()
        await self.db.refresh(jr)
        return jr

    async def delete_requirement(self, requirement_id: int) -> bool:
        result = await self.db.execute(
            select(JobRequirement).where(JobRequirement.id == requirement_id)
        )
        jr = result.scalar_one_or_none()
        if not jr:
            return False
        jr.is_active = False
        await self.db.commit()
        return True
