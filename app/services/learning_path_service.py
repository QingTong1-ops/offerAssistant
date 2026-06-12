"""路径规划服务：主路径+备选路径生成、周任务拆分（AI 驱动）、资源推荐"""

import asyncio
import json
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.diagnosis import DiagnosisDetail, DiagnosisRecord
from app.models.learning_path import LearningPath, LearningResource, PathTask
from app.utils.llm import get_llm

logger = logging.getLogger(__name__)

# 替代方案的方向标签
ALTERNATIVE_CATEGORIES = ["降级求职", "考研深造", "考编/国企", "自由职业"]


class ServiceException(Exception):
    """业务异常，由路由层捕获转换为 ApiResponse"""

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message


class LearningPathService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ==================================================================
    # 路径生成（AI 驱动）
    # ==================================================================
    async def generate_path(
        self, user_id: int, diagnosis_id: int
    ) -> list[dict]:
        """基于诊断报告 AI 生成主路径 + 2~3 条备选方案（降级/考研/考编等）。

        每次生成新路径时，自动停用该用户已有的同类型路径（路径覆盖），
        避免重复累积。

        Returns:
            生成的路径列表，每个元素含 id/title/type/total_weeks/tasks
        """
        # 0. 停用该用户已有的主路径（路径覆盖）
        await self._deactivate_paths_by_type(user_id, "main")

        # 1. 拉取诊断报告
        result = await self.db.execute(
            select(DiagnosisRecord)
            .where(
                DiagnosisRecord.id == diagnosis_id,
                DiagnosisRecord.user_id == user_id,
            )
            .options(selectinload(DiagnosisRecord.details))
        )
        record = result.scalar_one_or_none()
        if not record:
            raise ServiceException(40401, "诊断报告不存在")

        # 2. 构建 AI 输入
        diagnosis_summary = self._build_diagnosis_summary(record)

        # 3. 调用 AI 生成路径
        ai_result = await self._ai_generate_paths(diagnosis_summary)

        # 4. 解析 AI 结果并持久化（AI 返回空则降级）
        if not ai_result or not ai_result.get("main_path"):
            ai_result = self._fallback_paths()

        paths = []
        main_path_data = ai_result.get("main_path")
        if main_path_data:
            path = await self._save_path(
                user_id=user_id,
                diagnosis_id=diagnosis_id,
                path_type="main",
                title=main_path_data.get("title", "主路径"),
                description=main_path_data.get("description", ""),
                total_weeks=main_path_data.get("total_weeks", 4),
                tasks=main_path_data.get("weeks", []),
            )
            paths.append(self._path_to_dict(path))

        # 停用该用户已有的备选路径（路径覆盖）
        await self._deactivate_paths_by_type(user_id, "alternative")

        for i, alt in enumerate(ai_result.get("alternative_paths", [])[:3]):
            if not alt:
                continue
            path = await self._save_path(
                user_id=user_id,
                diagnosis_id=diagnosis_id,
                path_type="alternative",
                title=alt.get("title", f"备选路径{i+1}"),
                description=alt.get("description", ""),
                total_weeks=alt.get("total_weeks", 4),
                tasks=alt.get("weeks", []),
            )
            paths.append(self._path_to_dict(path))

        if not paths:
            raise ServiceException(50000, "AI 路径生成失败，请稍后重试")

        return paths

    async def _save_path(
        self,
        user_id: int,
        diagnosis_id: int,
        path_type: str,
        title: str,
        description: str,
        total_weeks: int,
        tasks: list,
    ) -> LearningPath:
        """持久化一条路径及其周任务"""
        path = LearningPath(
            user_id=user_id,
            diagnosis_id=diagnosis_id,
            path_type=path_type,
            title=title,
            description=description,
            total_weeks=total_weeks,
        )
        self.db.add(path)
        await self.db.flush()  # 获取 path.id

        for week_data in tasks:
            week_num = week_data.get("week", 1)
            task_items = week_data.get("tasks", [])
            for order, task_item in enumerate(task_items, start=1):
                task = PathTask(
                    path_id=path.id,
                    week_number=week_num,
                    order_in_week=order,
                    title=task_item.get("title", ""),
                    description=task_item.get("description", ""),
                )
                self.db.add(task)

        await self.db.commit()
        await self.db.refresh(path)

        # 重新加载带 tasks 的 path
        return await self._load_path_with_tasks(path.id)

    async def _load_path_with_tasks(self, path_id: int) -> LearningPath:
        result = await self.db.execute(
            select(LearningPath)
            .where(LearningPath.id == path_id)
            .options(selectinload(LearningPath.tasks))
        )
        return result.scalar_one_or_none()

    def _build_diagnosis_summary(self, record: DiagnosisRecord) -> str:
        """将诊断报告转换为 AI 可读的摘要"""
        lines = [
            f"## 诊断报告 #{record.id}",
            f"- 目标岗位: {record.target_position}",
            f"- 目标企业梯度: {record.target_company_tier}",
            f"- 综合匹配度: {record.overall_score}%",
            f"- 关键缺口数: {record.gap_count_critical}",
            f"- 中等缺口数: {record.gap_count_moderate}",
            f"- 建议冲刺周数: {record.suggested_weeks or '未评估'}",
            "",
            "### 各维度差距详情",
        ]

        for d in record.details:
            changable = "可改变" if d.is_changable else "不可改变"
            lines.append(
                f"- {d.dimension}/{d.sub_dimension}: "
                f"自评{d.user_score}分 → 目标{d.target_score}分 "
                f"(差距{d.gap}分, {changable})"
            )

        # 尝试提取 AI 报告中的整体总结
        if record.report_json:
            try:
                report_data = json.loads(record.report_json)
                if report_data.get("overall_summary"):
                    lines.append(f"\n### AI 总结\n{report_data['overall_summary']}")
                if report_data.get("improvement_plan"):
                    lines.append("\n### AI 改进建议")
                    for item in report_data["improvement_plan"]:
                        lines.append(
                            f"- [{item.get('priority', 'medium')}] "
                            f"{item.get('dimension', '')}: {item.get('suggestion', '')}"
                        )
            except json.JSONDecodeError:
                pass

        return "\n".join(lines)

    async def _ai_generate_paths(self, diagnosis_summary: str) -> dict:
        """调用 AI 生成主路径和备选路径"""
        prompt = f"""你是一位资深的互联网行业求职规划师，请根据以下诊断报告，生成详细的求职学习路径规划。

{diagnosis_summary}

## 任务要求

请以 JSON 格式返回（只返回 JSON，不要包含其他文字）：

```json
{{
  "main_path": {{
    "title": "<有吸引力的路径标题，如'冲刺字节跳动后端开发14周路径'>",
    "description": "<200字以内的路径整体说明>",
    "total_weeks": <总周数，整数，根据建议冲刺周数调整>,
    "weeks": [
      {{
        "week": 1,
        "title": "<本周主题>",
        "tasks": [
          {{"title": "<具体任务1>", "description": "<详细说明>"}},
          {{"title": "<具体任务2>", "description": "<详细说明>"}}
        ]
      }}
    ]
  }},
  "alternative_paths": [
    {{
      "title": "<备选路径标题，如'转投中厂/独角兽降级策略'>",
      "description": "<200字以内说明>",
      "total_weeks": <周数>,
      "weeks": [...]
    }}
  ]
}}
```

## 生成规则

1. **主路径**：针对用户目标岗位和企业梯度，制定从当前水平到满足门槛的完整学习计划。优先覆盖"可改变"的短板维度。
2. **备选路径1**：降级策略——建议降低企业梯度（大厂→中厂，中厂→小厂），调整岗位方向或行业。
3. **备选路径2**：深造/其他路径——考研提升学历、考编/国企、或自由职业/创业方向。
4. 每周任务数量 3-5 个，具体可操作（如"完成LeetCode Hot 100中第1-20题"而非"多刷题"）。
5. total_weeks 至少 2 周，最多不超过 24 周。
6. 主路径和备选路径的 weeks 数组都要完整，不能为空。"""

        try:
            result = await asyncio.to_thread(self._invoke_llm, prompt)
            return result
        except Exception as e:
            logger.error(f"AI 路径生成失败: {e}")
            # 降级：返回基础路径
            return self._fallback_paths()

    def _invoke_llm(self, prompt: str) -> dict:
        """同步调用 LLM"""
        llm = get_llm(streaming=False)
        # 路径生成/创意规划类使用 temperature=1.0
        llm.temperature = 1.0
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        return self._parse_ai_response(content)

    def _parse_ai_response(self, content: str) -> dict:
        """从 AI 回复中提取 JSON"""
        json_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", content)
        if json_match:
            json_str = json_match.group(1)
        else:
            json_match = re.search(r"\{[\s\S]*\}", content)
            if json_match:
                json_str = json_match.group(0)
            else:
                json_str = content

        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            logger.warning(f"AI 响应 JSON 解析失败: {e}, 原始内容: {content[:500]}")
            return {}

    def _fallback_paths(self) -> dict:
        """AI 调用失败时的降级路径"""
        return {
            "main_path": {
                "title": "求职冲刺标准路径",
                "description": "基于诊断报告的标准提升计划，请根据自身情况调整节奏。",
                "total_weeks": 4,
                "weeks": [
                    {
                        "week": 1,
                        "title": "技能短板补齐",
                        "tasks": [
                            {"title": "识别并确认核心短板维度", "description": "根据诊断报告中的差距>2分的维度，列出需要优先补强的技能清单"},
                            {"title": "制定每日学习计划", "description": "每天至少投入2小时专项学习，分配时间给各短板维度"},
                            {"title": "完成基础知识复习", "description": "针对计算机基础和编程能力维度，系统回顾核心知识点"},
                        ],
                    },
                    {
                        "week": 2,
                        "title": "项目经验强化",
                        "tasks": [
                            {"title": "启动一个实战项目", "description": "选择一个与目标岗位相关的开源项目或自建项目"},
                            {"title": "深入学习框架/工具", "description": "掌握目标岗位技术栈中的2-3个核心框架"},
                            {"title": "阅读技术文章/源码", "description": "每周至少精读3篇高质量技术文章"},
                        ],
                    },
                    {
                        "week": 3,
                        "title": "面试模拟训练",
                        "tasks": [
                            {"title": "刷算法题", "description": "目标完成30-50道LeetCode中等难度题"},
                            {"title": "模拟面试练习", "description": "找朋友或使用AI模拟面试进行2-3次练习"},
                            {"title": "整理常见面试题", "description": "收集目标岗位的高频面试题并准备答案"},
                        ],
                    },
                    {
                        "week": 4,
                        "title": "简历优化与投递",
                        "tasks": [
                            {"title": "优化简历", "description": "根据STAR法则重写项目经历，突出技术亮点"},
                            {"title": "批量投递简历", "description": "在BOSS直聘、拉勾、猎聘等平台投递10-20家目标公司"},
                            {"title": "复盘与调整", "description": "根据面试反馈调整学习和投递策略"},
                        ],
                    },
                ],
            },
            "alternative_paths": [
                {
                    "title": "降级策略：扩展求职范围",
                    "description": "适当降低企业梯度要求，扩大求职覆盖面，先拿offer再择业。",
                    "total_weeks": 2,
                    "weeks": [
                        {
                            "week": 1,
                            "title": "调整求职方向",
                            "tasks": [
                                {"title": "梳理可接受的企业范围", "description": "列出中厂、小厂、独角兽中符合方向的公司清单"},
                                {"title": "调整简历定位", "description": "针对不同梯度的企业准备差异化简历"},
                            ],
                        },
                        {
                            "week": 2,
                            "title": "广撒网投递",
                            "tasks": [
                                {"title": "多渠道投递", "description": "同时使用多个招聘平台投递，目标30+家"},
                                {"title": "准备通用面试话术", "description": "练习自我介绍、项目介绍等通用面试环节"},
                            ],
                        },
                    ],
                },
                {
                    "title": "深造路径：考研/考公/考编",
                    "description": "如果当前竞争力差距较大，可以考虑通过深造或转赛道提升长期竞争力。",
                    "total_weeks": 4,
                    "weeks": [
                        {
                            "week": 1,
                            "title": "调研与决策",
                            "tasks": [
                                {"title": "评估深造可行性", "description": "了解目标院校/公务员岗位的报考条件和时间线"},
                                {"title": "对比投入产出比", "description": "计算深造的时间成本和经济成本，与当前求职对比"},
                            ],
                        },
                        {
                            "week": 2,
                            "title": "制定备考计划",
                            "tasks": [
                                {"title": "收集备考资料", "description": "购买或收集相关的考试教材、网课资源"},
                                {"title": "制定每日学习表", "description": "按科目分配时间，保证每天4-6小时有效学习"},
                            ],
                        },
                        {
                            "week": 3,
                            "title": "系统复习阶段一",
                            "tasks": [
                                {"title": "公共科目复习", "description": "行测/政治/英语等公共科目系统过一遍"},
                                {"title": "每周模拟测试", "description": "完成1-2次模拟考试，查漏补缺"},
                            ],
                        },
                        {
                            "week": 4,
                            "title": "系统复习阶段二",
                            "tasks": [
                                {"title": "专业科目复习", "description": "计算机专业课重点复习数据结构、操作系统、网络"},
                                {"title": "做真题2-3套", "description": "限时完成近年真题，分析错题规律"},
                            ],
                        },
                    ],
                },
            ],
        }

    # ==================================================================
    # 路径列表
    # ==================================================================
    async def list_paths(self, user_id: int) -> list[dict]:
        """获取用户所有路径列表"""
        result = await self.db.execute(
            select(LearningPath)
            .where(
                LearningPath.user_id == user_id,
                LearningPath.is_active == True,
            )
            .options(selectinload(LearningPath.tasks), selectinload(LearningPath.diagnosis))
            .order_by(LearningPath.created_at.desc())
        )
        paths = result.scalars().all()
        return [self._path_to_dict(p) for p in paths]

    # ==================================================================
    # 路径详情
    # ==================================================================
    async def get_path(self, user_id: int, path_id: int) -> dict | None:
        """获取单条路径详情（含周任务）"""
        result = await self.db.execute(
            select(LearningPath)
            .where(
                LearningPath.id == path_id,
                LearningPath.user_id == user_id,
                LearningPath.is_active == True,
            )
            .options(selectinload(LearningPath.tasks), selectinload(LearningPath.diagnosis))
        )
        path = result.scalar_one_or_none()
        if not path:
            return None
        return self._path_to_dict(path)

    # ==================================================================
    # 任务完成标记
    # ==================================================================
    async def complete_task(
        self, user_id: int, path_id: int, task_id: int
    ) -> bool:
        """标记路径中的某个任务为已完成"""
        # 校验路径归属
        path_result = await self.db.execute(
            select(LearningPath).where(
                LearningPath.id == path_id,
                LearningPath.user_id == user_id,
                LearningPath.is_active == True,
            )
        )
        if not path_result.scalar_one_or_none():
            return False

        # 查找并标记任务
        task_result = await self.db.execute(
            select(PathTask).where(
                PathTask.id == task_id,
                PathTask.path_id == path_id,
            )
        )
        task = task_result.scalar_one_or_none()
        if not task:
            return False

        task.is_completed = True
        await self.db.commit()
        return True

    # ==================================================================
    # 路径删除（软删除）
    # ==================================================================
    async def delete_path(self, user_id: int, path_id: int) -> bool:
        """软删除指定路径（设置 is_active=False），仅允许操作自己的路径"""
        result = await self.db.execute(
            select(LearningPath).where(
                LearningPath.id == path_id,
                LearningPath.user_id == user_id,
                LearningPath.is_active == True,
            )
        )
        path = result.scalar_one_or_none()
        if not path:
            return False

        path.is_active = False
        await self.db.commit()
        return True

    async def _deactivate_paths_by_type(self, user_id: int, path_type: str) -> None:
        """停用指定用户某类型的所有活跃路径（用于路径覆盖）"""
        result = await self.db.execute(
            select(LearningPath).where(
                LearningPath.user_id == user_id,
                LearningPath.path_type == path_type,
                LearningPath.is_active == True,
            )
        )
        old_paths = result.scalars().all()
        for p in old_paths:
            p.is_active = False
        if old_paths:
            await self.db.commit()

    # ==================================================================
    # 学习资源
    # ==================================================================
    async def list_resources(
        self,
        direction: str | None = None,
        topic: str | None = None,
    ) -> list[dict]:
        """查询学习资源列表，支持按方向/主题筛选"""
        stmt = select(LearningResource).where(LearningResource.is_active == True)
        if direction:
            stmt = stmt.where(LearningResource.direction == direction)
        if topic:
            stmt = stmt.where(LearningResource.topic == topic)
        stmt = stmt.order_by(LearningResource.id.desc())
        result = await self.db.execute(stmt)
        resources = result.scalars().all()
        return [
            {
                "id": r.id,
                "direction": r.direction,
                "topic": r.topic,
                "title": r.title,
                "url": r.url,
                "resource_type": r.resource_type,
                "cost": r.cost,
                "difficulty": r.difficulty,
            }
            for r in resources
        ]

    async def recommend_resources(self, user_id: int) -> list[dict]:
        """基于用户的最新诊断报告，AI 个性化推荐学习资源"""
        # 拉取最新诊断报告
        result = await self.db.execute(
            select(DiagnosisRecord)
            .where(DiagnosisRecord.user_id == user_id)
            .options(selectinload(DiagnosisRecord.details))
            .order_by(DiagnosisRecord.created_at.desc())
            .limit(1)
        )
        record = result.scalar_one_or_none()
        if not record:
            return []

        # 获取所有可用资源
        all_resources = await self._get_all_resources()

        if not all_resources:
            return []

        # 提取薄弱维度
        weak_dimensions = []
        for d in record.details:
            if d.gap >= 2 and d.is_changable:
                weak_dimensions.append({
                    "dimension": d.dimension,
                    "sub_dimension": d.sub_dimension,
                    "gap": d.gap,
                })

        if not weak_dimensions:
            return []

        # 调用 AI 推荐
        prompt = self._build_recommend_prompt(
            record.target_position,
            record.target_company_tier,
            weak_dimensions,
            all_resources,
        )

        try:
            ai_result = await asyncio.to_thread(self._invoke_llm_recommend, prompt)
            recommended_ids = ai_result.get("recommended_resource_ids", [])
            recommended = [
                r for r in all_resources if r["id"] in recommended_ids
            ]
            return recommended[:10]  # 最多返回 10 条
        except Exception as e:
            logger.error(f"AI 资源推荐失败: {e}")
            # 降级：返回与薄弱维度相关的资源
            return self._fallback_recommend(all_resources, weak_dimensions)[:10]

    async def _get_all_resources(self) -> list[dict]:
        """获取所有活跃的学习资源"""
        result = await self.db.execute(
            select(LearningResource).where(LearningResource.is_active == True)
        )
        resources = result.scalars().all()
        return [
            {
                "id": r.id,
                "direction": r.direction,
                "topic": r.topic,
                "title": r.title,
                "url": r.url,
                "resource_type": r.resource_type,
                "cost": r.cost,
                "difficulty": r.difficulty,
            }
            for r in resources
        ]

    def _build_recommend_prompt(
        self,
        target_position: str,
        target_company_tier: str,
        weak_dimensions: list,
        all_resources: list,
    ) -> str:
        """构建资源推荐 AI 提示词"""
        weak_desc = "\n".join(
            f"- {w['dimension']}/{w['sub_dimension']} (差距{w['gap']}分)"
            for w in weak_dimensions
        )

        resources_desc = "\n".join(
            f"ID={r['id']}: [{r['resource_type']}][{r['direction']}][{r['topic']}] "
            f"{r['title']} — {r['difficulty'] or '不限'} {r['cost']}"
            for r in all_resources
        )

        return f"""你是求职规划顾问，请根据用户的学习薄弱点，从可用资源库中推荐最合适的学习资源。

## 用户目标
- 岗位: {target_position}
- 企业梯度: {target_company_tier}

## 薄弱维度
{weak_desc}

## 可用资源库
{resources_desc}

## 任务
请以 JSON 格式返回推荐结果（只返回 JSON）：

```json
{{
  "recommended_resource_ids": [<资源ID列表，按推荐优先级排序，最多10个>],
  "reason": "<简要推荐理由，100字以内>"
}}
```

要求：
1. 优先推荐与薄弱维度直接相关的资源
2. 考虑资源难度与用户当前水平的匹配
3. 免费资源优先于付费资源"""

    def _invoke_llm_recommend(self, prompt: str) -> dict:
        """同步调用 LLM 做资源推荐"""
        llm = get_llm(streaming=False)
        llm.temperature = 0.3  # 推荐类用较低温度
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        return self._parse_ai_response(content)

    def _fallback_recommend(
        self, all_resources: list[dict], weak_dimensions: list[dict]
    ) -> list[dict]:
        """降级推荐：基于关键词匹配"""
        weak_keywords = set()
        for w in weak_dimensions:
            weak_keywords.add(w["dimension"].lower())
            weak_keywords.add(w["sub_dimension"].lower() if w["sub_dimension"] else "")

        scored = []
        for r in all_resources:
            score = 0
            text = f"{r['direction']} {r['topic']} {r['title']}".lower()
            for kw in weak_keywords:
                if kw and kw in text:
                    score += 1
            # 免费资源加权
            if r["cost"] == "免费":
                score += 0.5
            if score > 0:
                scored.append((score, r))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [r for _, r in scored]

    # ==================================================================
    # 辅助方法
    # ==================================================================
    @staticmethod
    def _path_to_dict(path: LearningPath) -> dict:
        """将 ORM 对象转为前端响应字典"""
        return {
            "id": path.id,
            "path_type": path.path_type,
            "title": path.title,
            "description": path.description,
            "total_weeks": path.total_weeks,
            "target_position": path.diagnosis.target_position if path.diagnosis_id else None,
            "tasks": [
                {
                    "id": t.id,
                    "week_number": t.week_number,
                    "order_in_week": t.order_in_week,
                    "title": t.title,
                    "description": t.description,
                    "is_completed": t.is_completed,
                }
                for t in (path.tasks or [])
            ],
        }
