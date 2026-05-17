"""题库接口：题目查询、答题批改、错题本"""

from fastapi import APIRouter

router = APIRouter(prefix="/questions", tags=["题库练习"])

admin_router = APIRouter(prefix="/admin/questions", tags=["管理-题库"])


@router.get("")
async def list_questions():
    ...


@router.get("/{question_id}")
async def get_question(question_id: int):
    ...


@router.post("/{question_id}/answer")
async def submit_answer(question_id: int):
    ...


@router.get("/wrong")
async def list_wrong_questions():
    ...


@router.post("/wrong/{wrong_id}/retry")
async def retry_wrong_question(wrong_id: int):
    ...


@admin_router.post("")
async def create_question():
    ...


@admin_router.put("/{question_id}")
async def update_question(question_id: int):
    ...
