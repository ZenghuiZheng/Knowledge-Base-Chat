import os
import re
import secrets
from pathlib import Path


_THREAD_ID_PATTERN = re.compile(r"[^A-Za-z0-9_.-]+")
_FILENAME_PATTERN = re.compile(r"[^\w\u4e00-\u9fff.-]+", re.UNICODE)


def get_session_user_id(session_obj) -> str | None:
    email = session_obj.get("email")
    if not isinstance(email, str):
        return None
    email = email.strip()
    return email or None


def safe_thread_id(value: str | None) -> str:
    if not isinstance(value, str):
        return "default"

    cleaned = value.replace("\\", "/").strip()
    cleaned = cleaned.replace("..", "")
    cleaned = _THREAD_ID_PATTERN.sub("-", cleaned)
    cleaned = cleaned.strip(".-_")
    return cleaned[:80] or "default"


def safe_upload_filename(original_name: str, upload_dir: str) -> tuple[str, str]:
    raw_name = Path(original_name or "").name
    stem, extension = os.path.splitext(raw_name)
    extension = extension.lower()

    cleaned_stem = _FILENAME_PATTERN.sub("-", stem).strip(".-_")
    cleaned_stem = re.sub(r"-{2,}", "-", cleaned_stem)
    if not cleaned_stem:
        cleaned_stem = "upload"

    storage_name = f"{cleaned_stem[:80]}-{secrets.token_hex(8)}{extension}"
    upload_root = os.path.abspath(upload_dir)
    storage_path = os.path.abspath(os.path.join(upload_root, storage_name))

    if os.path.commonpath([upload_root, storage_path]) != upload_root:
        raise ValueError("Invalid upload path")

    return storage_name, storage_path
