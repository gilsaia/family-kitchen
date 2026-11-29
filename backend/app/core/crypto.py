from __future__ import annotations

import base64
import hashlib
import logging

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_DEV_FALLBACK_SECRET = "family-kitchen-dev-only-master-key-do-not-use-in-prod"


def _build_fernet() -> Fernet:
    settings = get_settings()
    raw_secret = settings.app_secret_key.strip()
    if not raw_secret:
        if settings.app_env != "dev":
            raise RuntimeError("生产环境必须设置 APP_SECRET_KEY 才能加解密家庭 API 密钥")
        logger.warning("APP_SECRET_KEY 未配置，开发环境临时使用内置开发密钥")
        raw_secret = _DEV_FALLBACK_SECRET

    digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_secret(plaintext: str) -> str:
    clean = plaintext.strip()
    if not clean:
        raise ValueError("待加密密钥不能为空")
    return _build_fernet().encrypt(clean.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _build_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise RuntimeError("家庭 API 密钥解密失败，请检查 APP_SECRET_KEY 是否变更") from exc


def mask_api_key(plaintext: str) -> str:
    clean = plaintext.strip()
    if len(clean) <= 8:
        return "****"
    return f"{clean[:4]}****{clean[-4:]}"
