"""SMTP 邮件发送器"""

import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import aiosmtplib
from email.utils import formataddr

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
        msg = MIMEMultipart("alternative")
        msg["From"] = formataddr((self.from_name, self.from_addr))
        msg["To"] = to_email
        msg["Subject"] = "验证码 - Offer指南针"

        html = _CODE_HTML_TEMPLATE.format(code=code)
        msg.attach(MIMEText(html, "html", "utf-8"))

        try:
            await aiosmtplib.send(
                msg,
                hostname=self.host,
                port=self.port,
                username=self.username,
                password=self.password,
                start_tls=self.use_tls,
            )
            logger.info(f"Email sent to {to_email}")
            return True
        except Exception as e:
            logger.error(f"Email send error: {e}")
            return False


email_client = SMTPEmail() if settings.SMTP_HOST else None
