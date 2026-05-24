"""阿里云短信发送器"""

import json
import logging

from alibabacloud_dysmsapi20170525.client import Client as DysmsapiClient
from alibabacloud_dysmsapi20170525 import models as dysmsapi_models
from alibabacloud_tea_openapi import models as open_api_models

from app.config import settings

logger = logging.getLogger(__name__)


class AliyunSMS:
    """阿里云短信服务"""

    def __init__(self):
        config = open_api_models.Config(
            access_key_id=settings.ALIYUN_ACCESS_KEY_ID,
            access_key_secret=settings.ALIYUN_ACCESS_KEY_SECRET,
        )
        config.endpoint = "dysmsapi.aliyuncs.com"
        self.client = DysmsapiClient(config)
        self.sign_name = settings.ALIYUN_SMS_SIGN_NAME
        self.template_code = settings.ALIYUN_SMS_TEMPLATE_CODE

    async def send_code(self, phone: str, code: str) -> bool:
        """发送验证码短信，返回是否成功"""
        request = dysmsapi_models.SendSmsRequest(
            phone_numbers=phone,
            sign_name=self.sign_name,
            template_code=self.template_code,
            template_param=json.dumps({"code": code}),
        )
        try:
            response = await self.client.send_sms_async(request)
            if response.body.code == "OK":
                logger.info(f"SMS sent to {phone}")
                return True
            else:
                logger.error(f"SMS send failed: {response.body.message}")
                return False
        except Exception as e:
            logger.error(f"SMS send error: {e}")
            return False


sms_client = AliyunSMS() if settings.ALIYUN_ACCESS_KEY_ID else None
