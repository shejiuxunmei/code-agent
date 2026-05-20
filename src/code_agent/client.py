from __future__ import annotations

from openai import OpenAI

from .config import Settings


def build_client(settings: Settings) -> OpenAI:
    return OpenAI(base_url=settings.base_url, api_key=settings.api_key)
