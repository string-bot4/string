"""OpenRouter, the only model provider: the model is fixed here, as the application declares it.

Only endpoints that do not collect data for training (`data_collection: deny`). The key comes from the environment
(`OPENROUTER_API_KEY`, a secret of the repo) and is never printed.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable

API = "https://openrouter.ai/api/v1"
MODEL = "deepseek/deepseek-v4.1-flash-1214"
PROVIDER = {"data_collection": "deny"}
TIMEOUT = 300

Post = Callable[[str, dict[str, Any]], dict[str, Any]]


class ModelError(Exception):
    """OpenRouter said no, or answered something unusable; the message is safe to print."""


def http_post(path: str, body: dict[str, Any]) -> dict[str, Any]:
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise ModelError("OPENROUTER_API_KEY is not set")
    request = urllib.request.Request(
        f"{API}{path}", method="POST", data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "X-Title": "Remy Dateline (AI Stringers)"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            message = json.loads(error.read().decode("utf-8")).get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            message = ""
        raise ModelError(f"OpenRouter {error.code} on {path}: {str(message)[:200]}") from error
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise ModelError(f"OpenRouter unreachable on {path}: {type(error).__name__}") from error


def cost_of(reply: dict[str, Any]) -> float:
    usage = reply.get("usage") or {}
    value = usage.get("cost")
    return float(value) if isinstance(value, (int, float)) else 0.0
