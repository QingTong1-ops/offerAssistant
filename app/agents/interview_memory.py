"""面试记忆管理：短期会话记忆 + 长期用户画像"""

import json
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class InterviewSessionMemory:
    """单次面试的短期记忆 — 滑动窗口对话 + 结构化状态摘要

    不引入向量数据库，使用滑动窗口控制 token 消耗。
    每轮对话结束后更新结构化摘要，摘要注入下一轮 system prompt。
    """

    # 滑动窗口：保留最近 K 轮完整对话
    max_window_size: int = 8
    conversation_window: list[dict] = field(default_factory=list)

    # 面试开始时间（用于20分钟时长控制）
    start_time: datetime | None = None

    # 结构化摘要（每轮更新，注入下一轮 system prompt）
    session_state: dict = field(default_factory=lambda: {
        "asked_questions": [],       # [{"id": None, "topic": "Redis", "text": "..."}]
        "answer_scores": [],         # [7, 8, 6, ...] 最近每题评分
        "weak_points": [],           # ["分布式事务", "JVM调优"]
        "current_phase": "opening",
        "difficulty_level": 3,       # 动态难度 1-5
        "follow_up_count": 0,        # 当前题追问次数
        "round_count": 0,            # 当前阶段已完成轮次
        "phase_rounds": {},          # 每个阶段的轮次计数
        "self_intro_done": False,    # 是否已完成自我介绍
    })

    def add_exchange(self, role: str, content: str) -> None:
        """添加一轮对话到滑动窗口"""
        self.conversation_window.append({"role": role, "content": content})
        # 超过窗口大小时丢弃最早的
        if len(self.conversation_window) > self.max_window_size * 2:
            self.conversation_window = self.conversation_window[-(self.max_window_size * 2):]

    # ── 时长控制 ──────────────────────────────────────────────────

    def elapsed_seconds(self) -> float:
        """返回从面试开始到现在的秒数"""
        if self.start_time is None:
            return 0.0
        return (datetime.now() - self.start_time).total_seconds()

    def elapsed_minutes(self) -> float:
        """返回从面试开始到现在的分钟数"""
        return self.elapsed_seconds() / 60.0

    def is_time_up(self) -> bool:
        """面试时长是否已到上限（>= 18分钟，预留2分钟收尾）"""
        return self.elapsed_minutes() >= 18.0

    def time_status(self) -> str:
        """返回时长状态描述，供 prompt 注入"""
        if self.start_time is None:
            return "面试刚开始"
        mins = self.elapsed_minutes()
        if mins >= 18:
            return f"已进行 {mins:.0f} 分钟，已到面试尾声，本轮回答结束后不再提新问题，直接收尾总结"
        elif mins >= 12:
            return f"已进行 {mins:.0f} 分钟，注意控制节奏，准备收尾"
        elif mins >= 6:
            return f"已进行 {mins:.0f} 分钟，面试进行中"
        else:
            return f"已进行 {mins:.0f} 分钟"

    def add_question(self, topic: str, text: str, question_id: int | None = None) -> None:
        """记录已问题目，防止重复"""
        self.session_state["asked_questions"].append({
            "id": question_id,
            "topic": topic,
            "text": text[:100],  # 截取前100字做标识
        })
        self.session_state["round_count"] += 1
        phase = self.session_state["current_phase"]
        self.session_state["phase_rounds"][phase] = (
            self.session_state["phase_rounds"].get(phase, 0) + 1
        )

    def add_score(self, score: int) -> None:
        """记录评分"""
        self.session_state["answer_scores"].append(score)
        # 保留最近 10 个评分
        if len(self.session_state["answer_scores"]) > 10:
            self.session_state["answer_scores"] = self.session_state["answer_scores"][-10:]

    def add_weak_point(self, point: str) -> None:
        """添加薄弱点（去重）"""
        if point and point not in self.session_state["weak_points"]:
            self.session_state["weak_points"].append(point)

    def update_state(self, extracted: dict) -> None:
        """根据本轮 LLM 提取结果更新结构化状态"""
        if not extracted:
            return

        # 更新难度
        diff_adj = extracted.get("difficulty_adjustment", 0)
        if diff_adj != 0:
            new_diff = self.session_state["difficulty_level"] + diff_adj
            self.session_state["difficulty_level"] = max(1, min(5, new_diff))

        # 更新薄弱点
        for wp in extracted.get("new_weak_points", []):
            self.add_weak_point(wp)

        # 更新追问计数
        if extracted.get("follow_up_needed"):
            self.session_state["follow_up_count"] += 1
        else:
            self.session_state["follow_up_count"] = 0

        # 判断是否推进阶段
        if extracted.get("phase_ready_to_advance"):
            self.advance_phase()

    def advance_phase(self) -> str | None:
        """推进到下一阶段，返回新阶段名；已是最后阶段返回 None"""
        from app.agents.interview_prompts import INTERVIEW_PHASES

        current = self.session_state["current_phase"]
        phase_config = INTERVIEW_PHASES.get(current, {})
        next_phase = phase_config.get("next")

        if next_phase:
            self.session_state["current_phase"] = next_phase
            self.session_state["round_count"] = 0
            self.session_state["follow_up_count"] = 0
        return next_phase

    def get_context(self) -> dict:
        """返回注入 system prompt 的状态上下文"""
        scores = self.session_state["answer_scores"]
        score_trend = scores[-5:] if scores else []
        asked = [q["topic"] for q in self.session_state["asked_questions"]]

        return {
            "current_phase": self.session_state["current_phase"],
            "difficulty_level": self.session_state["difficulty_level"],
            "asked_questions": ", ".join(asked) if asked else "（尚未提问）",
            "weak_points": ", ".join(self.session_state["weak_points"]) if self.session_state["weak_points"] else "（暂无）",
            "score_trend": str(score_trend) if score_trend else "（暂无）",
            "remaining_rounds": self._remaining_rounds(),
            "follow_up_count": self.session_state["follow_up_count"],
            "time_status": self.time_status(),
            "is_time_up": self.is_time_up(),
        }

    def _remaining_rounds(self) -> int:
        """计算当前阶段剩余轮次"""
        from app.agents.interview_prompts import INTERVIEW_PHASES

        phase = self.session_state["current_phase"]
        max_rounds = INTERVIEW_PHASES.get(phase, {}).get("max_rounds", 3)
        used = self.session_state["round_count"]
        return max(0, max_rounds - used)

    def phase_description(self) -> str:
        """获取当前阶段描述"""
        from app.agents.interview_prompts import INTERVIEW_PHASES

        phase = self.session_state["current_phase"]
        return INTERVIEW_PHASES.get(phase, {}).get("description", "技术面试")

    def to_dict(self) -> dict:
        """序列化为字典（用于持久化）"""
        return {
            "conversation_window": self.conversation_window,
            "session_state": self.session_state,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "InterviewSessionMemory":
        """从字典恢复"""
        memory = cls()
        memory.conversation_window = data.get("conversation_window", [])
        memory.session_state = data.get("session_state", memory.session_state)
        return memory


# ── 长期用户面试画像（纯数据类，对应 ORM 模型） ─────────────────

@dataclass
class UserInterviewProfileData:
    """用户跨面试的长期画像（内存中的数据表示）"""

    user_id: int
    total_interviews: int = 0
    avg_score: float = 0.0
    strong_topics: list[str] = field(default_factory=list)
    weak_topics: list[str] = field(default_factory=list)
    history_summary: str = ""
    last_interview_at: datetime | None = None

    def format_for_prompt(self) -> str:
        """格式化为可注入 prompt 的文本"""
        if self.total_interviews == 0:
            return "（首次面试，无历史画像）"

        parts = [
            f"历史面试次数：{self.total_interviews}",
            f"平均得分：{self.avg_score:.1f}",
        ]
        if self.strong_topics:
            parts.append(f"优势领域：{', '.join(self.strong_topics)}")
        if self.weak_topics:
            parts.append(f"薄弱领域：{', '.join(self.weak_topics)}")
        if self.history_summary:
            parts.append(f"历史概括：{self.history_summary}")
        return "\n".join(parts)

    def update_from_interview(
        self,
        score: int,
        weak_points: list[str],
        strong_points: list[str],
        summary: str,
    ) -> None:
        """根据一次面试结果更新画像"""
        from datetime import datetime

        # 更新统计
        self.total_interviews += 1
        old_total = self.total_interviews - 1
        old_avg = self.avg_score
        self.avg_score = (old_avg * old_total + score) / self.total_interviews
        self.last_interview_at = datetime.now()

        # 更新薄弱点（合并去重）
        for wp in weak_points:
            if wp not in self.weak_topics:
                self.weak_topics.append(wp)

        # 更新强项
        for sp in strong_points:
            if sp not in self.strong_topics:
                self.strong_topics.append(sp)

        # 保持列表不过长
        self.strong_topics = self.strong_topics[-8:]
        self.weak_topics = self.weak_topics[-8:]

        # 更新概括（直接覆盖为最新总结）
        self.history_summary = summary[:500]
