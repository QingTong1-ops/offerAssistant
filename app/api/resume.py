"""简历优化接口：草稿管理、AI润色、风险检测、PDF导出"""

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.resume import (
    ResumeDraftCreateRequest,
    ResumeOptimizeRequest,
    ResumeSectionUpdateRequest,
)
from app.services.resume_service import ResumeService, ServiceException

router = APIRouter(prefix="/resume", tags=["简历优化"])


@router.post("/drafts", response_model=ApiResponse)
async def create_draft(
    req: ResumeDraftCreateRequest = ResumeDraftCreateRequest(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建简历草稿"""
    svc = ResumeService(db)
    draft = await svc.create_draft(current_user.id, req)
    return ApiResponse.ok(data=draft.model_dump(), message="草稿已创建")


@router.get("/drafts", response_model=ApiResponse)
async def list_drafts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """简历草稿列表"""
    svc = ResumeService(db)
    drafts = await svc.list_drafts(current_user.id)
    return ApiResponse.ok(data=[d.model_dump() for d in drafts])


@router.get("/drafts/{draft_id}", response_model=ApiResponse)
async def get_draft(
    draft_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """草稿详情"""
    svc = ResumeService(db)
    draft = await svc.get_draft(current_user.id, draft_id)
    if not draft:
        return ApiResponse.fail(code=40401, message="草稿不存在")
    return ApiResponse.ok(data=draft.model_dump())


@router.put("/drafts/{draft_id}/sections/{section_id}", response_model=ApiResponse)
async def update_section(
    draft_id: int,
    section_id: int,
    req: ResumeSectionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新简历段落（section_id=0 表示新建段落）"""
    svc = ResumeService(db)
    try:
        section = await svc.update_section(current_user.id, draft_id, section_id, req)
        if not section:
            return ApiResponse.fail(code=40401, message="段落不存在")
        return ApiResponse.ok(data=section.model_dump(), message="段落已更新")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/drafts/{draft_id}/sections/{section_id}/optimize", response_model=ApiResponse)
async def optimize_section(
    draft_id: int,
    section_id: int,
    req: ResumeOptimizeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """AI 润色段落"""
    svc = ResumeService(db)
    try:
        result = await svc.optimize_section(current_user.id, draft_id, section_id, req)
        return ApiResponse.ok(data=result.model_dump(), message="段落已优化")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/drafts/{draft_id}/sections/{section_id}/risk-check", response_model=ApiResponse)
async def risk_check_section(
    draft_id: int,
    section_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """段落风险检测（夸大/虚假检测）"""
    svc = ResumeService(db)
    try:
        result = await svc.risk_check_section(current_user.id, draft_id, section_id)
        return ApiResponse.ok(data=result.model_dump())
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/drafts/{draft_id}/export", response_model=ApiResponse)
async def export_draft(
    draft_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """导出完整简历（标记为 finalized）"""
    svc = ResumeService(db)
    result = await svc.export_draft(current_user.id, draft_id)
    if not result:
        return ApiResponse.fail(code=40401, message="草稿不存在")
    return ApiResponse.ok(data=result, message="简历已导出")


@router.get("/drafts/{draft_id}/pdf")
async def download_pdf(
    draft_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """下载简历 PDF 文件"""
    svc = ResumeService(db)
    pdf_buffer = await svc.generate_pdf(current_user.id, draft_id)
    if not pdf_buffer:
        return ApiResponse.fail(code=40401, message="草稿不存在")
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=resume_{draft_id}.pdf"},
    )


@router.delete("/drafts/{draft_id}", response_model=ApiResponse)
async def delete_draft(
    draft_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除简历草稿（级联删除所有段落）"""
    svc = ResumeService(db)
    try:
        await svc.delete_draft(current_user.id, draft_id)
        return ApiResponse.ok(message="草稿已删除")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)
