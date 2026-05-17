"""自诊接口：测评提交、报告查询"""

from fastapi import APIRouter

router = APIRouter(prefix="/diagnosis", tags=["诊断"])


@router.post("/submit")
async def submit_diagnosis():
    ...


@router.get("/reports")
async def list_reports():
    ...


@router.get("/reports/{report_id}")
async def get_report(report_id: int):
    ...


@router.post("/cognitive-acknowledge")
async def cognitive_acknowledge():
    ...
