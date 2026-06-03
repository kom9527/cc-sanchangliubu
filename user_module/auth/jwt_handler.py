"""
JWT 令牌处理器 — 使用 Base32 编码密钥
经验教训：动态令牌密钥必须 Base32，避免 Base64 中 +/= 等易混淆字符
"""

import base64
import os
from datetime import datetime, timedelta, timezone

import jwt

from config import JWT_SECRET, JWT_ALGORITHM, JWT_EXPIRATION_MINUTES


def _get_secret_bytes() -> bytes:
    """将密钥转为字节。若密钥为 Base32 编码则解码，否则直接编码。"""
    secret = JWT_SECRET
    # 尝试 Base32 解码（自动补齐填充符）
    try:
        padding = 8 - len(secret) % 8
        if padding != 8:
            secret += "=" * padding
        return base64.b32decode(secret.upper())
    except Exception:
        return secret.encode("utf-8")


def create_access_token(user_id: int, username: str) -> str:
    """为用户生成 JWT 访问令牌"""
    payload = {
        "sub": str(user_id),
        "username": username,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRATION_MINUTES),
    }
    return jwt.encode(payload, _get_secret_bytes(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """解码 JWT 令牌，失败返回 None"""
    try:
        return jwt.decode(token, _get_secret_bytes(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def generate_secret_key_base32() -> str:
    """生成 Base32 编码的随机密钥（用于 JWT 签名）"""
    random_bytes = os.urandom(32)  # 256 bits — HS256 推荐最低长度
    return base64.b32encode(random_bytes).decode("utf-8").rstrip("=")
