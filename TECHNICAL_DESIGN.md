# Offer指南针 — 技术架构设计文档

> 版本: v1.2 | 日期: 2026-06-08 | 作者: 架构组

---

## 目录

1. [概述与现状分析](#1-概述与现状分析)
2. [技术选型](#2-技术选型)
3. [后端代码框架结构](#3-后端代码框架结构)
4. [数据库表设计](#4-数据库表设计)
5. [API 接口定义](#5-api-接口定义)
6. [前端路由与页面结构](#6-前端路由与页面结构)
7. [开发规范](#7-开发规范)
8. [部署架构](#8-部署架构)

---

## 1. 概述与现状分析

### 1.1 项目定位

Offer指南针是一款面向应届校招生的 AI 求职辅助平台，核心能力涵盖：求职门槛透明化、多维度自我诊断、差距分析、路径规划、技能训练、AI 模拟面试、简历优化、数据看板。

---

## 2. 技术选型

| 层 | 技术 | 说明 |
|---|---|---|
| **Web 框架** | FastAPI 0.111+ | 已在用，异步支持好，自动生成 OpenAPI 文档 |
| **ORM** | SQLAlchemy 2.0 + Alembic | Python 最成熟的 ORM，支持异步，Alembic 做数据库迁移 |
| **数据库** | MySQL 8.0 | 关系型数据为主，后续可引入 Redis 做缓存 |
| **认证** | python-jose (JWT) + passlib | 无状态 JWT 令牌，bcrypt 密码哈希 |
| **LLM 框架** | LangChain + DeepSeek API | 已在用，封装所有 AI 调用 |
| **参数校验** | Pydantic v2 | FastAPI 原生集成，定义请求/响应 Schema |
| **前端** | Vue 3 + Vite + TailwindCSS | 已在用 |
| **图表** | ECharts 5 | 已在用，雷达图、折线图 |
| **HTTP 客户端** | Axios | 前端统一请求封装（替代裸 fetch） |

---

## 3. 后端代码框架结构

### 3.1 目标目录结构

```
backend/offerAssistant/
├── main.py                        # 应用启动器（uvicorn）
├── requirements.txt               # Python 依赖
├── alembic.ini                    # Alembic 数据库迁移配置
├── alembic/                       # 迁移脚本目录
│   └── versions/
├── app/                           # 应用主包
│   ├── __init__.py
│   ├── config.py                  # 全局配置（从 .env 读取）
│   ├── database.py                # 数据库引擎 & Session 工厂
│   ├── security.py                # JWT 生成/校验、密码哈希
│   │
│   ├── models/                    # ORM 实体类（SQLAlchemy Model）
│   │   ├── __init__.py
│   │   ├── user.py                # User, UserProfile
│   │   ├── diagnosis.py           # DiagnosisRecord, DiagnosisDetail
│   │   ├── job_requirement.py     # JobRequirement
│   │   ├── learning_path.py       # LearningPath, PathTask, LearningResource
│   │   ├── question.py            # Question, UserAnswer, WrongQuestion
│   │   ├── interview.py           # InterviewRecord, InterviewMessage
│   │   ├── resume.py              # ResumeDraft, ResumeSection
│   │   └── admin.py               # Admin
│   │
│   ├── schemas/                   # Pydantic Schema（请求体/响应体定义）
│   │   ├── __init__.py
│   │   ├── user.py                # 注册/登录请求、用户信息响应
│   │   ├── diagnosis.py           # 测评提交、报告响应
│   │   ├── job_requirement.py     # 门槛数据响应
│   │   ├── learning_path.py       # 路径/任务响应
│   │   ├── question.py            # 题目、答题请求/响应
│   │   ├── interview.py           # 面试请求（已有）/ 报告响应
│   │   ├── resume.py              # 简历段落请求/响应
│   │   └── common.py              # 通用响应（分页、错误）
│   │
│   ├── api/                       # 路由层（仅定义路由，不写业务逻辑）
│   │   ├── __init__.py            # 汇总所有 router
│   │   ├── deps.py                # 依赖注入（get_db, get_current_user）
│   │   ├── auth.py                # /api/auth/*
│   │   ├── user.py                # /api/user/*
│   │   ├── diagnosis.py           # /api/diagnosis/*
│   │   ├── job_requirement.py     # /api/job-requirements/*
│   │   ├── learning_path.py       # /api/learning-paths/*
│   │   ├── question.py            # /api/questions/*
│   │   ├── interview.py           # /api/interview/*（重构自现有 endpoints.py）
│   │   ├── resume.py              # /api/resume/*
│   │   ├── dashboard.py           # /api/dashboard/*
│   │   └── admin.py               # /api/admin/*
│   │
│   ├── services/                  # 业务逻辑层（每个文件对应一个领域）
│   │   ├── __init__.py
│   │   ├── auth_service.py        # 注册、登录、token 刷新
│   │   ├── user_service.py        # 用户信息 CRUD、脱敏
│   │   ├── diagnosis_service.py   # 测评计算、差距分析、报告生成
│   │   ├── job_requirement_service.py  # 门槛库查询
│   │   ├── learning_path_service.py    # 路径生成（AI 驱动）
│   │   ├── question_service.py         # 题库服务、自动批改
│   │   ├── interview_service.py        # AI 面试对话（已有，重构）
│   │   ├── resume_service.py           # STAR 引导、简历润色（AI 驱动）
│   │   ├── dashboard_service.py        # 成长曲线、进度统计
│   │   └── admin_service.py            # 管理后台业务
│   │
│   └── utils/                     # 工具函数
│       ├── __init__.py
│       ├── llm.py                 # LLM 工厂（从 core/llm.py 迁移）
│       ├── pdf.py                 # PDF 解析 + 导出（合并现有服务）
│       └── mask.py                # 数据脱敏工具
```

### 3.2 分层原则

```
main.py                    → 启动入口，只调 uvicorn.run()
    ↓
app/api/*.py               → 路由层：只做参数提取、调用 service、返回响应
    ↓
app/services/*.py          → 业务层：所有领域逻辑，调用 model 和外部 API
    ↓
app/models/*.py            → 数据层：SQLAlchemy ORM 映射
app/schemas/*.py           → 数据层：Pydantic 请求/响应 Schema
app/config.py              → 配置
app/database.py            → DB 连接
app/security.py            → 认证安全
```

**核心纪律：**
- **路由层不写业务逻辑**，只做：参数校验 → 调 service → 返回
- **Service 层不处理 HTTP**，不接触 Request/Response 对象
- **Model 层只定义表结构**，不写业务方法（避免充血模型）
- **Schema 层**负责请求体/响应体的序列化定义

### 3.3 关键模块设计示例

#### app/database.py
```python
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
```

#### app/api/deps.py
```python
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer
from app.security import decode_access_token
from app.database import get_db

security_scheme = HTTPBearer()

async def get_current_user(
    token: str = Depends(security_scheme),
    db = Depends(get_db)
) -> User:
    payload = decode_access_token(token.credentials)
    user = await db.get(User, payload["sub"])
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user
```

#### app/api/auth.py（示例路由）
```python
from fastapi import APIRouter, Depends
from app.schemas.user import RegisterRequest, LoginRequest, TokenResponse
from app.services.auth_service import AuthService
from app.database import get_db

router = APIRouter(prefix="/auth", tags=["认证"])

@router.post("/register", response_model=TokenResponse)
async def register(req: RegisterRequest, db = Depends(get_db)):
    return await AuthService(db).register(req)

@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db = Depends(get_db)):
    return await AuthService(db).login(req)
```

#### app/services/auth_service.py（示例业务逻辑）
```python
class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, req: RegisterRequest) -> TokenResponse:
        # 1. 检查手机号/邮箱是否已注册
        # 2. 密码 bcrypt 哈希
        # 3. 插入 user 记录
        # 4. 生成 JWT 返回
        ...

    async def login(self, req: LoginRequest) -> TokenResponse:
        # 1. 查用户
        # 2. 校验密码
        # 3. 生成 JWT 返回
        ...
```

---

## 4. 数据库表设计

### 4.1 ER 图概要

```
User ──1:N── UserProfile
User ──1:N── DiagnosisRecord ──1:N── DiagnosisDetail
User ──1:N── LearningPath ──1:N── PathTask
User ──1:N── UserAnswer ──1:N── Question
User ──1:N── WrongQuestion
User ──1:N── InterviewRecord ──1:N── InterviewMessage
User ──1:N── ResumeDraft ──1:N── ResumeSection
User ──1:N── GrowthMetric

JobRequirement（独立，管理员维护）
Question（独立题库，管理员维护）
LearningResource（独立资源库，管理员维护）
InterviewFramework（独立，管理员维护）
Admin（独立管理员表）
```

### 4.2 建表语句（SQLAlchemy ORM 定义）

#### 模块 1：用户中心

```python
# app/models/user.py

from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone = Column(String(20), unique=True, nullable=True, comment="手机号（加密存储）")
    email = Column(String(120), unique=True, nullable=True, comment="邮箱")
    password_hash = Column(String(255), nullable=False, comment="bcrypt 哈希")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
    updated_at = Column(DateTime, server_default="CURRENT_TIMESTAMP", onupdate="CURRENT_TIMESTAMP")

    # 关联
    profile = relationship("UserProfile", back_populates="user", uselist=False)
    diagnosis_records = relationship("DiagnosisRecord", back_populates="user")
    learning_paths = relationship("LearningPath", back_populates="user")
    interview_records = relationship("InterviewRecord", back_populates="user")
    resume_drafts = relationship("ResumeDraft", back_populates="user")


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    name = Column(String(50), nullable=True, comment="脱敏后姓名")
    school = Column(String(100), nullable=True, comment="学校")
    school_tier = Column(String(20), nullable=True, comment="985 / 211 / 双一流 / 其他")
    degree = Column(String(20), nullable=True, comment="本科 / 硕士 / 博士")
    major = Column(String(100), nullable=True, comment="专业")
    graduation_year = Column(String(10), nullable=True, comment="预计毕业时间")
    target_position = Column(String(50), nullable=True, comment="目标岗位")
    target_city = Column(String(20), nullable=True, comment="目标城市")
    target_company_tier = Column(String(20), nullable=True, comment="大厂 / 中厂 / 小厂")
    internship_count = Column(Integer, default=0, comment="实习经历数")
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
    updated_at = Column(DateTime, server_default="CURRENT_TIMESTAMP", onupdate="CURRENT_TIMESTAMP")

    user = relationship("User", back_populates="profile")
```

#### 模块 2：岗位门槛库 & 诊断

```python
# app/models/job_requirement.py

class JobRequirement(Base):
    __tablename__ = "job_requirements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    direction = Column(String(20), nullable=False, comment="后端 / 前端 / 算法 / 测试")
    company_tier = Column(String(20), nullable=False, comment="大厂 / 中厂 / 小厂")
    company_name = Column(String(50), nullable=True, comment="具体公司名")
    position_name = Column(String(100), nullable=False, comment="岗位名称")
    education_requirement = Column(Text, nullable=True, comment="学历要求描述")
    skill_requirements = Column(Text, nullable=True, comment="技能要求 JSON")
    experience_requirement = Column(Text, nullable=True, comment="经验要求描述")
    bonus_items = Column(Text, nullable=True, comment="加分项 JSON")
    semester = Column(String(20), nullable=False, comment="数据学期，如 2026春招")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
    updated_at = Column(DateTime, server_default="CURRENT_TIMESTAMP", onupdate="CURRENT_TIMESTAMP")


# app/models/diagnosis.py

class DiagnosisRecord(Base):
    __tablename__ = "diagnosis_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    target_position = Column(String(50), nullable=False)
    target_company_tier = Column(String(20), nullable=False)
    overall_score = Column(Integer, nullable=False, comment="综合匹配度 0-100")
    gap_count_critical = Column(Integer, default=0, comment="关键缺口数")
    gap_count_moderate = Column(Integer, default=0)
    suggested_weeks = Column(Integer, nullable=True, comment="建议冲刺周数")
    report_json = Column(Text, nullable=True, comment="完整报告 JSON")
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")

    user = relationship("User", back_populates="diagnosis_records")
    details = relationship("DiagnosisDetail", back_populates="record")


class DiagnosisDetail(Base):
    __tablename__ = "diagnosis_details"

    id = Column(Integer, primary_key=True, autoincrement=True)
    record_id = Column(Integer, ForeignKey("diagnosis_records.id"), nullable=False)
    dimension = Column(String(50), nullable=False, comment="计算机基础 / 编程能力 / 项目经验 / 系统架构 / 软技能")
    sub_dimension = Column(String(50), nullable=True, comment="子维度")
    user_score = Column(Integer, nullable=False, comment="用户自评 1-10")
    target_score = Column(Integer, nullable=False, comment="目标分值 1-10")
    gap = Column(Integer, nullable=False, comment="差距")
    is_changable = Column(Boolean, default=True, comment="是否可改变")

    record = relationship("DiagnosisRecord", back_populates="details")
```

#### 模块 3：路径规划器

```python
# app/models/learning_path.py

class LearningPath(Base):
    __tablename__ = "learning_paths"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    diagnosis_id = Column(Integer, ForeignKey("diagnosis_records.id"), nullable=True)
    path_type = Column(String(20), nullable=False, comment="main(主路径) / alternative(备选)")
    title = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    total_weeks = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")

    user = relationship("User", back_populates="learning_paths")
    tasks = relationship("PathTask", back_populates="path", order_by="PathTask.week_number, PathTask.order_in_week")


class PathTask(Base):
    __tablename__ = "path_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    path_id = Column(Integer, ForeignKey("learning_paths.id"), nullable=False)
    week_number = Column(Integer, nullable=False)
    order_in_week = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    resource_ids = Column(String(500), nullable=True, comment="关联资源ID，逗号分隔")
    is_completed = Column(Boolean, default=False)

    path = relationship("LearningPath", back_populates="tasks")


class LearningResource(Base):
    __tablename__ = "learning_resources"

    id = Column(Integer, primary_key=True, autoincrement=True)
    direction = Column(String(20), nullable=False, comment="后端/前端/算法/通用")
    topic = Column(String(100), nullable=False, comment="Redis/Kafka/算法等")
    title = Column(String(200), nullable=False)
    url = Column(String(500), nullable=True)
    resource_type = Column(String(20), nullable=False, comment="免费课程/付费课程/文档/题库/书籍")
    cost = Column(String(10), default="免费")
    difficulty = Column(String(10), nullable=True, comment="入门/初级/中级/高级")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
```

#### 模块 4：训练营

```python
# app/models/question.py

class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    direction = Column(String(20), nullable=False, comment="后端/前端/算法")
    category = Column(String(30), nullable=False, comment="计算机基础/算法/系统设计/编程语言等")
    question_type = Column(String(20), nullable=False, comment="choice(选择) / practice(实操)")
    difficulty = Column(String(10), nullable=False, comment="easy/medium/hard")
    title = Column(Text, nullable=False)
    options = Column(Text, nullable=True, comment="选择题选项 JSON")
    answer = Column(Text, nullable=False, comment="正确答案")
    score = Column(Integer, default=10, comment="分值")
    dimension = Column(String(50), nullable=True, comment="考察维度")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")


class UserAnswer(Base):
    __tablename__ = "user_answers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    user_answer = Column(Text, nullable=False)
    is_correct = Column(Boolean, nullable=False)
    score_earned = Column(Integer, default=0)
    time_spent_seconds = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")


class WrongQuestion(Base):
    __tablename__ = "wrong_questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    total_attempts = Column(Integer, default=1)
    is_mastered = Column(Boolean, default=False)
    last_attempt_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")


# app/models/interview.py

class InterviewRecord(Base):
    __tablename__ = "interview_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    resume_file_name = Column(String(200), nullable=True)
    resume_text = Column(Text, nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    overall_score = Column(Integer, nullable=True, comment="综合得分 0-100")
    rating = Column(String(20), nullable=True, comment="优秀/良好/待提升")
    tech_depth = Column(Integer, nullable=True, comment="技术深度 0-10")
    logic = Column(Integer, nullable=True, comment="表达逻辑 0-10")
    breadth = Column(Integer, nullable=True, comment="知识广度 0-10")
    adaptability = Column(Integer, nullable=True, comment="应变能力 0-10")
    granularity = Column(Integer, nullable=True, comment="细节颗粒度 0-10")
    report_json = Column(Text, nullable=True, comment="完整报告 JSON")
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")

    user = relationship("User", back_populates="interview_records")
    messages = relationship("InterviewMessage", back_populates="record", order_by="InterviewMessage.sequence")


class InterviewMessage(Base):
    __tablename__ = "interview_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    record_id = Column(Integer, ForeignKey("interview_records.id"), nullable=False)
    sequence = Column(Integer, nullable=False)
    role = Column(String(10), nullable=False, comment="interviewer / candidate")
    content = Column(Text, nullable=False)

    record = relationship("InterviewRecord", back_populates="messages")


class InterviewFramework(Base):
    __tablename__ = "interview_frameworks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False, comment="STAR / 定义-原理-场景-实践")
    description = Column(Text, nullable=True)
    steps = Column(Text, nullable=False, comment="步骤 JSON 数组")
    is_active = Column(Boolean, default=True)


# app/models/resume.py

class ResumeDraft(Base):
    __tablename__ = "resume_drafts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    version = Column(String(10), nullable=True, comment="版本号 V1.0")
    status = Column(String(20), default="draft", comment="draft / reviewed / finalized")
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
    updated_at = Column(DateTime, server_default="CURRENT_TIMESTAMP", onupdate="CURRENT_TIMESTAMP")

    user = relationship("User", back_populates="resume_drafts")
    sections = relationship("ResumeSection", back_populates="draft")


class ResumeSection(Base):
    __tablename__ = "resume_sections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    draft_id = Column(Integer, ForeignKey("resume_drafts.id"), nullable=False)
    section_type = Column(String(30), nullable=False, comment="basic_info / education / project / skill / certificate")
    star_s = Column(Text, nullable=True, comment="Situation")
    star_t = Column(Text, nullable=True, comment="Task")
    star_a = Column(Text, nullable=True, comment="Action")
    star_r = Column(Text, nullable=True, comment="Result")
    original_text = Column(Text, nullable=True)
    optimized_text = Column(Text, nullable=True, comment="AI 润色后")
    risk_flags = Column(Text, nullable=True, comment="风险提示 JSON")
    order_index = Column(Integer, default=0)

    draft = relationship("ResumeDraft", back_populates="sections")
```

#### 模块 5：数据看板

```python
# app/models/dashboard.py

class GrowthMetric(Base):
    __tablename__ = "growth_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    metric_type = Column(String(30), nullable=False, comment="tech_basic / interview_express / resume_score")
    metric_value = Column(Integer, nullable=False, comment="分值 0-100")
    recorded_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
```

#### 模块 6：管理后台

```python
# app/models/admin.py

class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="admin", comment="admin / super_admin")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
```

---

## 5. API 接口定义

> 约定：所有接口前缀 `/api`，需要认证的标注 `[Auth]`，管理后台标注 `[Admin]`。
> 响应格式统一：`{ "code": 0, "message": "ok", "data": {...} }`

### 5.1 认证模块 `/api/auth`

| 方法 | 路径 | 认证 | 描述 | 请求体 | 响应体 |
|------|------|------|------|--------|--------|
| POST | `/api/auth/register` | 否 | 手机号/邮箱注册 | `RegisterRequest` | `TokenResponse` |
| POST | `/api/auth/login` | 否 | 账号密码登录 | `LoginRequest` | `TokenResponse` |
| POST | `/api/auth/login-by-code` | 否 | 验证码登录 | `CodeLoginRequest` | `TokenResponse` |
| POST | `/api/auth/send-code` | 否 | 发送验证码 | `SendCodeRequest` | `{}` |
| POST | `/api/auth/refresh` | Auth | 刷新 Token | - | `TokenResponse` |

**核心 Schema：**

```python
class RegisterRequest(BaseModel):
    register_type: Literal["phone", "email"]
    account: str                          # 手机号或邮箱
    password: str                         # 明文，后端 bcrypt 加密
    code: str                             # 验证码

class LoginRequest(BaseModel):
    account: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 86400               # 24小时
```

### 5.2 用户模块 `/api/user`

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| GET | `/api/user/profile` | Auth | 获取个人信息 |
| PUT | `/api/user/profile` | Auth | 更新个人信息 |
| GET | `/api/user/profile/masked` | Auth | 获取脱敏后信息（对外展示） |

```python
class UserProfileResponse(BaseModel):
    name: str | None
    school: str | None
    school_tier: str | None
    degree: str | None
    major: str | None
    graduation_year: str | None
    target_position: str | None
    target_city: str | None
    target_company_tier: str | None
    internship_count: int
```

### 5.3 岗位门槛库 `/api/job-requirements`

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| GET | `/api/job-requirements` | 否 | 门槛库列表（支持 ?direction=&tier= 筛选） |
| GET | `/api/job-requirements/{id}` | 否 | 单个门槛详情 |
| POST | `/api/admin/job-requirements` | Admin | 新增门槛数据 |
| PUT | `/api/admin/job-requirements/{id}` | Admin | 修改门槛数据 |
| DELETE | `/api/admin/job-requirements/{id}` | Admin | 删除门槛数据 |

```python
class JobRequirementResponse(BaseModel):
    id: int
    direction: str                      # 后端 / 前端 / 算法 / 测试
    company_tier: str                   # 大厂 / 中厂 / 小厂
    company_name: str | None
    position_name: str
    education_requirement: str | None
    skill_requirements: str | None      # JSON string
    experience_requirement: str | None
    bonus_items: str | None             # JSON string
    semester: str
```

### 5.4 自诊模块 `/api/diagnosis`

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| POST | `/api/diagnosis/submit` | Auth | 提交测评数据，生成诊断报告 |
| GET | `/api/diagnosis/reports` | Auth | 历史诊断报告列表 |
| GET | `/api/diagnosis/reports/{id}` | Auth | 诊断报告详情（含差距分析） |
| POST | `/api/diagnosis/cognitive-acknowledge` | Auth | 认知校准确认（记录用户已阅读） |

```python
class DiagnosisSubmitRequest(BaseModel):
    target_position: str
    target_company_tier: str
    # 五维自评分数
    dimensions: list[DimensionScore]

class DimensionScore(BaseModel):
    dimension: str                      # computer_basic / coding / project / architecture / soft_skill
    sub_dimension: str
    score: int                          # 1-10

class DiagnosisReportResponse(BaseModel):
    id: int
    overall_score: int                  # 0-100
    gap_count_critical: int
    gap_count_moderate: int
    suggested_weeks: int | None
    details: list[GapDetail]
    changable_items: list[str]          # 可改变项
    unchangable_items: list[str]        # 不可改变项
    improvement_plan: list[ImprovementItem]

class GapDetail(BaseModel):
    dimension: str
    sub_dimension: str
    user_score: int
    target_score: int
    gap: int
    is_changable: bool
```

### 5.5 路径规划器 `/api/learning-paths`

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| POST | `/api/learning-paths/generate` | Auth | 基于诊断报告生成主路径+备选路径（AI 驱动） |
| GET | `/api/learning-paths` | Auth | 用户所有路径列表 |
| GET | `/api/learning-paths/{id}` | Auth | 路径详情（含周任务） |
| PUT | `/api/learning-paths/{id}/tasks/{task_id}/complete` | Auth | 标记任务完成 |
| GET | `/api/learning-resources` | 否 | 学习资源列表（?direction=&topic=） |
| GET | `/api/learning-resources/recommend` | Auth | AI 推荐个性化学习资源 |

```python
class LearningPathResponse(BaseModel):
    id: int
    path_type: Literal["main", "alternative"]
    title: str
    description: str | None
    total_weeks: int
    tasks: list[PathTaskResponse]

class PathTaskResponse(BaseModel):
    id: int
    week_number: int
    order_in_week: int
    title: str
    description: str | None
    is_completed: bool
```

### 5.6 题库练习 `/api/questions`

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| GET | `/api/questions` | 否 | 题库列表（?direction=&category=&difficulty=&page=&size=） |
| GET | `/api/questions/{id}` | 否 | 题目详情（不含答案） |
| POST | `/api/questions/{id}/answer` | Auth | 提交答案，自动批改 |
| GET | `/api/questions/wrong` | Auth | 错题本列表 |
| POST | `/api/questions/wrong/{id}/retry` | Auth | 重做错题 |
| POST | `/api/admin/questions` | Admin | 新增题目 |
| PUT | `/api/admin/questions/{id}` | Admin | 修改题目 |

```python
class AnswerRequest(BaseModel):
    answer: str

class AnswerResponse(BaseModel):
    is_correct: bool
    score_earned: int
    correct_answer: str
    explanation: str | None
```

### 5.7 面试答题逻辑训练 `/api/mock-answer`

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| GET | `/api/mock-answer/frameworks` | 否 | 获取答题框架列表（STAR等） |
| POST | `/api/mock-answer/evaluate` | Auth | 提交回答，AI 检测框架完整性并打分 |
| GET | `/api/mock-answer/history` | Auth | 历史模拟答题记录 |
| GET | `/api/mock-answer/growth-curve` | Auth | 表达完整度成长曲线 |

```python
class MockAnswerEvaluateRequest(BaseModel):
    question: str                       # 面试问题
    framework: str                      # "STAR" | "DPPS"
    answer: str                         # 用户回答

class MockAnswerEvaluateResponse(BaseModel):
    completeness_score: int             # 框架完整度 0-100
    missing_parts: list[str]            # 缺失环节
    optimized_answer: str               # 优化后回答
    suggestions: list[str]              # 优化建议
```

### 5.8 AI 面试 `/api/interview`（重构已有接口）

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| POST | `/api/interview/parse-resume` | Auth | 上传 PDF 简历解析 |
| POST | `/api/interview/start` | Auth | 生成面试官开场白（SSE 流式） |
| POST | `/api/interview/chat` | Auth | 面试对话（SSE 流式） |
| POST | `/api/interview/end` | Auth | 结束面试，生成报告（SSE 流式） |
| POST | `/api/interview/export-pdf` | Auth | 导出面试报告 PDF |
| GET | `/api/interview/records` | Auth | 面试历史记录列表 |
| GET | `/api/interview/records/{id}` | Auth | 单次面试详情（含对话记录） |
| DELETE | `/api/interview/records/{id}` | Auth | 删除面试记录 |

> 注意：SSE 流式接口维持现有格式 `data: {"token": "..."}\n\n`，结束标志 `data: [DONE]\n\n`

### 5.9 简历优化 `/api/resume`

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| POST | `/api/resume/drafts` | Auth | 创建简历草稿 |
| GET | `/api/resume/drafts` | Auth | 简历草稿列表 |
| GET | `/api/resume/drafts/{id}` | Auth | 草稿详情 |
| PUT | `/api/resume/drafts/{id}/sections/{section_id}` | Auth | 更新简历段落 |
| POST | `/api/resume/drafts/{id}/sections/{section_id}/optimize` | Auth | AI 润色段落 |
| POST | `/api/resume/drafts/{id}/sections/{section_id}/risk-check` | Auth | 段落风险检测 |
| POST | `/api/resume/drafts/{id}/export` | Auth | 导出完整简历 |

```python
class ResumeOptimizeRequest(BaseModel):
    star_s: str | None
    star_t: str | None
    star_a: str | None
    star_r: str | None
    original_text: str

class ResumeOptimizeResponse(BaseModel):
    optimized_text: str
    suggestions: list[str]

class ResumeRiskCheckResponse(BaseModel):
    has_risk: bool
    risk_items: list[RiskItem]

class RiskItem(BaseModel):
    severity: Literal["high", "medium", "low"]
    description: str
    suggestion: str
```

### 5.10 数据看板 `/api/dashboard`

| 方法 | 路径 | 认证 | 描述 |
|------|------|------|------|
| GET | `/api/dashboard/growth-curve` | Auth | 能力成长曲线数据（?metric_type=&days=90） |
| GET | `/api/dashboard/training-stats` | Auth | 训练完成度统计 |
| GET | `/api/dashboard/path-progress` | Auth | 求职路径进度 |

```python
class GrowthCurveResponse(BaseModel):
    metric_type: str
    data_points: list[DataPoint]

class DataPoint(BaseModel):
    date: str
    value: int

class TrainingStatsResponse(BaseModel):
    total_questions: int
    completed_questions: int
    completion_rate: float
    mock_interview_count: int
    resume_draft_count: int
    resume_finalized: bool
```

### 5.11 管理后台 `/api/admin`

| 方法 | 路径 | 权限 | 描述 |
|------|------|------|------|
| POST | `/api/admin/login` | 否 | 管理员登录 |
| GET | `/api/admin/users/stats` | Admin | 用户量、活跃度统计 |
| GET | `/api/admin/users` | Admin | 用户列表 |
| GET | `/api/admin/dashboard` | Admin | 管理后台首页数据 |
| PUT | `/api/admin/content/semester` | Admin | 更新当前学期 |

> 题库管理、门槛库管理的 API 已分别挂在 `/api/admin/questions` 和 `/api/admin/job-requirements` 下。

---

## 6. 前端路由与页面结构

### 6.1 路由表（保持现有 + 扩展）

```javascript
// frontend/src/router/index.js

const routes = [
  { path: '/',              name: 'home',               component: () => import('@/views/HomeView.vue') },
  { path: '/login',         name: 'login',              component: () => import('@/views/LoginView.vue') },       // 新增
  { path: '/register',      name: 'register',           component: () => import('@/views/RegisterView.vue') },    // 新增
  { path: '/diagnose',      name: 'diagnose',           component: () => import('@/views/DiagnoseView.vue'), meta: { requiresAuth: true } },
  { path: '/roadmap',       name: 'roadmap',            component: () => import('@/views/RoadmapView.vue'), meta: { requiresAuth: true } },
  { path: '/skills',        name: 'skills',             component: () => import('@/views/SkillsView.vue'), meta: { requiresAuth: true } },
  { path: '/questions',     name: 'questions',          component: () => import('@/views/QuestionsView.vue'), meta: { requiresAuth: true } },  // 新增：题库练习
  { path: '/wrong-book',    name: 'wrong-book',         component: () => import('@/views/WrongBookView.vue'), meta: { requiresAuth: true } }, // 新增：错题本
  { path: '/mock-answer',   name: 'mock-answer',        component: () => import('@/views/MockAnswerView.vue'), meta: { requiresAuth: true } },// 新增：答题逻辑训练
  { path: '/interview-practice', name: 'interview-practice', component: () => import('@/views/InterviewPracticeView.vue'), meta: { requiresAuth: true } },
  { path: '/ai-interview',  name: 'ai-interview',       component: () => import('@/views/AIInterviewView.vue'), meta: { requiresAuth: true } },
  { path: '/interview-history', name: 'interview-history', component: () => import('@/views/InterviewHistoryView.vue'), meta: { requiresAuth: true } },
  { path: '/resume',        name: 'resume',             component: () => import('@/views/ResumeView.vue'), meta: { requiresAuth: true } },
  { path: '/profile',       name: 'profile',            component: () => import('@/views/ProfileView.vue'), meta: { requiresAuth: true } },
  { path: '/dashboard',     name: 'dashboard',          component: () => import('@/views/DashboardView.vue'), meta: { requiresAuth: true } }, // 新增：数据看板
]
```

### 6.2 前端目录结构优化

```
frontend/offerAssistant-frontend/src/
├── api/                        # API 调用层（新增）
│   ├── client.js               # Axios 实例（baseURL, 拦截器, token 注入）
│   ├── auth.js                 # 认证相关 API
│   ├── user.js                 # 用户信息 API
│   ├── diagnosis.js            # 诊断 API
│   ├── jobRequirement.js       # 门槛库 API
│   ├── learningPath.js         # 路径规划 API
│   ├── question.js             # 题库 API
│   ├── interview.js            # 面试 API
│   ├── resume.js               # 简历 API
│   └── dashboard.js            # 看板 API
├── stores/                     # Pinia 状态管理（新增）
│   ├── auth.js                 # 用户认证状态
│   ├── user.js                 # 用户信息状态
│   └── interview.js            # 面试状态
├── router/
│   └── index.js                # 路由定义 + 导航守卫
├── views/                      # 页面组件（保持现有 + 新增）
├── components/                 # 通用组件（保持现有）
└── main.js                     # 入口
```

#### Axios 客户端封装示例

```javascript
// src/api/client.js
import axios from 'axios'

const client = axios.create({
  baseURL: 'http://localhost:8000/api',
  timeout: 30000,
})

// 请求拦截器：自动注入 JWT
client.interceptors.request.use(config => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器：统一错误处理
client.interceptors.response.use(
  response => response.data,
  error => {
    if (error.response?.status === 401) {
      localStorage.removeItem('access_token')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

export default client
```

---

## 7. 开发规范

### 7.1 命名规范

| 对象 | 规范 | 示例 |
|------|------|------|
| 数据库表 | 小写 + 下划线，复数 | `users`, `job_requirements` |
| ORM Model 类 | PascalCase，单数 | `User`, `JobRequirement` |
| Pydantic Schema | PascalCase，动词+名词 | `RegisterRequest`, `DiagnosisReportResponse` |
| API 路由文件 | 小写 + 下划线 | `auth.py`, `learning_path.py` |
| Service 类 | PascalCase + Service 后缀 | `AuthService`, `DiagnosisService` |
| Service 方法 | snake_case，动词开头 | `create_user()`, `get_report()` |
| 前端 API 函数 | camelCase | `postLogin()`, `getJobRequirements()` |
| Git 分支 | `feature/模块-描述` 或 `fix/描述` | `feature/diagnosis-api`, `fix/jwt-expire` |

### 7.2 响应格式统一

```python
# 成功
{ "code": 0, "message": "ok", "data": { ... } }

# 业务错误
{ "code": 40001, "message": "手机号已注册", "data": null }

# 认证错误
{ "code": 40100, "message": "Token 已过期", "data": null }
```

错误码区间：`400xx` 参数错误，`401xx` 认证错误，`403xx` 权限错误，`404xx` 资源不存在，`500xx` 服务端错误。

### 7.3 分页规范

```python
class PageRequest(BaseModel):
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1, le=100)

class PageResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    size: int
    pages: int                          # total / size 向上取整
```

### 7.4 Gerrit 代码提交流程

本项目使用 **Gerrit** 进行代码评审，不允许直接推送到 `master` 分支。所有提交必须经过 review + vote + submit 流程。

#### 仓库地址

| 仓库 | 地址 |
|------|------|
| 前端 | `ssh://23301058@gerrit.lilingkun.com:29418/offerAssistant-frontend` |
| 后端 | `ssh://23301058@gerrit.lilingkun.com:29418/offerAssistant` |

#### 首次克隆与配置

```bash
# 克隆仓库（二选一）
git clone "ssh://23301058@gerrit.lilingkun.com:29418/offerAssistant-frontend"
git clone "ssh://23301058@gerrit.lilingkun.com:29418/offerAssistant"

# 安装 commit-msg hook（关键：用于自动生成 Change-Id）
cd <仓库目录>
gitdir=$(git rev-parse --git-dir)
scp -p -P 29418 23301058@gerrit.lilingkun.com:hooks/commit-msg "${gitdir}/hooks/"
```

> **说明**：commit-msg hook 会在每次 `git commit` 时自动在提交信息末尾追加唯一的 `Change-Id`，Gerrit 用它来追踪同一个 patch 的多个版本。

#### 日常提交步骤

```bash
# 1. 确保在工作目录内（前端或后端仓库）
cd frontend/offerAssistant-frontend    # 或 cd backend/offerAssistant

# 2. 拉取最新代码
git pull origin master

# 3. 正常开发，添加修改
git add <文件>

# 4. 提交（hook 会自动生成 Change-Id）
git commit -m "feat: 功能描述

详细说明（可选）

Change-Id: I..."

# 5. 推送到 Gerrit 评审分支（refs/for/master）
#    注意：不是直接推送到 master，而是 refs/for/master
git push origin HEAD:refs/for/master
```

#### 推送后流程

推送成功后，Gerrit 会返回评审 URL：

```
remote: SUCCESS
remote:   https://gerrit.lilingkun.com/c/offerAssistant/+/2732 docs: 添加技术架构设计文档 [NEW]
```

1. 打开返回的 URL，进入 Gerrit 评审页面
2. 评审人进行 **Code Review** 投票（-2 / -1 / 0 / +1 / +2）
3. **+2** 且 **Verified +1** 后，点击 **Submit** 合入 master

#### Change-Id 注意事项

- **不要手动删除或修改** commit 信息中的 `Change-Id:` 行
- 如果 `git commit --amend` 修改了提交，Change-Id 保持不变，Gerrit 会识别为同一 patch 的新版本
- 如果推送时遇到 `missing Change-Id` 错误，说明 hook 未安装成功，需重新执行 `scp` 获取 hook
- 如果推送时遇到 `no new changes`，说明该 Change-Id 对应的提交已经合入 master，无需重复推送

#### 常见错误处理

| 错误 | 原因 | 解决 |
|------|------|------|
| `missing Change-Id` | commit-msg hook 未安装 | 执行 `scp` 获取 hook 后 `git commit --amend` |
| `no new changes` | 该 Change-Id 已合入远程 | 确认远程 master 是否已包含此提交 |
| `not permitted` | 直接推到 master 分支 | 改为 `refs/for/master` |
| Change-Id 不完整 | Windows 下手动拼接失败 | 用 `openssl rand -hex 20` 生成 40 位 hex |

### 7.5 禁止事项

- 禁止将 `.env`、`credentials` 等敏感文件提交到仓库
- 禁止在路由层写数据库查询或业务逻辑
- 禁止跨层调用（如 api 直接调 model）
- 禁止硬编码配置值（统一走 `config.py` / `.env`）
- 前端禁止裸写 `fetch`，统一用封装的 Axios 实例

---

## 附录 ：后端实现状态总览

> 最后更新: 2026-06-08 | 团队共 4 人（A/B/C/D）

---

### 整体进度汇总

| 模块 | 对应接口 | 负责人 | 状态 | 说明 |
|------|---------|--------|------|------|
| 基础架构 | — | A | ✅ 完成 | 全部基础设施已交付 |
| 认证 (5.1) | `/api/auth/*` | B | ✅ 完成 | 注册/登录/验证码/刷新全部实现 |
| 用户 (5.2) | `/api/user/*` | B | ✅ 完成 | CRUD + 脱敏 + 头像上传（超出设计新增） |
| 岗位门槛库 (5.3) | `/api/job-requirements/*` | B | ✅ 完成 | 筛选/详情/Admin CRUD |
| 自诊 (5.4) | `/api/diagnosis/*` | B | ✅ 完成 | 五维自评 + AI 差距分析 + 认知校准 |
| 路径规划 (5.5) | `/api/learning-paths/*` | B | ✅ 完成 | AI 路径生成 + 资源推荐 + 任务标记 |
| 题库练习 (5.6) | `/api/questions/*` | C | ✅ 完成 | 含 AI 实操题评分 + 管理员删除接口（超出设计新增） |
| 面试答题训练 (5.7) | `/api/mock-answer/*` | C | ✅ 完成 | evaluate(AI) + MockAnswerRecord 持久化模型已建 |
| AI 面试 (5.8) | `/api/interview/*` | A | ✅ 完成 | SSE 流式 + 报告生成 + 历史管理 + PDF 导出 |
| 简历优化 (5.9) | `/api/resume/*` | A | ✅ 完成 | 草稿CRUD + AI润色 + STAR引导 + 风险检测 + 导出 |
| 数据看板 (5.10) | `/api/dashboard/*` | D | ✅ 完成 | 成长曲线 + 训练统计 + 路径进度 |
| 管理后台 (5.11) | `/api/admin/*` | D | ✅ 完成 | 登录/用户统计/用户列表/面板/学期更新 |

---

### 开发者 A：基础架构 + AI 面试 + 简历优化

**已完成：**

```
# 基础架构 ✅
app/config.py                          # ✅ 全局配置（.env 读取 + .env.local 覆盖）
app/database.py                        # ✅ 异步 SQLAlchemy 引擎 + Session 工厂 + Base 基类
app/security.py                        # ✅ JWT 创建/校验、bcrypt 密码哈希
app/api/deps.py                        # ✅ 依赖注入：get_db、get_current_user、get_current_admin
app/schemas/common.py                  # ✅ ApiResponse 统一包装、PageRequest、PageResponse
app/utils/llm.py                       # ✅ DeepSeek LLM 实例工厂
app/utils/mask.py                      # ✅ 手机号/邮箱/姓名脱敏工具
app/utils/pdf.py                       # ✅ PDF 解析 + 面试报告 PDF 导出
app/utils/code_store.py                # ✅ 验证码存储（Redis 优先 + 内存兜底）
app/utils/email.py                     # ✅ 邮件发送客户端
app/utils/sms.py                       # ✅ 短信发送客户端
app/models/                            # ✅ 全部 10 个 Model 文件（含 mock_answer.py）
app/schemas/                           # ✅ 全部 11 个 Schema 文件
app/api/__init__.py                    # ✅ 汇总注册所有 router
alembic.ini + alembic/env.py           # ✅ 数据库迁移基础设施
main.py                                # ✅ 应用启动入口
requirements.txt                       # ✅ 完整依赖清单
init_db.py                             # ✅ 建表脚本

# AI 面试模块 ✅
app/models/interview.py                # ✅ InterviewRecord, InterviewMessage, InterviewFramework
app/schemas/interview.py               # ✅ ChatMessage, ChatRequest, EndInterviewRequest, InterviewRecordResponse
app/api/interview.py                   # ✅ 全部 8 个端点：parse-resume, start(SSE), chat(SSE), end(SSE),
                                        #    export-pdf, GET records, GET records/{id}, DELETE records/{id}
app/services/interview_service.py      # ✅ 完整业务逻辑：提示词构建、SSE 流式对话、报告生成、历史管理
```

**简历优化模块 ✅ 已实现：**

```
app/models/resume.py                   # ✅ ResumeDraft, ResumeSection ORM
app/schemas/resume.py                  # ✅ 完整 Schema（含 CreateRequest, UpdateRequest, OptimizeRequest）
app/api/resume.py                      # ✅ 7 个端点：create-draft, list-drafts, get-draft,
                                        #    update-section, optimize(AI), risk-check(AI), export
app/services/resume_service.py         # ✅ 完整业务：草稿CRUD + AI润色(STAR整合) + AI风险检测 + 导出
```

---

### 开发者 B：认证 + 诊断 + 路径规划 — ✅ 全部完成

```
# 认证模块 ✅
app/api/auth.py                        # ✅ 5 个端点：register, login, login-by-code, send-code, refresh
app/services/auth_service.py           # ✅ 完整业务：注册/登录/验证码(SMS+Email+Redis)/token刷新

# 用户模块 ✅
app/api/user.py                        # ✅ 4 个端点：GET/PUT profile, GET profile/masked, POST avatar
app/services/user_service.py           # ✅ 完整业务：get/update/masked profile, avatar upload

# 岗位门槛库 ✅
app/api/job_requirement.py             # ✅ 5 个端点：列表/详情/Admin增删改
app/services/job_requirement_service.py # ✅ 完整 CRUD

# 诊断模块 ✅
app/api/diagnosis.py                   # ✅ 4 个端点：submit, reports, reports/{id}, cognitive-acknowledge
app/services/diagnosis_service.py      # ✅ 631行完整实现：五维评分 + AI差距分析 + 门槛匹配 + 持久化 + 降级兜底

# 路径规划模块 ✅
app/api/learning_path.py               # ✅ 6 个端点：generate, list, detail, complete-task, resources, recommend
app/services/learning_path_service.py  # ✅ 659行完整实现：AI路径生成 + 周任务拆分 + AI资源推荐 + 降级兜底
```

---

### 开发者 C：训练营 — 题库 + 面试答题训练 — ✅ 全部完成

```
# 题库模块 ✅
app/api/question.py                    # ✅ 7 个端点：list, detail, answer, wrong-list, retry, admin-create/update/delete
app/services/question_service.py       # ✅ 252行完整实现：筛选/分页/AI实操评分/错题本/掌握追踪/Admin CRUD

# 面试答题训练 ✅
app/api/mock_answer.py                 # ✅ 4 个端点：frameworks, evaluate, history, growth-curve
app/services/mock_answer_service.py    # ✅ evaluate(AI) 完整实现
app/models/mock_answer.py             # ✅ MockAnswerRecord 持久化模型（评估结果入库）
```

**备注：** `history()` 和 `growth_curve()` 当前返回空数据，待接入 MockAnswerRecord 查询逻辑。模型层已就绪，Service 层接入为小量工作。

---

### 开发者 D：数据看板 + 管理后台 — ✅ 全部完成

```
# 数据看板 ✅
app/api/dashboard.py                   # ✅ 3 个端点：growth-curve, training-stats, path-progress
app/services/dashboard_service.py      # ✅ 136行完整实现：GrowthMetric聚合 + 跨表统计 + 路径进度计算

# 管理后台 ✅
app/api/admin.py                       # ✅ 5 个端点：login, users/stats, users, dashboard, content/semester
app/services/admin_service.py          # ✅ 167行完整实现：Admin登录 + 用户统计 + 用户列表(分页/搜索) + 面板 + 学期更新
```

---

### 实现与设计的差异说明

| 项 | 设计文档规定 | 实际实现 | 备注 |
|----|------------|---------|------|
| 用户头像 | 未规划 | ✅ `POST /api/user/avatar` | 超出设计，新增文件上传+本地存储 |
| 管理员认证 | 未明确 deps 层 | ✅ `get_current_admin` 依赖 | deps.py 新增管理员鉴权 |
| 题目删除 | 仅规划 POST/PUT | ✅ `DELETE /admin/questions/{id}` | 软删除，超出设计新增 |
| AI 实操评分 | 仅规划选择题批改 | ✅ LLM 自动评分实操题 | 超出设计，增强体验 |
| 验证码存储 | 未明确 | ✅ Redis 优先 + 内存兜底 | 新增 code_store.py |
| 短信/邮件 | 未明确 | ✅ sms.py + email.py | 新增发送客户端 |
| `.env` 管理 | 单一 `.env` | ✅ `.env.local` 覆盖 + `.env` 移入 gitignore | 敏感配置拆分 |
| 简历段落新建 | 设计仅 PUT 更新 | ✅ `PUT section_id=0` 新建段落 | 便于前端动态添加段落 |

---

### 剩余工作清单（按优先级）

| 优先级 | 模块 | 具体任务 | 负责人 |
|--------|------|---------|--------|
| **P2** | 面试答题训练 (5.7) | `history()` / `growth_curve()` 接入 MockAnswerRecord 查询 | C |
| **P3** | 数据库迁移 | 执行首次 `alembic revision --autogenerate` + `alembic upgrade head` | A |

---