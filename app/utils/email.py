"""SMTP 邮件发送器"""

import logging
from email.message import EmailMessage
from email.headerregistry import Address

import aiosmtplib

from app.config import settings

logger = logging.getLogger(__name__)

_CODE_HTML_TEMPLATE = """\
<div style="max-width:480px;margin:0 auto;padding:32px 24px;font-family:Arial,sans-serif;
            background:#f9fafb;border-radius:8px;text-align:center;">
  <h2 style="color:#1f2937;margin-bottom:8px;">Offer指南针</h2>
  <p style="color:#6b7280;margin-bottom:24px;">你的AI求职助手</p>
  <div style="background:#fff;border-radius:6px;padding:24px;margin-bottom:24px;">
    <p style="color:#374151;margin-bottom:12px;">你的验证码是：</p>
    <p style="font-size:32px;font-weight:700;color:#2563eb;letter-spacing:6px;margin:0;">{code}</p>
    <p style="color:#9ca3af;font-size:13px;margin-top:12px;">5 分钟内有效，请勿泄露</p>
  </div>
  <p style="color:#d1d5db;font-size:12px;">如果这不是你的操作，请忽略此邮件</p>
</div>"""


class SMTPEmail:
    """SMTP 邮件服务"""

    def __init__(self):
        self.host = settings.SMTP_HOST
        self.port = settings.SMTP_PORT
        self.username = settings.SMTP_USERNAME
        self.password = settings.SMTP_PASSWORD
        self.from_addr = settings.SMTP_FROM_ADDR
        self.from_name = settings.SMTP_FROM_NAME
        self.use_tls = settings.SMTP_USE_TLS

    async def send_code(self, to_email: str, code: str) -> bool:
        """发送验证码邮件，返回是否成功"""
        user, domain = self.from_addr.rsplit("@", 1)
        msg = EmailMessage()
        msg["From"] = Address(self.from_name, user, domain)
        msg["To"] = to_email
        msg["Subject"] = "验证码 - Offer指南针"

        html = _CODE_HTML_TEMPLATE.format(code=code)
        msg.set_content(html, subtype="html")

        try:
            smtp = aiosmtplib.SMTP(
                hostname=self.host,
                port=self.port,
                start_tls=self.use_tls,
                local_hostname="localhost",
            )
            async with smtp:
                await smtp.login(self.username, self.password)
                await smtp.send_message(
                    msg,
                    sender=self.from_addr,
                    recipients=[to_email],
                )
            logger.info(f"Email sent to {to_email}")
            return True
        except Exception as e:
            logger.error(f"Email send error: {e}")
            return False


email_client = SMTPEmail() if settings.SMTP_HOST else None
