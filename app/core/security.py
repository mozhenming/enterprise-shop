"""安全原语：口令散列 + 签名令牌。

刻意不引第三方 JWT 库，用标准库 hmac 实现等价的「签名令牌」：
- 结构：base64url(payload_json).base64url(hmac_sha256(payload, secret))
- 载荷里有 sub（用户 id）、jti（令牌唯一号）、exp（到期时间戳）
- 校验只做密码学部分；「这个 jti 是否已被登出」由认证服务查库判断（见 services/auth_service.py）

口令：PBKDF2-HMAC-SHA256，20 万轮 + 每用户随机盐，格式 `pbkdf2$轮数$盐hex$摘要hex`。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid

from ..core.config import settings

ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, digest_hex = stored.split("$")
        if algo != "pbkdf2":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _sign(payload_b64: str) -> str:
    mac = hmac.new(settings.resolved_secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256)
    return _b64(mac.digest())


def issue_token(user_id: int) -> tuple[str, str, int]:
    """签发令牌，返回 (token, jti, 到期时间戳)。"""
    jti = uuid.uuid4().hex
    exp = int(time.time()) + settings.token_ttl_min * 60
    payload = {"sub": user_id, "jti": jti, "exp": exp, "iat": int(time.time())}
    payload_b64 = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{payload_b64}.{_sign(payload_b64)}", jti, exp


def decode_token(token: str) -> dict | None:
    """只验签名与过期，不查库。失败一律返回 None（调用方统一转 401）。"""
    try:
        payload_b64, sig = token.split(".", 1)
        if not hmac.compare_digest(_sign(payload_b64), sig):
            return None
        data = json.loads(_unb64(payload_b64))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        if not data.get("jti") or not data.get("sub"):
            return None
        return data
    except Exception:
        return None
