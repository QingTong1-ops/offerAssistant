# Offer指南针 — 技术架构设计文档

> 版本: v1.1 | 日期: 2026-05-17 | 作者: 架构组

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

### 1.2 现有代码现状

**后端（`backend/offerAssistant/`）**：

已有基础设施（截至 2026-05-17）：
- `app/config.py` — 全局配置，所有敏感信息统一从 `.env` 读取
- `app/database.py` — 异步 SQLAlchemy 引擎 + Session 工厂 + Base 基类
- `app/security.py` — JWT 生成/校验 + bcrypt 密码哈希
- `app/api/deps.py` — `get_db` + `get_current_user` 依赖注入
- `app/utils/llm.py` — DeepSeek LLM 实例工厂
- `app/utils/pdf.py` — PDF 简历解析 + 面试报告导出
- `app/utils/mask.py` — 手机号/邮箱/姓名脱敏工具
- `app/models/` — 9 个 ORM 模型文件（全部 18 张表建模完成）
- `app/schemas/` — 11 个 Pydantic Schema 文件（请求/响应体定义，含桩）
- `app/api/` — 12 个路由文件（分层路由注册，含桩）
- `app/services/` — 12 个 Service 文件（业务逻辑层，含桩）
- `alembic.ini` + `alembic/env.py` — 数据库迁移基础设施（URL 由 env.py 从 `.env` 注入）
- AI 面试模块已从旧 `core/` + `api/endpoints.py` 重构到新分层架构，SSE 流式接口完整可用

待实现：认证业务逻辑（`auth_service.py`）、用户 CRUD、诊断、路径规划、题库、简历优化、看板、管理后台的具体业务代码。

**前端（`frontend/offerAssistant-frontend/`）**：基于 Vue 3 + Vite + TailwindCSS，有 9 个页面路由。除 AIInterviewView 接入了后端 API 外，其余页面均为**静态 mock 数据 + localStorage**。

### 1.3 目标架构

将项目从"单模块原型"改造为"可协作开发的全栈应用"，引入数据库持久化、JWT 认证、分层架构，为 6 大功能模块提供完整后端支撑。**基础架构已落地，各模块路由/Service 桩代码已就位，B/C/D 可并行开发。**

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

## 8. 部署架构

```
┌──────────────────────────────────────────────────────┐
│                     Nginx (反向代理)                    │
│  ├─ /api/*         → backend:8000                     │
│  ├─ /admin/*       → frontend-admin (待开发)            │
│  └─ /*             → frontend (静态文件)                │
└──────────────────────────────────────────────────────┘
         │                          │
    frontend (Vue)            backend (FastAPI)
    nginx 静态托管              uvicorn (4 workers)
         │                          │
         │                     MySQL 8.0
         │                     DeepSeek API (外部)
```

### 环境变量清单（`.env`）

```bash
# 数据库
DATABASE_URL=mysql+asyncmy://user:password@localhost:3306/offer_assistant

# JWT
JWT_SECRET_KEY=<随机生成 32 位字符串>
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# DeepSeek API
DEEPSEEK_API_KEY=sk-xxx
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1

# 服务
HOST=0.0.0.0
PORT=8000
DEBUG=false
```

### requirements.txt（扩展后）

```txt
fastapi==0.111.0
uvicorn[standard]==0.29.0
python-multipart==0.0.9
sqlalchemy[asyncio]==2.0.30
asyncmy==0.2.9                       # MySQL 异步驱动
alembic==1.13.1
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
pydantic==2.7.4
langchain==0.2.6
langchain-openai==0.1.14
langchain-community==0.2.6
pypdf==4.2.0
python-dotenv==1.0.1
httpx==0.27.0
reportlab==4.0.8
```

---

## 附录 A：开发优先级建议

| 阶段 | 范围 | 内容 |
|------|------|------|
| **P0（基础）** | 后端框架搭建 | database.py, security.py, ORM models 建表, Alembic 初始化 |
| **P0** | 用户认证 | auth api + service + 前端 Login/Register 页面 |
| **P0** | 重构现有面试模块 | 迁移 endpoints.py → 新架构，增加数据库持久化 |
| **P1（核心）** | 诊断模块 | 门槛库 CRUD + 自诊提交 + 报告生成 |
| **P1** | 路径规划 | AI 路径生成 + 资源推荐 |
| **P2（增强）** | 训练营 | 题库 + 错题本 + 答题框架评估 |
| **P2** | 简历优化 | STAR 引导 + AI 润色 + 风险检测 |
| **P2** | 数据看板 | 成长曲线 + 进度统计 |
| **P3（辅助）** | 管理后台 | 后台登录 + 内容管理 + 用户统计 |

## 附录 B：前端与后端模块对应关系

| 前端页面 | 后端 API 模块 | 当前状态 |
|----------|-------------|---------|
| HomeView | — | 静态页，无需改动 |
| LoginView, RegisterView | `auth` | 路由桩已就位，B 负责补全业务逻辑 |
| DiagnoseView | `diagnosis`, `job-requirements` | 路由桩已就位，B 负责补全 |
| RoadmapView | `learning-paths`, `learning-resources` | 路由桩已就位，B 负责补全 |
| SkillsView, QuestionsView | `questions` | 路由桩已就位，C 负责补全 |
| WrongBookView | `questions/wrong` | 路由桩已就位，C 负责补全 |
| InterviewPracticeView | — | 静态页，可保持 |
| MockAnswerView | `mock-answer` | 路由桩已就位，C 负责补全 |
| AIInterviewView | `interview` | ✅ 后端已重构完成，API 完整可用 |
| InterviewHistoryView | `interview/records` | ✅ 后端 API 已就位，前端待对接 |
| ResumeView | `resume` | 需接入后端 |
| DashboardView | `dashboard` | **待开发** |
| ProfileView | `user` | 需接入后端 |
| Admin pages | `admin` | **待开发** |

## 附录 C：后端开发人员分工

> 团队共 4 人。A 兼任架构师，承担基础架构 + 已启动的 AI 面试 + AI 简历优化。
> 其余模块按领域耦合度和 AI 集成复杂度拆分给 B / C / D 三人。

### 分工总览

| 开发者 | 负责模块 | 优先级 | AI 服务数 | 模块数 |
|--------|---------|--------|-----------|--------|
| **A** | 基础架构 + AI 面试 + 简历优化 | P0 | 2（改进行已有） | 3 |
| **B** | 认证 + 诊断 + 路径规划 | P0/P1 | 2 | 3 |
| **C** | 训练营（题库 + 面试答题训练） | P2 | 1 | 2 |
| **D** | 数据看板 + 管理后台 | P2/P3 | 0 | 2 |

### 开发者 A：基础架构 + AI 面试 + 简历优化 `[P0，阻塞 B/C/D]`

> A 已完成部分 AI 面试代码，在此基础上重构。同时承担全部基础设施搭建。

**已完成（截至 2026-05-17）：**

```
app/config.py                          # ✅ 全局配置（全部配置从 .env 读取，无硬编码默认值）
app/database.py                        # ✅ 异步 SQLAlchemy 引擎 + Session 工厂 + Base 基类
app/security.py                        # ✅ JWT 创建/校验、bcrypt 密码哈希
app/api/deps.py                        # ✅ 依赖注入：get_db、get_current_user
app/schemas/common.py                  # ✅ ApiResponse 统一包装、PageRequest、PageResponse
app/utils/llm.py                       # ✅ DeepSeek LLM 实例工厂（从 core/llm.py 迁移）
app/utils/mask.py                      # ✅ 手机号/邮箱/姓名脱敏工具
app/models/user.py                     # ✅ User、UserProfile
app/models/admin.py                    # ✅ Admin 管理员表
app/models/                            # ✅ 全部 9 个 Model 文件、__init__.py 统一导出
app/schemas/                           # ✅ 全部 11 个 Schema 文件（user/auth/diagnosis/...）、__init__.py
app/api/__init__.py                    # ✅ 汇总注册所有 router
app/api/                               # ✅ 全部 12 个路由文件（含桩）、deps.py
app/services/                          # ✅ 全部 12 个 Service 文件（含桩）、__init__.py
app/utils/pdf.py                       # ✅ PDF 解析 + 报告导出（合并旧 pdf_service + pdf_export_service）
alembic.ini + alembic/env.py           # ✅ 数据库迁移基础设施（URL 由 env.py 从 .env 注入）
alembic/versions/                      # ✅ 迁移脚本目录（待首次 migration）
main.py                                # ✅ 适配新 app 包结构
requirements.txt                       # ✅ 扩展：sqlalchemy, asyncmy, alembic, python-jose, passlib
init_db.py                             # ✅ 更新模型导入列表

────────────────────────────────────────────────────────
# AI 面试模块 ✅ 已完整重构

app/models/interview.py                # ✅ InterviewRecord, InterviewMessage, InterviewFramework
app/schemas/interview.py               # ✅ ChatMessage, ChatRequest, EndInterviewRequest, InterviewRecordResponse
app/api/interview.py                   # ✅ 全部 8 个端点：parse-resume, start(SSE), chat(SSE), end(SSE),
                                        #    export-pdf, GET records, GET records/{id}, DELETE records/{id}
app/services/interview_service.py      # ✅ 完整业务逻辑：提示词构建、SSE 流式对话、报告生成、历史管理
```

**待实现（仅业务逻辑，框架已就位）：**

```
app/models/resume.py                   # ✅ ORM 已建表
app/schemas/resume.py                  # ✅ Schema 已定义
app/api/resume.py                      # 路由桩已就位
app/services/resume_service.py         # STAR 引导拆解、AI 润色、夸大/虚假检测（AI 驱动）
```

**关键交付：**
1. ✅ `get_db` + `get_current_user` 依赖注入，供 B/C/D 直接复用
2. ✅ 现有 AI 面试 5 个接口已完整重构到新分层架构，新增 3 个历史管理端点
3. ⬜ 简历段落 AI 润色 + STAR 引导填写 + 风险检测 — 框架就位，业务代码待补
4. ✅ Alembic 基础设施就位（首次 migration 待执行）
5. ✅ 旧 `core/` `api/` `models/` `services/` `utils/` 目录已清理

**依赖关系：** 无前置依赖。`app/database.py` + `app/security.py` + `app/api/deps.py` + `app/schemas/common.py` 已交付，B/C/D 可并行开始。

**对应接口（文档第 5 节）：** 5.8（AI 面试）、5.9（简历优化）

---

### 开发者 B：认证 + 诊断 + 路径规划 `[P0/P1]`

> 用户认证是 P0 基础设施（阻塞所有需登录的模块），诊断与路径规划是 P1 核心 AI 功能。

**负责文件：**

```
# 认证模块（P0，迁移自 A）
app/models/user.py                     # ✅ User、UserProfile（已建表）
app/schemas/user.py                    # ✅ RegisterRequest, LoginRequest, TokenResponse, UserProfileResponse
app/schemas/auth.py                    # ✅ SendCodeRequest, CodeLoginRequest
app/api/auth.py                        # 路由桩已就位 → 补全 POST /register, /login, /login-by-code, /send-code, /refresh
app/api/user.py                        # 路由桩已就位 → 补全 GET/PUT /profile, GET /profile/masked
app/services/auth_service.py           # 注册、登录、验证码、token 签发/刷新
app/services/user_service.py           # 用户信息 CRUD、脱敏

# 诊断 + 路径规划模块（P1）
app/models/job_requirement.py          # ✅ JobRequirement（已建表）
app/models/diagnosis.py                # ✅ DiagnosisRecord, DiagnosisDetail（已建表）
app/models/learning_path.py            # ✅ LearningPath, PathTask, LearningResource（已建表）

app/schemas/job_requirement.py         # ✅ JobRequirementResponse, JobRequirementCreate
app/schemas/diagnosis.py               # ✅ DimensionScore, DiagnosisSubmitRequest, DiagnosisReportResponse, GapDetail
app/schemas/learning_path.py           # ✅ LearningPathResponse, PathTaskResponse, LearningResourceResponse

app/api/job_requirement.py             # 路由桩已就位 → GET /job-requirements, GET /{id}, Admin CRUD
app/api/diagnosis.py                   # 路由桩已就位 → POST /submit, GET /reports, GET /reports/{id}
app/api/learning_path.py               # 路由桩已就位 → POST /generate, GET /paths, GET /paths/{id}, 资源推荐

app/services/job_requirement_service.py # 门槛库查询/筛选/匹配
app/services/diagnosis_service.py      # 五维评分计算、差距分析、可改变/不可改变项分类（AI 驱动）
app/services/learning_path_service.py  # 主路径+备选路径生成、周任务拆分（AI 驱动）、资源推荐
```

**关键交付：**
1. JWT 认证闭环（注册 → 登录 → token → 校验 → 刷新），复用 A 已交付的 `security.py`
2. 用户信息 CRUD + 脱敏展示（复用 A 已交付的 `mask.py`）
3. 门槛库按 方向×企业梯度 筛选，管理员可增删改
4. 诊断链路：提交自评 → AI 匹配门槛 → 差距分析 → 标注可改变/不可改变项
5. 路径生成：基于诊断报告 AI 生成主路径 + 2~3 条备选方案（降级求职/考研/考编等）
6. 路径按周拆解任务，支持任务完成勾选
7. 学习资源库 + AI 个性化推荐（按薄弱点推送）

**依赖（当前状态）：**
- ✅ A 的 `get_db`、`get_current_user`、`PageResponse`、`ApiResponse` — 已交付
- ✅ A 的 `app/security.py` — JWT/密码哈希已就位
- ✅ A 的 `app/utils/llm.py` — 已交付
- ✅ A 的 `app/utils/mask.py` — 脱敏工具已就位
- ✅ 全部 Model / Schema / 路由桩 / Service 桩 — 已就位
- ⬜ B 主要负责：补全 `auth/user/diagnosis/learning_path/job_requirement` 五组 Service + API
- 与 D 协调：D 的看板模块需要查询诊断和路径数据做统计

**对应接口（文档第 5 节）：** 5.1（认证）、5.2（用户）、5.3（门槛库）、5.4（自诊）、5.5（路径规划）

---

### 开发者 C：训练营 — 题库 + 面试答题训练 `[P2]`

> 技术基础强化 + 面试答题逻辑训练，含 1 个 AI 评估服务。

**负责文件：**

```
app/models/question.py                 # Question, UserAnswer, WrongQuestion
app/models/interview.py                # InterviewFramework（仅框架定义表）

app/schemas/question.py                # QuestionResponse, QuestionDetail, AnswerRequest, AnswerResponse

app/api/question.py                    # GET /questions（?direction=&category=&difficulty=&page=&size=）
                                        # GET /questions/{id}（不含答案）
                                        # POST /questions/{id}/answer（自动批改）
                                        # GET /questions/wrong, POST /questions/wrong/{id}/retry
                                        # Admin: POST/PUT /admin/questions
app/api/mock_answer.py                 # GET /mock-answer/frameworks
                                        # POST /mock-answer/evaluate（AI 框架完整性检测）
                                        # GET /mock-answer/history, GET /mock-answer/growth-curve

app/services/question_service.py       # 选题策略、自动批改（选择/实操）、错题本管理、掌握度追踪
app/services/mock_answer_service.py    # STAR/DPPS 框架完整性检测、缺失环节标注、话术优化建议（AI 驱动）
```

**关键交付：**
1. 按方向/分类/难度筛选题目，分页查询
2. 提交答案自动批改（选择对比答案、实操题 AI 评估），记录得分
3. 错题自动收录 → 重复练习 → 掌握标记（`is_mastered`）
4. 答题框架库（STAR / 定义-原理-场景-实践）
5. AI 评估用户回答的框架完整度，标注缺失环节，给出话术补全+结构优化建议
6. 表达完整度历史评分曲线

**依赖（当前状态）：**
- ✅ A 的 `get_db`、`get_current_user`、`PageResponse`、`ApiResponse` — 已交付
- ✅ A 的 `app/utils/llm.py` — 已交付
- ✅ A 的 `app/models/user.py` — 已交付
- ✅ `app/models/` `app/schemas/` `app/api/` `app/services/` 对应文件 — 桩代码已就位
- ⬜ C 主要负责：补全 `question_service.py` + `mock_answer_service.py` 业务逻辑 + 对接 AI + 替换路由桩
- 与 D 协调：D 的管理后台需要题目的 admin CRUD（C 实现接口，D 可调用）

**对应接口（文档第 5 节）：** 5.6（题库练习）、5.7（面试答题逻辑训练）

---

### 开发者 D：数据看板 + 管理后台 `[P2/P3]`

> 负责用户侧数据可视化和管理员侧内容管理。AI 模块由 A/B/C 承担，D 不涉及 AI 调用。
> D 的模块数量少但横跨面广，适合同时承担前后端联调协调。

**负责文件：**

```
app/models/dashboard.py                # GrowthMetric

app/schemas/dashboard.py               # GrowthCurveResponse, TrainingStatsResponse, PathProgressResponse

app/api/dashboard.py                   # GET /dashboard/growth-curve（?metric_type=&days=90）
                                        # GET /dashboard/training-stats
                                        # GET /dashboard/path-progress
app/api/admin.py                       # POST /admin/login
                                        # GET /admin/users/stats, GET /admin/users
                                        # GET /admin/dashboard
                                        # PUT /admin/content/semester

app/services/dashboard_service.py      # 多维度成长曲线聚合、训练完成度计算、路径进度计算
app/services/admin_service.py          # 管理员登录认证、用户量/活跃度统计、学期/内容更新
```

**关键交付：**
1. 能力成长曲线：按 `metric_type`（技术基础/面试表达/简历得分）查询历史数据点
2. 训练完成度统计：题库完成率、模拟面试次数、简历优化进度
3. 求职路径进度：当前阶段 → 已完成里程碑 → 待完成任务
4. 管理后台登录（独立于普通用户认证，用 `Admin` 表）
5. 管理首页面板：用户总数、日活、报告生成数、面试次数
6. 学期更新接口：管理员按学期更新 JD/门槛/路径建议

**依赖（当前状态）：**
- ✅ A 的 `get_db`、`ApiResponse` — 已交付
- ✅ A 的 `app/models/user.py`、`app/models/admin.py` — 已交付
- ✅ `app/models/dashboard.py` / `app/schemas/` / `app/api/` / `app/services/` 对应文件 — 桩代码已就位
- ⬜ D 主要负责：补全 `dashboard_service.py` + `admin_service.py` 业务逻辑 + 替换路由桩
- B 的 `diagnosis_records` 表 + `learning_paths` 表（看板统计需要跨表查询）
- C 的 `user_answers` 表 + `wrong_questions` 表（训练统计需要）

> **注意：** D 的 dashboard 需要跨模块聚合数据。建议 D 不直接修改 B/C 的 Model 文件，而是通过 B/C 提供的查询接口或直接 SQL 聚合查询实现。

**对应接口（文档第 5 节）：** 5.10（数据看板）、5.11（管理后台），以及 5.3/5.6 中的 Admin 标记接口

---

### 模块归属与接口对照速查

| 文档章节 | 模块 | 负责人 | 路由前缀 |
|---------|------|--------|---------|
| 5.1 | 认证 | **B** | `/api/auth/*` |
| 5.2 | 用户 | **B** | `/api/user/*` |
| 5.3 | 门槛库 | **B** | `/api/job-requirements/*` |
| 5.4 | 自诊 | **B** | `/api/diagnosis/*` |
| 5.5 | 路径规划 | **B** | `/api/learning-paths/*`, `/api/learning-resources/*` |
| 5.6 | 题库练习 | **C** | `/api/questions/*` |
| 5.7 | 面试训练 | **C** | `/api/mock-answer/*` |
| 5.8 | AI 面试 | **A** | `/api/interview/*` |
| 5.9 | 简历优化 | **A** | `/api/resume/*` |
| 5.10 | 数据看板 | **D** | `/api/dashboard/*` |
| 5.11 | 管理后台 | **D** | `/api/admin/*` |

### 协作约定

| 约定 | 说明 |
|------|------|
| **开发顺序** | ✅ A 已交付 `database.py` + `security.py` + `deps.py` + `common.py` + 全部 Model/Schema/路由桩/Service 桩，B/C/D 已可并行开始 |
| **Model 文件** | ✅ 全部 9 个 Model 已建表。各自维护所属 Model。如需加外键关联到他人 Model（如 D 的看板需跨表查询 B/C 的表），先沟通再改 |
| **Alembic 迁移** | ✅ `alembic.ini` + `env.py` 就位（URL 由 `env.py` 从 `.env` 注入，不在 ini 中硬编码）。首次 `alembic revision --autogenerate -m "init"` 待执行。之后每人改了自己的 Model 后自己生成迁移脚本，冲突时 A 协调合并 |
| **AI 服务** | 统一走 A 提供的 `app/utils/llm.py` → `get_llm()`，不各自封装 LLM 调用 |
| **LLM 温度参数** | 诊断/报告类用 `temperature=0.3`，对话/润色类用 `temperature=1.0`，面试类使用现有配置 `temperature=1.2` |
| **接口联调** | 路由前缀和 API 定义以本文档第 5 节为准，不可冲突。前端联调时由 D 统一协调 |
| **Admin 接口归属** | 业务内容的 admin CRUD（如 job-requirements、questions）实现在模块负责人的路由文件里，但挂载在 `/api/admin/` 前缀下 |
| **代码评审** | 推送 `refs/for/master`，至少 1 人 Code Review +1 后 submit |
| **Git 分支** | 每人用自己的分支开发：A=`dev_A`、B=`dev_B`、C=`dev_C`、D=`dev_D` |
