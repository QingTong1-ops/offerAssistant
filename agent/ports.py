"""Agent 层与后端之间的端口（Protocol）。

依赖倒置的核心：`agent/` 只认识这里的抽象接口，**不导入任何 `app.*`**。
后端在 `app/adapters/agent_adapters.py` 中提供实现，构造 `InterviewAgent`
时通过 `AgentDependencies` 一次性注入。

这样 agent 设计层可以：
- 单独阅读/复盘（prompts → memory → tools → loop → agent 全在一个目录）；
- 脱离数据库与具体 LLM 配置做单元测试（注入 fake 即可）。
"""

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from agent.interview.memory import UserInterviewProfileData


@runtime_checkable
class LLMFactory(Protocol):
    """返回 LangChain ChatModel 的工厂（可设置 streaming / temperature）"""

    def __call__(self, streaming: bool = False) -> Any: ...


@runtime_checkable
class QuestionBank(Protocol):
    """题库检索端口：按主题 + 难度取一道题，支持排除已问题目"""

    async def fetch(
        self,
        topic: str,
        difficulty: int,
        exclude_ids: list[int] | None = None,
    ) -> dict | None: ...


@runtime_checkable
class ResumeContextProvider(Protocol):
    """简历上下文端口：返回技能栈、项目、经验年限、目标岗位等结构化信息"""

    async def get_context(self, user_id: int) -> dict: ...


@runtime_checkable
class KnowledgeBase(Protocol):
    """知识库检索端口：返回带出处与分数的知识片段。

    每个结果形如::

        {
            "content": "片段正文",
            "title": "文档标题",
            "source": "相对路径或 URL",
            "score": 0.82,
            "metadata": {...},
        }
    """

    async def search(
        self,
        query: str,
        topic: str | None = None,
        difficulty: str | None = None,
        k: int = 5,
    ) -> list[dict]: ...


@runtime_checkable
class ProfileStore(Protocol):
    """长期画像端口：跨面试的用户能力画像读写"""

    async def load(self, user_id: int) -> UserInterviewProfileData | None: ...

    async def save(self, profile: UserInterviewProfileData) -> None: ...


@runtime_checkable
class InterviewRecordStore(Protocol):
    """面试记录端口：落库一次面试的对话与报告"""

    async def save_record(
        self,
        *,
        user_id: int,
        resume_text: str,
        resume_file_name: str | None,
        history: list,
        report_data: dict | None,
        report_text: str,
    ) -> None: ...


@dataclass(slots=True)
class AgentDependencies:
    """Agent 运行所需的全部外部依赖（由后端注入）

    缓存会话需要切换请求级 DB session 时，只需整体替换 `agent.deps`，
    memory / 去重集合等会话内状态保持不变。
    """

    llm_factory: LLMFactory
    question_bank: QuestionBank
    resume_context_provider: ResumeContextProvider
    profile_store: ProfileStore
    record_store: InterviewRecordStore
    knowledge_base: KnowledgeBase
