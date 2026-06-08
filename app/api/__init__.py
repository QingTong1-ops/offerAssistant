from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.community import admin_router as admin_community_router
from app.api.community import router as community_router
from app.api.dashboard import router as dashboard_router
from app.api.diagnosis import router as diagnosis_router
from app.api.feedback import admin_router as admin_feedback_router
from app.api.feedback import router as feedback_router
from app.api.interview import router as interview_router
from app.api.job_requirement import admin_router as admin_jr_router
from app.api.job_requirement import router as job_requirement_router
from app.api.learning_path import resource_router as learning_resource_router
from app.api.learning_path import router as learning_path_router
from app.api.mock_answer import router as mock_answer_router
from app.api.question import admin_router as admin_question_router
from app.api.question import router as question_router
from app.api.resume import router as resume_router
from app.api.user import router as user_router

# 所有路由列表，在 app 创建时批量注册
routers = [
    auth_router,
    user_router,
    diagnosis_router,
    job_requirement_router,
    learning_path_router,
    learning_resource_router,
    mock_answer_router,
    question_router,
    interview_router,
    resume_router,
    feedback_router,
    community_router,
    dashboard_router,
    admin_router,
    admin_jr_router,
    admin_question_router,
    admin_feedback_router,
    admin_community_router,
]

__all__ = ["routers"]
