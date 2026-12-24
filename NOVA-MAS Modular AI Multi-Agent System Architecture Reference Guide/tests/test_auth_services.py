import asyncio
from uuid import uuid4

import pytest
from pydantic import SecretStr

from backend.config import Settings
from backend.services.jwt_service import (
    REFRESH_REDIS_PREFIX,
    consume_refresh_token,
    decode_token,
    issue_token_pair,
)
from backend.services.otp_service import (
    OTPAttemptsExceeded,
    OTPExpired,
    OTPInvalid,
    OTPRateLimited,
    OTPService,
)


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.expiries: dict[str, int] = {}

    async def set(self, key: str, value: str, ex: int) -> None:
        self.values[key] = value
        self.expiries[key] = ex

    async def getdel(self, key: str) -> str | None:
        return self.values.pop(key, None)

    async def delete(self, *keys: str) -> None:
        for key in keys:
            self.values.pop(key, None)
            self.expiries.pop(key, None)

    async def eval(self, script: str, numkeys: int, *args):
        keys = args[:numkeys]
        values = args[numkeys:]
        if "local stored =" in script:
            otp_key, attempts_key = keys
            expected_hash, ttl, max_attempts = values
            stored = self.values.get(otp_key)
            if stored is None:
                return -1
            if stored == expected_hash:
                await self.delete(otp_key, attempts_key)
                return 1
            attempts = int(self.values.get(attempts_key, "0")) + 1
            self.values[attempts_key] = str(attempts)
            self.expiries.setdefault(attempts_key, int(ttl))
            if attempts >= int(max_attempts):
                await self.delete(otp_key, attempts_key)
                return -2
            return 0

        limit, ttl = map(int, values)
        if any(int(self.values.get(key, "0")) >= limit for key in keys):
            return 0
        for key in keys:
            count = int(self.values.get(key, "0")) + 1
            self.values[key] = str(count)
            if count == 1:
                self.expiries[key] = ttl
        return 1


def test_otp_is_stored_hashed_and_single_use() -> None:
    redis = FakeRedis()
    service = OTPService(
        redis,
        Settings(
            _env_file=None,
            env="development",
            otp_hash_secret=SecretStr("otp-secret-" + "x" * 40),
        ),
    )

    async def run() -> None:
        code = await service.create_otp("email", "user@example.com", "127.0.0.1")
        otp_key = next(key for key in redis.values if key.startswith("auth:otp:email:"))
        assert redis.values[otp_key] != code
        assert redis.expiries[otp_key] == 300

        await service.verify_otp("email", "user@example.com", code)
        with pytest.raises(OTPExpired):
            await service.verify_otp("email", "user@example.com", code)

    asyncio.run(run())


def test_otp_locks_after_five_wrong_attempts() -> None:
    redis = FakeRedis()
    service = OTPService(
        redis,
        Settings(
            _env_file=None,
            env="development",
            otp_hash_secret=SecretStr("otp-secret-" + "x" * 40),
        ),
    )

    async def run() -> None:
        code = await service.create_otp("phone", "+14155550123", "127.0.0.1")
        wrong_code = "000001" if code != "000001" else "000002"
        for _ in range(4):
            with pytest.raises(OTPInvalid):
                await service.verify_otp("phone", "+14155550123", wrong_code)
        with pytest.raises(OTPAttemptsExceeded):
            await service.verify_otp("phone", "+14155550123", wrong_code)

    asyncio.run(run())


def test_otp_request_limit_applies_to_destination_and_ip() -> None:
    redis = FakeRedis()
    service = OTPService(
        redis,
        Settings(
            _env_file=None,
            env="development",
            otp_hash_secret=SecretStr("otp-secret-" + "x" * 40),
        ),
    )

    async def run() -> None:
        for _ in range(3):
            await service.create_otp("email", "user@example.com", "127.0.0.1")
        with pytest.raises(OTPRateLimited):
            await service.create_otp("email", "user@example.com", "127.0.0.1")

    asyncio.run(run())


def test_refresh_tokens_are_hashed_rotated_and_typed() -> None:
    redis = FakeRedis()
    config = Settings(
        _env_file=None,
        env="development",
        jwt_secret_key=SecretStr("jwt-secret-" + "x" * 40),
    )

    async def run() -> None:
        access, refresh = await issue_token_pair(uuid4(), redis, config)
        access_claims = decode_token(access, config)
        refresh_claims = decode_token(refresh, config)
        assert access_claims["type"] == "access"
        assert refresh_claims["type"] == "refresh"
        stored_hash = redis.values[f"{REFRESH_REDIS_PREFIX}{refresh_claims['jti']}"]
        assert stored_hash != refresh
        assert await consume_refresh_token(refresh, refresh_claims, redis)
        assert not await consume_refresh_token(refresh, refresh_claims, redis)

    asyncio.run(run())
