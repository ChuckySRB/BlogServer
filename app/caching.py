"""ETag / If-None-Match helper used by the read-only endpoints."""

from __future__ import annotations

import hashlib
from functools import wraps
from typing import Callable

from flask import Response, make_response, request


def compute_etag(*parts: str) -> str:
    """Stable hex digest over the given string parts."""
    hasher = hashlib.sha256()
    for part in parts:
        hasher.update(part.encode("utf-8"))
        hasher.update(b"\x00")
    return hasher.hexdigest()


def etag(tag_builder: Callable[[], str]):
    """Decorator that short-circuits to 304 when the client's ETag matches.

    The wrapped view may return anything Flask can turn into a response.
    We attach the computed tag + ``Cache-Control: no-cache`` so clients
    revalidate each time but avoid retransferring unchanged bodies.
    """

    def decorator(view: Callable[..., Response]):
        @wraps(view)
        def wrapper(*args, **kwargs):
            current = tag_builder()
            quoted = f'"{current}"'
            if_none_match = request.headers.get("If-None-Match", "")
            # Accept the tag with or without quotes to be lenient with clients.
            if if_none_match.strip('"') == current:
                resp = make_response("", 304)
                resp.headers["ETag"] = quoted
                resp.headers["Cache-Control"] = "no-cache"
                return resp

            result = view(*args, **kwargs)
            resp = make_response(result)
            resp.headers["ETag"] = quoted
            resp.headers["Cache-Control"] = "no-cache"
            return resp

        return wrapper

    return decorator
