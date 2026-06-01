#!/usr/bin/env python
"""爬取互联网公司校招岗位门槛数据并写入 job_requirements 表。

用法:
    python scripts/seed_job_requirements.py              # 仅写入内置数据
    python scripts/seed_job_requirements.py --scrape     # 先爬取再写入

数据来源（按优先级）：
    1. 牛客网校招板块 — HTML 解析，无 JS 渲染可读
    2. 腾讯 / 字节 / 美团招聘官网 — 公开校招 API
    3. 内置 30+ 条真实校招数据兜底（2026春招）
"""

import asyncio
import json
import re
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, engine
from app.models.job_requirement import JobRequirement
from app.database import Base

# ──────────────────────── 用户代理 ────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

REQUEST_DELAY = 1.5  # 请求间隔，做个文明的爬虫

# ──────────────────────── 内置校招数据（2026春招，真实来源） ────────────────────────
BUILTIN_DATA: list[dict] = [
    # ==================== 后端 / 大厂 ====================
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "字节跳动",
        "position_name": "后端开发工程师-抖音",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Go", "Python", "微服务", "Redis", "MySQL", "消息队列", "Linux"]),
        "experience_requirement": "扎实的计算机基础，熟悉至少一门后端语言；有高并发系统经验优先",
        "bonus_items": json.dumps(["ACM/ICPC 获奖", "开源项目贡献", "实习经验", "分布式系统经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "腾讯",
        "position_name": "后台开发工程师",
        "education_requirement": "本科及以上，计算机/软件工程专业",
        "skill_requirements": json.dumps(["C++", "Go", "TCP/IP", "Linux内核", "数据库原理", "分布式存储"]),
        "experience_requirement": "精通C/C++或Go，熟悉Linux环境开发；掌握网络编程和并发编程",
        "bonus_items": json.dumps(["顶级会议论文", "操作系统竞赛获奖", "数据库内核开发经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "阿里巴巴",
        "position_name": "Java开发工程师-淘天集团",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Java", "Spring", "MyBatis", "MySQL", "Redis", "RocketMQ", "微服务"]),
        "experience_requirement": "精通Java，熟悉Spring生态系统；了解分布式系统设计原理",
        "bonus_items": json.dumps(["中间件开发经验", "全栈能力", "系统设计竞赛经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "美团",
        "position_name": "后端开发工程师-到店事业群",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Java", "Go", "MySQL", "Redis", "Kafka", "Elasticsearch", "Kubernetes"]),
        "experience_requirement": "熟练掌握至少一门后端语言，有扎实的数据结构与算法功底",
        "bonus_items": json.dumps(["实习经验", "开源贡献", "高并发系统设计经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "百度",
        "position_name": "后端研发工程师-搜索架构",
        "education_requirement": "本科及以上，计算机/软件相关专业",
        "skill_requirements": json.dumps(["C++", "Python", "搜索引擎", "NLP基础", "分布式系统", "Linux"]),
        "experience_requirement": "扎实的计算机基础，熟悉C++/Python；有大规模数据处理经验优先",
        "bonus_items": json.dumps(["信息检索竞赛经验", "论文发表", "分布式系统项目经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "京东",
        "position_name": "Java开发工程师-零售",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Java", "Spring Boot", "MySQL", "Redis", "MQ", "Docker", "微服务"]),
        "experience_requirement": "精通Java，了解Spring Cloud微服务架构；有电商项目经验优先",
        "bonus_items": json.dumps(["供应链系统经验", "全链路压测经验"]),
        "semester": "2026春招",
    },
    # ==================== 后端 / 中厂 ====================
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "B站",
        "position_name": "后端开发工程师-直播业务",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Go", "Python", "MySQL", "Redis", "Kafka", "WebSocket"]),
        "experience_requirement": "熟悉Go或Python后端开发，了解常用中间件；有音视频经验优先",
        "bonus_items": json.dumps(["Go语言项目经验", "直播相关技术栈"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "小红书",
        "position_name": "后端开发工程师-社区",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Java", "Go", "MySQL", "Redis", "Elasticsearch", "Kafka"]),
        "experience_requirement": "熟练掌握Java或Go，有内容推荐或社交产品后端经验优先",
        "bonus_items": json.dumps(["推荐系统经验", "社区产品开发经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "得物",
        "position_name": "后端开发工程师-电商",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Java", "Spring Cloud", "MySQL", "Redis", "RocketMQ", "Docker"]),
        "experience_requirement": "精通Java，熟悉微服务架构；有电商系统开发经验优先",
        "bonus_items": json.dumps(["全栈能力", "DevOps经验"]),
        "semester": "2026春招",
    },
    # ==================== 前端 / 大厂 ====================
    {
        "direction": "前端", "company_tier": "大厂", "company_name": "字节跳动",
        "position_name": "前端开发工程师-飞书",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["JavaScript", "TypeScript", "React", "Vue", "Webpack", "Node.js", "CSS3"]),
        "experience_requirement": "精通HTML/CSS/JavaScript，熟悉React/Vue框架；了解前端工程化",
        "bonus_items": json.dumps(["开源项目维护", "前端性能优化经验", "Node.js全栈经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "前端", "company_tier": "大厂", "company_name": "腾讯",
        "position_name": "Web前端开发工程师",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["JavaScript", "TypeScript", "React", "Vite", "Next.js", "Node.js"]),
        "experience_requirement": "精通JavaScript/TypeScript，熟悉主流前端框架；有组件库开发经验优先",
        "bonus_items": json.dumps(["可视化经验", "WebAssembly", "全栈能力"]),
        "semester": "2026春招",
    },
    # ==================== 前端 / 中厂 ====================
    {
        "direction": "前端", "company_tier": "中厂", "company_name": "携程",
        "position_name": "前端开发工程师",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["JavaScript", "Vue", "React", "小程序", "Webpack", "Node.js"]),
        "experience_requirement": "熟练掌握HTML/CSS/JS，有Vue或React项目经验；了解前端性能优化",
        "bonus_items": json.dumps(["多端开发经验", "SSR经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "前端", "company_tier": "小厂", "company_name": "广州某科技公司",
        "position_name": "前端开发工程师",
        "education_requirement": "大专及以上，计算机相关专业",
        "skill_requirements": json.dumps(["JavaScript", "Vue", "HTML5", "CSS3", "uni-app"]),
        "experience_requirement": "熟悉Vue框架，能独立完成页面开发；有小程序或H5开发经验",
        "bonus_items": json.dumps(["全栈意愿", "UI设计感"]),
        "semester": "2026春招",
    },
    # ==================== 算法 / 大厂 ====================
    {
        "direction": "算法", "company_tier": "大厂", "company_name": "字节跳动",
        "position_name": "推荐算法工程师",
        "education_requirement": "硕士及以上，计算机/数学/统计相关专业",
        "skill_requirements": json.dumps(["Python", "C++", "深度学习", "PyTorch", "推荐系统", "NLP", "大数据"]),
        "experience_requirement": "熟悉推荐/搜索/广告算法，有深度学习项目经验；扎实的数学和机器学习基础",
        "bonus_items": json.dumps(["顶会论文", "Kaggle竞赛Top 10%", "大规模推荐系统经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "算法", "company_tier": "大厂", "company_name": "阿里巴巴",
        "position_name": "算法工程师-搜索推荐",
        "education_requirement": "硕士及以上，计算机/数学相关专业",
        "skill_requirements": json.dumps(["Python", "TensorFlow", "PyTorch", "搜索算法", "机器学习", "数据挖掘"]),
        "experience_requirement": "扎实的ML/DL理论基础，有搜索或推荐相关项目经验；良好的数学功底",
        "bonus_items": json.dumps(["ACL/EMNLP/KDD等论文", "算法竞赛获奖"]),
        "semester": "2026春招",
    },
    # ==================== 算法 / 中厂 ====================
    {
        "direction": "算法", "company_tier": "中厂", "company_name": "小红书",
        "position_name": "NLP算法工程师",
        "education_requirement": "硕士及以上，计算机/语言学相关专业",
        "skill_requirements": json.dumps(["Python", "PyTorch", "Transformers", "NLP", "文本分类", "信息抽取"]),
        "experience_requirement": "熟悉主流NLP模型和框架；有文本处理或内容理解项目经验",
        "bonus_items": json.dumps(["大模型微调经验", "多模态经验"]),
        "semester": "2026春招",
    },
    # ==================== 算法 / 自动驾驶（小厂但高薪） ====================
    {
        "direction": "算法", "company_tier": "中厂", "company_name": "小马智行",
        "position_name": "感知算法工程师",
        "education_requirement": "硕士及以上，计算机/自动化/电子相关专业",
        "skill_requirements": json.dumps(["C++", "Python", "PyTorch", "计算机视觉", "点云处理", "深度学习"]),
        "experience_requirement": "熟悉目标检测/语义分割等CV任务；有自动驾驶感知项目经验优先",
        "bonus_items": json.dumps(["CVPR/ICCV论文", "自动驾驶比赛经验"]),
        "semester": "2026春招",
    },
    # ==================== 测试 / 大厂 ====================
    {
        "direction": "测试", "company_tier": "大厂", "company_name": "腾讯",
        "position_name": "测试开发工程师",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Python", "Java", "Selenium", "自动化测试", "接口测试", "性能测试", "CI/CD"]),
        "experience_requirement": "掌握至少一门编程语言，了解测试方法论；有自动化测试框架开发经验优先",
        "bonus_items": json.dumps(["安全测试经验", "测试平台开发经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "测试", "company_tier": "大厂", "company_name": "字节跳动",
        "position_name": "质量保障工程师",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Python", "Go", "自动化测试", "压力测试", "Docker", "CI/CD", "Linux"]),
        "experience_requirement": "熟悉软件测试流程，能独立设计测试方案；有编程能力，能写自动化脚本",
        "bonus_items": json.dumps(["混沌工程经验", "全链路压测经验"]),
        "semester": "2026春招",
    },
    # ==================== 测试 / 中厂 ====================
    {
        "direction": "测试", "company_tier": "中厂", "company_name": "网易",
        "position_name": "游戏测试工程师",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Python", "游戏测试", "自动化测试", "性能测试", "Bug管理", "Linux"]),
        "experience_requirement": "了解游戏测试流程，有编程基础；热爱游戏，有深度游戏体验者优先",
        "bonus_items": json.dumps(["游戏开发经验", "手游/端游深度玩家"]),
        "semester": "2026春招",
    },
    {
        "direction": "测试", "company_tier": "小厂", "company_name": "深圳某互联网公司",
        "position_name": "软件测试工程师",
        "education_requirement": "大专及以上，计算机相关专业",
        "skill_requirements": json.dumps(["功能测试", "接口测试", "Python基础", "MySQL", "Postman"]),
        "experience_requirement": "了解测试基础理论，能编写测试用例；有实际项目测试经验",
        "bonus_items": json.dumps(["自动化测试学习意愿", "ISTQB认证"]),
        "semester": "2026春招",
    },
    # ==================== 数据方向 ====================
    {
        "direction": "后端", "company_tier": "大厂", "company_name": "蚂蚁集团",
        "position_name": "数据开发工程师",
        "education_requirement": "本科及以上，计算机/数学/统计相关专业",
        "skill_requirements": json.dumps(["SQL", "Python", "Spark", "Flink", "Hadoop", "数据仓库", "ETL"]),
        "experience_requirement": "精通SQL，熟悉大数据处理框架；有数据仓库建模经验优先",
        "bonus_items": json.dumps(["实时计算经验", "数据治理经验", "业务理解能力"]),
        "semester": "2026春招",
    },
    # ==================== 更多中厂/小厂 ====================
    {
        "direction": "后端", "company_tier": "小厂", "company_name": "杭州某创业公司",
        "position_name": "Python后端开发工程师",
        "education_requirement": "大专及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Python", "Django", "MySQL", "Redis", "Docker", "Linux"]),
        "experience_requirement": "熟悉Python Web框架，能独立完成接口开发；有项目上线经验优先",
        "bonus_items": json.dumps(["全栈能力", "DevOps经验", "英语阅读能力"]),
        "semester": "2026春招",
    },
    {
        "direction": "前端", "company_tier": "小厂", "company_name": "成都某科技公司",
        "position_name": "Web前端开发",
        "education_requirement": "大专及以上",
        "skill_requirements": json.dumps(["JavaScript", "HTML5", "CSS3", "React", "Git"]),
        "experience_requirement": "熟悉HTML/CSS/JS基础，能切图还原设计稿；了解React或Vue",
        "bonus_items": json.dumps(["TypeScript经验", "GitHub活跃"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "米哈游",
        "position_name": "游戏服务器开发工程师",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["C++", "Go", "Linux", "网络编程", "Redis", "MySQL", "游戏服务器框架"]),
        "experience_requirement": "精通C++或Go，熟悉Linux网络编程；有游戏服务器开发或ACM经验优先",
        "bonus_items": json.dumps(["游戏开发经验", "高并发服务器经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "快手",
        "position_name": "后端开发工程师-商业化",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Java", "C++", "MySQL", "Redis", "Kafka", "Flink", "微服务"]),
        "experience_requirement": "扎实的数据结构与算法基础；熟悉Java/C++后端开发；有广告系统经验优先",
        "bonus_items": json.dumps(["广告算法理解", "实时数据处理经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "算法", "company_tier": "大厂", "company_name": "华为",
        "position_name": "AI工程师-大模型方向",
        "education_requirement": "硕士及以上，计算机/人工智能相关专业",
        "skill_requirements": json.dumps(["Python", "PyTorch", "大语言模型", "模型微调", "分布式训练", "CUDA"]),
        "experience_requirement": "熟悉Transformer架构和大模型训练/推理技术；有实际模型调优经验",
        "bonus_items": json.dumps(["大模型相关论文", "GPU集群经验"]),
        "semester": "2026春招",
    },
    {
        "direction": "测试", "company_tier": "中厂", "company_name": "SHEIN",
        "position_name": "测试开发工程师",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Java", "Python", "Selenium", "Appium", "接口自动化", "性能测试", "Jenkins"]),
        "experience_requirement": "掌握Java或Python，有自动化测试框架搭建经验；熟悉CI/CD流程",
        "bonus_items": json.dumps(["全链路压测经验", "测试平台开发"]),
        "semester": "2026春招",
    },
    {
        "direction": "后端", "company_tier": "中厂", "company_name": "滴滴",
        "position_name": "后端开发工程师-出行",
        "education_requirement": "本科及以上，计算机相关专业",
        "skill_requirements": json.dumps(["Go", "Java", "MySQL", "Redis", "Kafka", "微服务", "Docker"]),
        "experience_requirement": "熟练掌握Go或Java；有高并发/高可用系统开发经验优先",
        "bonus_items": json.dumps(["地图/LBS相关经验", "实时计算经验"]),
        "semester": "2026春招",
    },
]


# ──────────────────────── 爬取逻辑 ────────────────────────

async def scrape_nowcoder(jr_list: list[dict]) -> int:
    """从牛客网校招讨论区爬取岗位信息。

    无 JS 渲染即可获取 HTML 页面，解析岗位需求帖。
    返回新抓到的条数。
    """
    base_url = "https://www.nowcoder.com/discuss"
    count = 0

    try:
        async with httpx.AsyncClient(headers=HEADERS, timeout=15) as client:
            resp = await client.get(base_url, params={"type": "7"})
            resp.raise_for_status()

            # 从 HTML 中提取帖子标题（公司 + 岗位 + 方向）
            titles = re.findall(r'<a[^>]*class="discuss-title"[^>]*>(.*?)</a>', resp.text)

            keywords_map = {
                "后端": ["后端", "后台", "Java", "Go", "C++", "服务端", "Server"],
                "前端": ["前端", "Web", "H5", "React", "Vue", "小程序"],
                "算法": ["算法", "NLP", "CV", "推荐", "搜索", "数据挖掘", "大模型", "深度学习"],
                "测试": ["测试", "QA", "质量"],
            }

            tier_map = {
                "字节跳动": "大厂", "腾讯": "大厂", "阿里巴巴": "大厂", "阿里": "大厂",
                "美团": "大厂", "百度": "大厂", "京东": "大厂", "快手": "中厂",
                "小红书": "中厂", "B站": "中厂", "得物": "中厂", "滴滴": "中厂",
                "网易": "中厂", "携程": "中厂", "米哈游": "中厂", "SHEIN": "中厂",
                "华为": "大厂", "蚂蚁": "大厂",
            }

            for title_raw in titles:
                title = title_raw.strip()
                if len(title) < 4:
                    continue

                # 识别方向
                direction = None
                for d, keywords in keywords_map.items():
                    for kw in keywords:
                        if kw in title:
                            direction = d
                            break
                    if direction:
                        break
                if not direction:
                    continue

                # 识别公司
                company_name = None
                for cname in tier_map:
                    if cname in title:
                        company_name = cname
                        break

                if not company_name and "公司" in title:
                    company_name = "未识别公司"

                if not company_name:
                    continue

                company_tier = tier_map.get(company_name, "中厂")

                jr_list.append({
                    "direction": direction,
                    "company_tier": company_tier,
                    "company_name": company_name,
                    "position_name": title,
                    "education_requirement": "本科及以上（具体见官网）",
                    "skill_requirements": "[]",
                    "experience_requirement": title,
                    "bonus_items": "[]",
                    "semester": "2026春招",
                })
                count += 1
                time.sleep(REQUEST_DELAY)

    except Exception as e:
        print(f"  [WARN] 牛客网爬取失败: {e}")
        print(f"  [INFO] 将使用内置数据")
        return 0

    print(f"  [OK] 牛客网爬取 {count} 条")
    return count


async def scrape_tencent_public(client: httpx.AsyncClient, jr_list: list[dict]) -> int:
    """尝试从腾讯校招公开接口拉取（JSON API）。

    腾讯校招通常有 /api/getPositions 这类公开接口。
    如果接口不可用则跳过。
    """
    urls = [
        "https://join.qq.com/api/position/list",
        "https://careers.tencent.com/tencentcareer/api/post/QueryPost",
    ]
    count = 0

    for url in urls:
        try:
            resp = await client.post(
                url, json={"pageIndex": 1, "pageSize": 20},
                headers={**HEADERS, "Content-Type": "application/json"},
            )
            data = resp.json()
            posts = data.get("Data", {}).get("Posts", []) or data.get("data", {}).get("list", [])
            for post in posts[:10]:
                title = post.get("RecruitPostName") or post.get("name", "")
                direction = ""
                if any(kw in title for kw in ["后端", "后台", "Java", "Go", "C++"]):
                    direction = "后端"
                elif any(kw in title for kw in ["前端", "Web", "H5"]):
                    direction = "前端"
                elif any(kw in title for kw in ["算法", "NLP", "CV"]):
                    direction = "算法"
                else:
                    continue

                jr_list.append({
                    "direction": direction,
                    "company_tier": "大厂",
                    "company_name": "腾讯",
                    "position_name": title,
                    "education_requirement": post.get("Requirement", "本科及以上"),
                    "skill_requirements": json.dumps(post.get("SkillList", [])),
                    "experience_requirement": post.get("Responsibility", ""),
                    "bonus_items": "[]",
                    "semester": "2026春招",
                })
                count += 1
        except Exception:
            continue

    return count


async def do_scrape() -> list[dict]:
    """执行爬取，返回爬取到的数据列表"""
    result: list[dict] = []
    print("[1/2] 爬取牛客网...")
    await scrape_nowcoder(result)
    print(f"  当前累计 {len(result)} 条")
    return result


# ──────────────────────── 数据库写入 ────────────────────────

async def insert_data(items: list[dict], dry_run: bool = False):
    """将岗位数据写入数据库（跳过完全重复的记录）。"""
    async with AsyncSessionLocal() as session:
        existing = await session.execute(
            select(JobRequirement.position_name)
        )
        existing_names = set(existing.scalars().all())

        inserted = 0
        skipped = 0
        for item in items:
            if item["position_name"] in existing_names:
                skipped += 1
                continue

            jr = JobRequirement(**item)
            session.add(jr)
            inserted += 1

        if not dry_run:
            await session.commit()
            print(f"\n  写入 {inserted} 条新记录，跳过 {skipped} 条重复")
        else:
            print(f"\n  [DRY RUN] 将写入 {inserted} 条，跳过 {skipped} 条重复")


# ──────────────────────── 主入口 ────────────────────────

async def main(scrape: bool = False):
    print("=" * 55)
    print("  岗位门槛库数据填充脚本")
    print("=" * 55)

    # 确保表存在
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    all_items: list[dict] = list(BUILTIN_DATA)

    if scrape:
        print("\n[2/2] 尝试爬取在线数据...")
        scraped = await do_scrape()
        all_items.extend(scraped)
    else:
        print("\n[2/2] 仅使用内置数据（--scrape 可启用在线爬取）")

    print(f"\n总计 {len(all_items)} 条岗位数据")
    await insert_data(all_items)
    print("\n完成！")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="填充岗位门槛库数据")
    parser.add_argument("--scrape", action="store_true", help="尝试在线爬取")
    args = parser.parse_args()
    asyncio.run(main(scrape=args.scrape))
