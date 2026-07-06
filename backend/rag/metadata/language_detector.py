from langdetect import detect
from langdetect.lang_detect_exception import LangDetectException


def detect_language(text: str) -> str | None:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        return detect(stripped)
    except LangDetectException:
        return None
