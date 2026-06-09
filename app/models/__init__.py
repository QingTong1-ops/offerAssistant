"""ORM 模型汇总：统一导出所有 SQLAlchemy Model"""

from app.database import Base
from app.models.admin import Admin
from app.models.community import Comment, Post, PostCategory, PostLike
from app.models.dashboard import GrowthMetric
from app.models.diagnosis import DiagnosisDetail, DiagnosisRecord
from app.models.feedback import Feedback
from app.models.interview import InterviewFramework, InterviewMessage, InterviewRecord
from app.models.job_requirement import JobRequirement
from app.models.mock_answer import MockAnswerRecord
from app.models.learning_path import LearningPath, LearningResource, PathTask
from app.models.question import Question, UserAnswer, WrongQuestion
from app.models.resume import ResumeDraft, ResumeSection
from app.models.user import User, UserProfile
from app.models.user_interview_profile import UserInterviewProfile

__all__ = [
    "Base",
    "Admin",
    "Comment",
    "Feedback",
    "GrowthMetric",
    "DiagnosisDetail",
    "DiagnosisRecord",
    "InterviewFramework",
    "InterviewMessage",
    "InterviewRecord",
    "JobRequirement",
    "MockAnswerRecord",
    "LearningPath",
    "LearningResource",
    "PathTask",
    "Post",
    "PostCategory",
    "PostLike",
    "Question",
    "UserAnswer",
    "WrongQuestion",
    "ResumeDraft",
    "ResumeSection",
    "User",
    "UserInterviewProfile",
    "UserProfile",
]
