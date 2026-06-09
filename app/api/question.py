"""题库接口：题目查询、答题批改、错题本"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, get_current_admin
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.question import AnswerRequest, QuestionCreateRequest, QuestionUpdateRequest
from app.services.question_service import QuestionService

router = APIRouter(prefix="/questions", tags=["题库练习"])

admin_router = APIRouter(prefix="/admin/questions", tags=["管理-题库"])


@router.get("", response_model=ApiResponse)
async def list_questions(
    direction: str | None = Query(None, description="方向筛选：后端/前端/算法"),
    category: str | None = Query(None, description="分类筛选"),
    difficulty: str | None = Query(None, description="难度筛选：easy/medium/hard"),
    dimension: str | None = Query(None, description="维度筛选（如企业名）"),
    keyword: str | None = Query(None, description="标题关键词搜索"),
    unanswered_only: bool = Query(False, description="仅返回未答过的题目"),
    page: int = Query(1, ge=1, description="页码"),
    size: int = Query(20, ge=1, le=100, description="每页数量"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取题目列表"""
    service = QuestionService(db)
    result = await service.list_questions(
        direction=direction,
        category=category,
        difficulty=difficulty,
        dimension=dimension,
        keyword=keyword,
        unanswered_only=unanswered_only,
        user_id=current_user.id if unanswered_only else None,
        page=page,
        size=size,
    )
    return ApiResponse.ok(data=result)


@router.get("/dimensions", response_model=ApiResponse)
async def list_dimensions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取所有维度值（用于筛选下拉）"""
    service = QuestionService(db)
    result = await service.list_dimensions()
    return ApiResponse.ok(data=result)


@router.get("/wrong", response_model=ApiResponse)
async def list_wrong_questions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取错题本"""
    service = QuestionService(db)
    result = await service.list_wrong_questions(current_user.id)
    return ApiResponse.ok(data=result)


@router.post("/wrong/{wrong_id}/retry", response_model=ApiResponse)
async def retry_wrong_question(
    wrong_id: int,
    req: AnswerRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """重做错题"""
    service = QuestionService(db)
    try:
        result = await service.retry_wrong_question(current_user.id, wrong_id, req.answer)
        return ApiResponse.ok(data=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{question_id}", response_model=ApiResponse)
async def get_question(
    question_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取题目详情（不含答案）"""
    service = QuestionService(db)
    question = await service.get_question(question_id)
    if not question:
        raise HTTPException(status_code=404, detail="题目不存在")
    return ApiResponse.ok(data=question)


@router.post("/{question_id}/answer", response_model=ApiResponse)
async def submit_answer(
    question_id: int,
    req: AnswerRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """提交答案并自动批改"""
    service = QuestionService(db)
    try:
        result = await service.submit_answer(current_user.id, question_id, req.answer)
        return ApiResponse.ok(data=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.post("", response_model=ApiResponse)
async def create_question(
    req: QuestionCreateRequest,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """创建题目（管理员）"""
    service = QuestionService(db)
    try:
        question = await service.create_question(req)
        return ApiResponse.ok(data={"id": question.id}, message="题目创建成功")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/{question_id}", response_model=ApiResponse)
async def update_question(
    question_id: int,
    req: QuestionUpdateRequest,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """更新题目（管理员）"""
    service = QuestionService(db)
    try:
        question = await service.update_question(question_id, req)
        return ApiResponse.ok(data={"id": question.id}, message="题目更新成功")
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@admin_router.delete("/{question_id}", response_model=ApiResponse)
async def delete_question(
    question_id: int,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """删除题目（管理员）"""
    service = QuestionService(db)
    try:
        await service.delete_question(question_id)
        return ApiResponse.ok(data=None, message="题目已删除")
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))