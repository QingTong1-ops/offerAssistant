"""数据脱敏工具：手机号、邮箱脱敏"""

import re


def mask_phone(phone: str) -> str:
    """手机号脱敏：138****5678"""
    if not phone or len(phone) < 11:
        return phone or ""
    return phone[:3] + "****" + phone[-4:]


def mask_email(email: str) -> str:
    """邮箱脱敏：a***@example.com"""
    if not email or "@" not in email:
        return email or ""
    local, domain = email.split("@", 1)
    if len(local) <= 1:
        masked_local = local + "***"
    else:
        masked_local = local[0] + "***"
    return f"{masked_local}@{domain}"


def mask_name(name: str) -> str:
    """姓名脱敏：张*、张**"""
    if not name:
        return ""
    if len(name) <= 1:
        return name
    return name[0] + "*" * (len(name) - 1)
