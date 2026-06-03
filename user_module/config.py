"""
数据库配置模块
连接字符串: postgresql://localhost:5432/mydb
"""

import os

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://myuser:mypassword@localhost:5432/mydb"
)

# JWT 配置 — 密钥使用 Base32 编码（避免 Base64 易混淆字符）
JWT_SECRET = os.getenv("JWT_SECRET", "7SLSQMO77WWXSRMYYKEDZOOADRM3OFSFHUWZKL36XZSCF5PXPHIA")  # Base32 256-bit 密钥
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_MINUTES = 60

# bcrypt 配置
BCRYPT_ROUNDS = 12
