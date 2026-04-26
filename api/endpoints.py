from fastapi import APIRouter, File, UploadFile, HTTPException
from fastapi.responses import StreamingResponse, Response
from models.chat import ChatRequest, EndInterviewRequest
from services.pdf_service import parse_pdf
from services.interview_service import generate_interview_start, generate_interview_chat, generate_interview_report
from services.pdf_export_service import generate_interview_pdf


router = APIRouter()


@router.post("/parse-resume")
async def parse_resume(file: UploadFile = File(...)):
    """解析 PDF 简历，返回纯文本内容"""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="只支持 PDF 格式的简历文件")

    contents = await file.read()
    resume_text, page_count = parse_pdf(contents)

    return {"resume_text": resume_text, "page_count": page_count}


@router.post("/interview/start")
async def interview_start(resume_text: str = ""):
    """根据简历生成面试官开场白（SSE 流式）"""
    return StreamingResponse(generate_interview_start(resume_text), media_type="text/event-stream")


@router.post("/interview/chat")
async def interview_chat(req: ChatRequest):
    """流式回复面试官的下一个问题"""
    return StreamingResponse(
        generate_interview_chat(req.resume_text, req.history, req.user_message),
        media_type="text/event-stream"
    )


@router.post("/interview/end")
async def interview_end(req: EndInterviewRequest):
    """面试结束后生成结构化面试报告（SSE 流式）"""
    return StreamingResponse(
        generate_interview_report(req.resume_text, req.history),
        media_type="text/event-stream"
    )


@router.post("/interview/export-pdf")
async def export_interview_pdf(report_data: dict):
    """导出面试报告为PDF"""
    pdf_buffer = generate_interview_pdf(report_data)
    return Response(
        content=pdf_buffer.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=interview_report_{report_data.get('overallScore', '0')}.pdf"
        }
    )
