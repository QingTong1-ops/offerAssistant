"""验证码存储：Redis 实现，支持多进程部署和自动过期"""

import logging
from typing import Optional

import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)

CODE_TTL = 300  # 验证码 5 分钟有效
CODE_KEY_PREFIX = "code:"


class CodeStore:
    """基于 Redis 的验证码存储"""

    def __init__(self, redis_url: str):
        self.redis = aioredis.from_url(
            redis_url, encoding="utf-8", decode_responses=True
        )

    async def set_code(self, account: str, code: str) -> None:
        """保存验证码，设置过期时间"""
        key = f"{CODE_KEY_PREFIX}{account}"
        await self.redis.setex(key, CODE_TTL, code)
        logger.info(f"Code stored for {account}")

    async def verify_and_consume(self, account: str, code: str) -> bool:
        """校验验证码，匹配则删除并返回 True（一次性消费）"""
        key = f"{CODE_KEY_PREFIX}{account}"
        stored = await self.redis.get(key)
        if not stored:
            return False
        if stored != code:
            return False
        await self.redis.delete(key)
        return True

    async def get_code(self, account: str) -> Optional[str]:
        """获取某个账号当前的有效验证码（仅用于调试）"""
        key = f"{CODE_KEY_PREFIX}{account}"
        return await self.redis.get(key)


code_store = CodeStore(settings.REDIS_URL) if settings.REDIS_URL else None
