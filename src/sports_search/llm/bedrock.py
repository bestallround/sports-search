from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

import boto3

from sports_search.config import settings


@lru_cache(maxsize=1)
def _client():
    return boto3.client(
        "bedrock-runtime",
        region_name=settings.bedrock_region,
    )


def _extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", stripped)
    if fence:
        stripped = fence.group(1).strip()
    data = json.loads(stripped)
    if not isinstance(data, dict):
        raise ValueError("Bedrock response was not a JSON object")
    return data


def _invoke_claude(
    prompt: str,
    *,
    max_tokens: int,
    temperature: float,
    model_id: str | None = None,
) -> str:
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": prompt}],
    }
    response = _client().invoke_model(
        modelId=model_id or settings.bedrock_model_id,
        contentType="application/json",
        accept="application/json",
        body=json.dumps(body),
    )
    payload = json.loads(response["body"].read())
    chunks = payload.get("content") or []
    text = "".join(
        part.get("text", "")
        for part in chunks
        if isinstance(part, dict) and part.get("type") == "text"
    )
    if not text.strip():
        raise ValueError("Bedrock returned empty content")
    return text.strip()


def invoke_text_prompt(
    prompt: str,
    *,
    max_tokens: int = 256,
    temperature: float = 0,
    model_id: str | None = None,
) -> str:
    """Call Claude on Bedrock and return plain text."""
    return _invoke_claude(
        prompt,
        max_tokens=max_tokens,
        temperature=temperature,
        model_id=model_id,
    )


def invoke_json_prompt(prompt: str) -> dict[str, Any]:
    """Call Claude on Bedrock and parse a JSON object from the text reply."""
    text = _invoke_claude(prompt, max_tokens=512, temperature=0)
    return _extract_json_object(text)
