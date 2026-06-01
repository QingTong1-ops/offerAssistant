"""
内置种子数据：互联网公司典型岗位门槛信息。

当爬虫无法获取数据时，运行此脚本插入兜底数据。
运行方式：python scripts/seed_jobs.py
"""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.job_requirement import JobRequirement

SEMESTER = "2026春招"

# ============================================================
# 内置门槛数据（基于真实招聘 JD 整理）
# ============================================================
SEED_DATA = [
    # ── 后端 大厂 ──
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "字节跳动",
        "position_name": "后端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Go", "微服务", "Redis", "MySQL", "消息队列", "分布式系统"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["高并发", "分布式"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "阿里巴巴",
        "position_name": "Java开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring Boot", "MySQL", "微服务", "消息队列", "Redis"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["高并发", "分布式", "开源贡献"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "腾讯",
        "position_name": "Golang后端开发",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Go", "微服务", "Redis", "MySQL", "K8s", "Docker"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps(["分布式", "开源贡献"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "美团",
        "position_name": "Java后端开发",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring", "MySQL", "Redis", "消息队列", "微服务"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps(["高并发", "分布式"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "京东",
        "position_name": "后端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring Boot", "MySQL", "Redis", "Elasticsearch", "微服务"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["高并发"]),
        "semester": SEMESTER,
    },
    # ── 后端 中厂 ──
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "知乎",
        "position_name": "Golang开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Go", "Redis", "MySQL", "Kafka", "微服务"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "搜狐",
        "position_name": "Java开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring Boot", "MySQL", "Redis", "Nginx"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    # ── 后端 小厂 ──
    {
        "direction": "后端", "company_tier": "小厂", "company_name": "某创业公司",
        "position_name": "Python后端开发",
        "education_requirement": "大专及以上",
        "skill_requirements": json.dumps(["Python", "Django", "MySQL", "Redis"]),
        "experience_requirement": "应届生", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "小厂", "company_name": "某科技公司",
        "position_name": "Java开发",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring", "MySQL"]),
        "experience_requirement": "应届生", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    # ── 前端 ──
    {
        "direction": "前端", "company_tier": "大厂", "company_name": "字节跳动",
        "position_name": "前端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["React", "TypeScript", "Webpack", "Node.js", "微前端"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["开源贡献", "全栈"]),
        "semester": SEMESTER,
    },
    {
        "direction": "前端", "company_tier": "大厂", "company_name": "阿里巴巴",
        "position_name": "前端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["React", "TypeScript", "Node.js", "Vite", "微前端"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps(["开源贡献"]),
        "semester": SEMESTER,
    },
    {
        "direction": "前端", "company_tier": "大厂", "company_name": "腾讯",
        "position_name": "前端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Vue", "TypeScript", "Node.js", "Webpack", "小程序"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps(["全栈"]),
        "semester": SEMESTER,
    },
    {
        "direction": "前端", "company_tier": "中厂", "company_name": "小红书",
        "position_name": "前端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["React", "TypeScript", "小程序", "Node.js"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps(["全栈"]),
        "semester": SEMESTER,
    },
    {
        "direction": "前端", "company_tier": "中厂", "company_name": "知乎",
        "position_name": "Web前端开发",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["React", "TypeScript", "Next.js", "Webpack"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    {
        "direction": "前端", "company_tier": "小厂", "company_name": "某互联网公司",
        "position_name": "前端开发工程师",
        "education_requirement": "大专及以上",
        "skill_requirements": json.dumps(["Vue", "JavaScript", "CSS", "Element UI"]),
        "experience_requirement": "应届生", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    # ── 算法 ──
    {
        "direction": "算法", "company_tier": "大厂", "company_name": "百度",
        "position_name": "算法工程师",
        "education_requirement": "硕士及以上",
        "skill_requirements": json.dumps(["Python", "PyTorch", "TensorFlow", "深度学习", "NLP", "推荐系统"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["顶会论文", "ACM"]),
        "semester": SEMESTER,
    },
    {
        "direction": "算法", "company_tier": "大厂", "company_name": "字节跳动",
        "position_name": "推荐算法工程师",
        "education_requirement": "硕士及以上",
        "skill_requirements": json.dumps(["Python", "PyTorch", "推荐系统", "CTR预估", "特征工程", "Spark"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["顶会论文", "高并发"]),
        "semester": SEMESTER,
    },
    {
        "direction": "算法", "company_tier": "大厂", "company_name": "腾讯",
        "position_name": "NLP算法工程师",
        "education_requirement": "硕士及以上",
        "skill_requirements": json.dumps(["Python", "PyTorch", "NLP", "大语言模型", "Transformer", "预训练"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["顶会论文", "大模型"]),
        "semester": SEMESTER,
    },
    {
        "direction": "算法", "company_tier": "中厂", "company_name": "商汤科技",
        "position_name": "计算机视觉工程师",
        "education_requirement": "硕士及以上",
        "skill_requirements": json.dumps(["Python", "PyTorch", "OpenCV", "目标检测", "图像分割", "CNN"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps(["顶会论文"]),
        "semester": SEMESTER,
    },
    {
        "direction": "算法", "company_tier": "小厂", "company_name": "某AI初创公司",
        "position_name": "机器学习工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Python", "Scikit-learn", "XGBoost", "特征工程", "SQL"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    # ── 测试 ──
    {
        "direction": "测试", "company_tier": "大厂", "company_name": "华为",
        "position_name": "测试开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Python", "自动化测试", "Selenium", "性能测试", "Linux", "Shell"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    {
        "direction": "测试", "company_tier": "大厂", "company_name": "拼多多",
        "position_name": "软件测试工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["自动化测试", "Python", "JMeter", "CI/CD", "SQL"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    {
        "direction": "测试", "company_tier": "中厂", "company_name": "科大讯飞",
        "position_name": "测试工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Python", "自动化测试", "Selenium", "接口测试", "SQL"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    {
        "direction": "测试", "company_tier": "小厂", "company_name": "某软件公司",
        "position_name": "测试工程师",
        "education_requirement": "大专及以上",
        "skill_requirements": json.dumps(["功能测试", "接口测试", "SQL", "Postman"]),
        "experience_requirement": "应届生", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    # ── 更多大厂后端 ──
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "百度",
        "position_name": "C++后端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["C++", "Linux", "网络编程", "多线程", "Redis", "MySQL"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["高并发", "分布式"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "华为",
        "position_name": "后端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring Cloud", "MySQL", "Redis", "Kafka", "Docker"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["分布式", "高并发"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "拼多多",
        "position_name": "Java后端开发",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring Boot", "MySQL", "Redis", "消息队列", "微服务"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps(["高并发", "分布式"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "快手",
        "position_name": "后端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Go", "Python", "微服务", "MySQL", "Redis", "Kafka"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["高并发"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "小米",
        "position_name": "后端开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Go", "微服务", "MySQL", "Redis", "K8s"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps(["全栈"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "得物",
        "position_name": "Java开发工程师",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring Boot", "MySQL", "Redis", "Elasticsearch"]),
        "experience_requirement": "1-3年", "bonus_items": json.dumps([]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "携程",
        "position_name": "Java后端开发",
        "education_requirement": "本科及以上",
        "skill_requirements": json.dumps(["Java", "Spring", "MySQL", "Redis", "微服务", "Kafka"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["高并发"]),
        "semester": SEMESTER,
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "第四范式",
        "position_name": "后端开发工程师",
        "education_requirement": "硕士及以上",
        "skill_requirements": json.dumps(["Go", "Python", "K8s", "MLOps", "微服务", "PostgreSQL"]),
        "experience_requirement": "3-5年", "bonus_items": json.dumps(["AI", "机器学习"]),
        "semester": SEMESTER,
    },
]


async def main():
    inserted = 0
    skipped = 0
    async with AsyncSessionLocal() as db:
        for job in SEED_DATA:
            from sqlalchemy import select
            existing = await db.execute(
                select(JobRequirement).where(
                    JobRequirement.company_name == job["company_name"],
                    JobRequirement.position_name == job["position_name"],
                    JobRequirement.semester == job["semester"],
                )
            )
            if existing.scalar_one_or_none():
                skipped += 1
                continue
            db.add(JobRequirement(**job))
            inserted += 1

        await db.commit()

    by_tier = {"大厂": 0, "中厂": 0, "小厂": 0}
    for j in SEED_DATA:
        by_tier[j["company_tier"]] += 1
    print(f"种子数据: 大厂{by_tier['大厂']}条 | 中厂{by_tier['中厂']}条 | 小厂{by_tier['小厂']}条")
    print(f"插入 {inserted} 条，跳过 {skipped} 条（已存在）")


if __name__ == "__main__":
    asyncio.run(main())
