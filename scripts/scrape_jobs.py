"""
爬取招聘网站岗位门槛数据，插入 job_requirements 表。

数据来源：BOSS直聘搜索 API（JSON 接口）
运行方式：python scripts/scrape_jobs.py
"""

import asyncio
import json
import random
import sys
import time
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# 确保项目根目录在 sys.path 中
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.job_requirement import JobRequirement

# ============================================================
# 配置
# ============================================================
SEMESTER = "2026春招"
PAGE_SIZE = 30
MAX_PAGES_PER_KEYWORD = 3  # 每个关键词最多爬 3 页（90 条）
REQUEST_DELAY = (1.5, 3.0)  # 请求间隔（防止反爬）

# ============================================================
# 互联网公司梯度分级
# ============================================================
TIER_MAP = {
    # 大厂（一线/超一线）
    "大厂": {
        "阿里巴巴", "阿里云", "淘宝", "天猫", "蚂蚁集团", "蚂蚁金服",
        "腾讯", "微信", "QQ",
        "字节跳动", "抖音", "今日头条", "飞书",
        "百度", "京东", "京东科技", "京东物流",
        "美团", "大众点评",
        "拼多多", "快手", "小红书",
        "网易", "网易游戏", "网易有道",
        "滴滴", "滴滴出行",
        "小米", "OPPO", "vivo", "华为",
        "哔哩哔哩", "B站",
        "携程", "去哪儿",
        "SHEIN", "希音",
    },
    # 中厂
    "中厂": {
        "搜狐", "新浪", "微博",
        "360", "奇安信",
        "唯品会", "苏宁", "国美",
        "科大讯飞", "商汤科技", "旷视科技", "云从科技",
        "BOSS直聘", "猎聘", "前程无忧", "智联招聘",
        "知乎", "豆瓣",
        "虎牙", "斗鱼", "映客",
        "陌陌", "探探", "Soul",
        "得物", "识货",
        "Keep", "美图", "墨迹天气",
        "猿辅导", "作业帮", "好未来", "VIPKID", "高途",
        "满帮", "货拉拉", "G7",
        "第四范式", "依图科技", "地平线", "寒武纪",
        "MobTech", "极光", "个推",
        "微众银行", "网商银行",
        "莉莉丝", "米哈游", "叠纸", "鹰角", "库洛",
        "影石Insta360", "大疆",
        "中兴", "联想", "荣耀",
    },
}
# 所有中厂名单中的公司（用于快速查询）
_known_mid = TIER_MAP["中厂"]
_known_big = TIER_MAP["大厂"]


def _classify_tier(company_name: str) -> str:
    """根据公司名判断梯度"""
    if not company_name:
        return "小厂"
    for big in _known_big:
        if big in company_name:
            return "大厂"
    for mid in _known_mid:
        if mid in company_name:
            return "中厂"
    return "小厂"


# ============================================================
# 关键词 → direction 映射
# ============================================================
SEARCH_QUERIES = {
    "后端开发工程师": "后端",
    "Java开发工程师": "后端",
    "Golang开发工程师": "后端",
    "Python开发工程师": "后端",
    "前端开发工程师": "前端",
    "算法工程师": "算法",
    "测试开发工程师": "测试",
    "软件测试工程师": "测试",
}

# ============================================================
# BOSS 直聘 API 爬取
# ============================================================
BOSS_API = "https://www.zhipin.com/wapi/zpgeek/search/joblist.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.zhipin.com/web/geek/job?city=100010000",
    "Origin": "https://www.zhipin.com",
}


def _parse_education(degree_text: str) -> str:
    """学历文本标准化"""
    m = {
        "不限": "学历不限",
        "大专": "大专及以上",
        "本科": "本科及以上",
        "硕士": "硕士及以上",
        "博士": "博士",
    }
    return m.get(degree_text, degree_text)


def _parse_skills(skills_list: list) -> str:
    """技能标签 → JSON 字符串"""
    if not skills_list:
        return "[]"
    return json.dumps(skills_list[:10], ensure_ascii=False)


def _parse_bonus(job_desc: str, skills: list) -> str:
    """从岗位描述中提取加分项"""
    bonus = []
    keywords = [
        "开源", "高并发", "分布式", "微服务", "大数据",
        "ACM", "竞赛", "SCI", "顶会", "专利", "论文",
        "社区", "贡献", "开源项目", "全栈",
        "AI", "大模型", "LLM", "机器学习", "深度学习",
        "团队管理", "带领", "管理经验",
        "985", "211", "双一流",
    ]
    desc_lower = (job_desc or "").lower()
    for kw in keywords:
        if kw.lower() in desc_lower:
            bonus.append(kw)
    # 去重 + 保留技能标签中高级类目
    bonus = list(set(bonus))
    return json.dumps(bonus, ensure_ascii=False)


async def scrape_boss(client: httpx.AsyncClient) -> list[dict]:
    """
    爬取 BOSS直聘搜索结果，返回门槛数据列表。
    每个元素为可直接写入 JobRequirement 的字段 dict。
    """
    results = []
    for query, direction in SEARCH_QUERIES.items():
        for page in range(1, MAX_PAGES_PER_KEYWORD + 1):
            params = {
                "query": query,
                "city": "100010000",  # 全国
                "page": page,
                "pageSize": PAGE_SIZE,
            }
            try:
                resp = await client.get(
                    BOSS_API, params=params, headers=HEADERS, timeout=15.0,
                )
                if resp.status_code != 200:
                    print(f"  [{query}] 第{page}页 HTTP {resp.status_code}，跳过")
                    break

                data = resp.json()
                if data.get("code") != 0:
                    print(f"  [{query}] 第{page}页 API 错误: {data.get('message')}，跳过")
                    break

                job_list = data.get("zpData", {}).get("jobList", [])
                if not job_list:
                    print(f"  [{query}] 第{page}页 无数据，停止翻页")
                    break

                for job in job_list:
                    company_name = job.get("brandName") or ""
                    company_tier = _classify_tier(company_name)

                    results.append({
                        "direction": direction,
                        "company_tier": company_tier,
                        "company_name": company_name,
                        "position_name": job.get("jobName", ""),
                        "education_requirement": _parse_education(
                            job.get("degreeName", "")
                        ),
                        "skill_requirements": _parse_skills(
                            job.get("skills", [])
                        ),
                        "experience_requirement": job.get("experienceName", ""),
                        "bonus_items": _parse_bonus(
                            job.get("jobDescription", ""),
                            job.get("skills", []),
                        ),
                        "semester": SEMESTER,
                    })

                print(f"  [{query}] 第{page}页 OK, 累计 {len(results)} 条")

            except httpx.TimeoutException:
                print(f"  [{query}] 第{page}页 超时，跳过")
                continue
            except Exception as e:
                print(f"  [{query}] 第{page}页 异常: {e}，跳过")
                continue

            # 随机延迟，降低触发反爬概率
            await asyncio.sleep(random.uniform(*REQUEST_DELAY))

    return results


# ============================================================
# 数据库插入
# ============================================================
async def insert_jobs(jobs: list[dict]) -> int:
    """插入门槛数据，跳过已存在的重复记录（同公司+同岗位名+同学期）"""
    inserted = 0
    skipped = 0
    async with AsyncSessionLocal() as db:
        for job in jobs:
            # 检查重复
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
        print(f"插入 {inserted} 条，跳过 {skipped} 条（已存在）")
    return inserted


# ============================================================
# 主流程
# ============================================================
async def main():
    print(f"数据库: {settings.DATABASE_URL[:60]}...")
    print(f"学期: {SEMESTER}")
    print(f"搜索关键词: {len(SEARCH_QUERIES)} 个, 每关键词最多 {MAX_PAGES_PER_KEYWORD} 页")
    print()

    async with httpx.AsyncClient() as client:
        jobs = await scrape_boss(client)

    if not jobs:
        print("未爬取到任何数据。")
        print("可能原因: BOSS直聘需要登录/验证，或被反爬拦截。")
        print("补救方案: 运行 python scripts/seed_jobs.py 使用内置兜底数据。")
        return

    print(f"\n共爬取 {len(jobs)} 条门槛数据")
    by_tier = {"大厂": 0, "中厂": 0, "小厂": 0}
    for j in jobs:
        by_tier[j["company_tier"]] = by_tier.get(j["company_tier"], 0) + 1
    print(f"大厂: {by_tier['大厂']} | 中厂: {by_tier['中厂']} | 小厂: {by_tier['小厂']}")

    inserted = await insert_jobs(jobs)
    print(f"完成: 插入 {inserted} 条新记录。")


if __name__ == "__main__":
    asyncio.run(main())
