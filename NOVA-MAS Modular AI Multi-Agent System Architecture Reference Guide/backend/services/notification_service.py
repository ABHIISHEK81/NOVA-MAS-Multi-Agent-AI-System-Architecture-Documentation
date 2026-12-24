import logging
from email.message import EmailMessage

import aiosmtplib
import httpx

from backend.config import Settings, settings

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self, config: Settings = settings) -> None:
        self.config = config

    async def send_email_otp(self, email: str, code: str) -> None:
        if self.config.is_development:
            logger.info("Development email OTP for %s: %s", email, code)
            return
        required = (
            self.config.smtp_host,
            self.config.smtp_from_email,
        )
        if not all(required):
            raise RuntimeError("SMTP_HOST and SMTP_FROM_EMAIL are required to send email OTPs.")

        message = EmailMessage()
        message["From"] = self.config.smtp_from_email
        message["To"] = email
        message["Subject"] = "Your NOVA verification code"
        message.set_content(
            f"Your NOVA verification code is {code}. It expires in 5 minutes."
        )
        await aiosmtplib.send(
            message,
            hostname=self.config.smtp_host,
            port=self.config.smtp_port,
            username=self.config.smtp_username,
            password=(
                self.config.smtp_password.get_secret_value()
                if self.config.smtp_password
                else None
            ),
            start_tls=self.config.smtp_starttls,
            use_tls=self.config.smtp_use_tls,
            timeout=15,
        )

    async def send_sms_otp(self, phone_number: str, code: str) -> None:
        if self.config.is_development:
            logger.info("Development SMS OTP for %s: %s", phone_number, code)
            return
        required = (
            self.config.twilio_account_sid,
            self.config.twilio_auth_token,
            self.config.twilio_from_number,
        )
        if not all(required):
            raise RuntimeError(
                "TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM_NUMBER "
                "are required to send SMS OTPs."
            )

        url = (
            "https://api.twilio.com/2010-04-01/Accounts/"
            f"{self.config.twilio_account_sid}/Messages.json"
        )
        auth_token = self.config.twilio_auth_token.get_secret_value()
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                url,
                auth=(self.config.twilio_account_sid, auth_token),
                data={
                    "To": phone_number,
                    "From": self.config.twilio_from_number,
                    "Body": f"Your NOVA verification code is {code}. It expires in 5 minutes.",
                },
            )
            response.raise_for_status()
