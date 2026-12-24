import hashlib
import hmac
import secrets

from redis.asyncio import Redis

from backend.config import Settings, settings

OTP_TTL_SECONDS = 300
OTP_REQUEST_WINDOW_SECONDS = 600
OTP_REQUEST_LIMIT = 3
OTP_ATTEMPT_LIMIT = 5

_RATE_LIMIT_SCRIPT = """
for i, key in ipairs(KEYS) do
    local count = tonumber(redis.call('GET', key) or '0')
    if count >= tonumber(ARGV[1]) then
        return 0
    end
end
for i, key in ipairs(KEYS) do
    local count = redis.call('INCR', key)
    if count == 1 then
        redis.call('EXPIRE', key, tonumber(ARGV[2]))
    end
end
return 1
"""

_VERIFY_SCRIPT = """
local stored = redis.call('GET', KEYS[1])
if not stored then
    return -1
end
if stored == ARGV[1] then
    redis.call('DEL', KEYS[1], KEYS[2])
    return 1
end
local attempts = redis.call('INCR', KEYS[2])
if attempts == 1 then
    redis.call('EXPIRE', KEYS[2], tonumber(ARGV[2]))
end
if attempts >= tonumber(ARGV[3]) then
    redis.call('DEL', KEYS[1], KEYS[2])
    return -2
end
return 0
"""


class OTPError(Exception):
    pass


class OTPExpired(OTPError):
    pass


class OTPInvalid(OTPError):
    pass


class OTPAttemptsExceeded(OTPError):
    pass


class OTPRateLimited(OTPError):
    pass


class OTPService:
    def __init__(self, redis: Redis, config: Settings = settings) -> None:
        self.redis = redis
        self.config = config

    def _secret(self) -> bytes:
        secret = self.config.otp_hash_secret or self.config.jwt_secret_key
        if secret is None or len(secret.get_secret_value()) < 32:
            raise RuntimeError("Configure OTP_HASH_SECRET with at least 32 characters.")
        return secret.get_secret_value().encode("utf-8")

    def _digest(self, value: str) -> str:
        return hmac.new(self._secret(), value.encode("utf-8"), hashlib.sha256).hexdigest()

    def _otp_key(self, channel: str, destination: str) -> str:
        subject = self._digest(f"{channel}:{destination}")
        return f"auth:otp:{channel}:{subject}"

    async def create_otp(self, channel: str, destination: str, client_ip: str) -> str:
        subject_hash = self._digest(f"{channel}:{destination}")
        ip_hash = self._digest(f"ip:{client_ip}")
        keys = [
            f"auth:otp:rate:{channel}:{subject_hash}",
            f"auth:otp:rate:ip:{ip_hash}",
        ]
        allowed = await self.redis.eval(
            _RATE_LIMIT_SCRIPT,
            len(keys),
            *keys,
            OTP_REQUEST_LIMIT,
            OTP_REQUEST_WINDOW_SECONDS,
        )
        if not allowed:
            raise OTPRateLimited("Too many code requests. Please try again later.")

        code = f"{secrets.randbelow(1_000_000):06d}"
        key = self._otp_key(channel, destination)
        digest = self._digest(f"{channel}:{destination}:{code}")
        await self.redis.set(key, digest, ex=OTP_TTL_SECONDS)
        await self.redis.delete(f"{key}:attempts")
        return code

    async def verify_otp(self, channel: str, destination: str, code: str) -> None:
        key = self._otp_key(channel, destination)
        supplied_digest = self._digest(f"{channel}:{destination}:{code}")
        result = await self.redis.eval(
            _VERIFY_SCRIPT,
            2,
            key,
            f"{key}:attempts",
            supplied_digest,
            OTP_TTL_SECONDS,
            OTP_ATTEMPT_LIMIT,
        )
        if result == 1:
            return
        if result == -1:
            raise OTPExpired("The verification code expired or was already used.")
        if result == -2:
            raise OTPAttemptsExceeded("Too many incorrect codes. Request a new code.")
        raise OTPInvalid("The verification code is incorrect.")
