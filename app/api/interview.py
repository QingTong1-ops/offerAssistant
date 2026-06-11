"""AI面试接口：简历解析、流式对话、报告生成、历史记录"""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.interview import ChatRequest, EndInterviewRequest, StartRequest
from app.services.interview_service import InterviewService

router = APIRouter(prefix="/interview", tags=["AI 面试"])


@router.post("/parse-resume")
async def parse_resume(file: UploadFile = File(...)):
    """上传PDF简历并解析为纯文本"""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="只支持 PDF 格式的简历文件")
    contents = await file.read()
    # 简历解析无需登录态
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        service = InterviewService(db)
        return await service.parse_resume(contents)


@router.post("/start")
async def interview_start(
    req: StartRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据简历生成面试官开场白（SSE 流式 + Agent）

    返回的 SSE 流首条消息包含 session_id 字段，
    前端应在后续 /chat 和 /end 请求中回传该 session_id
    以保持面试会话连续性。
    """
    service = InterviewService(db)
    return StreamingResponse(
        service.generate_start(req.resume_text, user_id=current_user.id),
        media_type="text/event-stream",
    )


@router.post("/chat")
async def interview_chat(
    req: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """流式回复面试官的下一个问题（SSE 流式 + Agent）"""
    service = InterviewService(db)
    return StreamingResponse(
        service.chat(
            req.resume_text,
            req.history,
            req.user_message,
            user_id=current_user.id,
            session_id=req.session_id,
        ),
        media_type="text/event-stream",
    )


@router.post("/end")
async def interview_end(
    req: EndInterviewRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """结束面试并生成结构化评估报告（SSE 流式 + Agent）"""
    service = InterviewService(db)
    return StreamingResponse(
        service.end_interview(
            req.resume_text,
            req.history,
            current_user.id,
            req.resume_file_name,
            session_id=req.session_id,
        ),
        media_type="text/event-stream",
    )


@router.post("/export-pdf")
async def export_interview_pdf(
    report_data: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """导出面试报告为 PDF"""
    service = InterviewService(db)
    pdf_buffer = await service.export_pdf(report_data)
    return Response(
        content=pdf_buffer.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename=interview_report_"
                f"{report_data.get('overallScore', '0')}.pdf"
            )
        },
    )


@router.get("/records")
async def list_records(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取当前用户的面试历史记录列表"""
    service = InterviewService(db)
    return await service.list_records(current_user.id)


@router.get("/records/{record_id}")
async def get_record(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取单次面试详情（含对话记录）"""
    service = InterviewService(db)
    record = await service.get_record(current_user.id, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="面试记录不存在")
    return record


@router.delete("/records/{record_id}")
async def delete_record(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除指定面试记录"""
    service = InterviewService(db)
    deleted = await service.delete_record(current_user.id, record_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="面试记录不存在")
    return {"message": "已删除"}
