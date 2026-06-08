"""自诊接口：测评提交、报告查询、认知校准确认"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.diagnosis import DiagnosisReportResponse, DiagnosisSubmitRequest
from app.services.diagnosis_service import DiagnosisService, ServiceException

router = APIRouter(prefix="/diagnosis", tags=["诊断"])


class DiagnosisReportListData(BaseModel):
    """诊断报告列表响应体"""
    code: int = 0
    message: str = "ok"
    data: list[dict] = []


class CognitiveAcknowledgeRequest(BaseModel):
    """认知校准确认请求"""
    report_id: int


# ------------------------------------------------------------------
# 提交诊断
# ------------------------------------------------------------------
@router.post("/submit", response_model=ApiResponse)
async def submit_diagnosis(
    req: DiagnosisSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """提交五维自评数据，AI 生成诊断报告"""
    try:
        report = await DiagnosisService(db).submit(current_user.id, req)
        return ApiResponse.ok(data=report.model_dump(), message="诊断报告已生成")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)
    except Exception:
        return ApiResponse.fail(code=50000, message="诊断处理失败，请稍后重试")


# ------------------------------------------------------------------
# 历史报告列表
# ------------------------------------------------------------------
@router.get("/reports", response_model=DiagnosisReportListData)
async def list_reports(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取当前用户的历史诊断报告列表"""
    items = await DiagnosisService(db).list_reports(current_user.id)
    return DiagnosisReportListData(data=items)


# ------------------------------------------------------------------
# 报告详情
# ------------------------------------------------------------------
@router.get("/reports/{report_id}", response_model=ApiResponse)
async def get_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取某次诊断报告的详情（含差距分析和改进计划）"""
    report = await DiagnosisService(db).get_report(current_user.id, report_id)
    if not report:
        return ApiResponse.fail(code=40401, message="诊断报告不存在")
    return ApiResponse.ok(data=report.model_dump())


# ------------------------------------------------------------------
# 认知校准确认
# ------------------------------------------------------------------
@router.post("/cognitive-acknowledge", response_model=ApiResponse)
async def cognitive_acknowledge(
    req: CognitiveAcknowledgeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """确认用户已阅读并理解诊断报告（认知校准）"""
    ok = await DiagnosisService(db).cognitive_acknowledge(
        current_user.id, req.report_id
    )
    if not ok:
        return ApiResponse.fail(code=40401, message="诊断报告不存在")
    return ApiResponse.ok(message="认知校准确认已完成")
