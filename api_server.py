"""Public, read-only JSON gateway for the Taobao Alliance TOP client.

Designed for a single Render web-service instance. The in-memory limits are
best-effort safeguards and reset when the process restarts.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from scripts.taobao_affiliate_client import AdapterError, AffiliateClient

MAX_BODY_BYTES = 16 * 1024


class RequestGate:
    def __init__(self, daily_limit: int, hourly_ip_limit: int) -> None:
        self.daily_limit = max(1, daily_limit)
        self.hourly_ip_limit = max(1, hourly_ip_limit)
        self._lock = threading.Lock()
        self._day = datetime.now(timezone.utc).date()
        self._daily_count = 0
        self._by_ip: dict[str, deque[float]] = {}

    def allow(self, source: str) -> tuple[bool, str, int]:
        now = time.monotonic()
        day = datetime.now(timezone.utc).date()
        with self._lock:
            if day != self._day:
                self._day = day
                self._daily_count = 0
            if self._daily_count >= self.daily_limit:
                seconds = 86400 - int(time.time()) % 86400
                return False, "DAILY_LIMIT", max(1, seconds)

            queue = self._by_ip.setdefault(source or "unknown", deque())
            while queue and now - queue[0] >= 3600:
                queue.popleft()
            if len(queue) >= self.hourly_ip_limit:
                return False, "RATE_LIMIT", max(1, int(3600 - (now - queue[0])))

            queue.append(now)
            self._daily_count += 1
            if len(self._by_ip) > 10000:
                cutoff = now - 3600
                self._by_ip = {
                    ip: requests for ip, requests in self._by_ip.items()
                    if requests and requests[-1] > cutoff
                }
            return True, "", 0


def _positive_int(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as error:
        raise RuntimeError(f"{name} must be an integer") from error
    if value < 1:
        raise RuntimeError(f"{name} must be greater than zero")
    return value


GATE = RequestGate(
    _positive_int("PUBLIC_API_DAILY_LIMIT", 200),
    _positive_int("PUBLIC_API_PER_IP_HOURLY_LIMIT", 30),
)


class Handler(BaseHTTPRequestHandler):
    server_version = "AIShoppingAssistant/0.2"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        # Do not log URLs, request bodies, source IPs, credentials, or signatures.
        return

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, status: int, payload: dict[str, Any], retry_after: int | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if retry_after is not None:
            self.send_header("Retry-After", str(retry_after))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/healthz":
            self._json(200, {"status": "ok"})
            return
        if self.path == "/":
            self._json(200, {
                "service": "AI shopping assistant",
                "free_to_users": True,
                "disclosure": "Some links may earn the publisher a Taobao Alliance commission.",
                "endpoints": ["/healthz", "/v1/search", "/v1/detail", "/v1/coupon", "/v1/convert"],
            })
            return
        self._json(404, {"error": {"code": "NOT_FOUND", "message": "Endpoint not found"}})

    def do_POST(self) -> None:
        routes = {
            "/v1/search": self._search,
            "/v1/detail": self._detail,
            "/v1/coupon": self._coupon,
            "/v1/convert": self._convert,
        }
        action = routes.get(self.path)
        if action is None:
            self._json(404, {"error": {"code": "NOT_FOUND", "message": "Endpoint not found"}})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": {"code": "INVALID_REQUEST", "message": "Invalid content length"}})
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._json(413, {"error": {"code": "REQUEST_TOO_LARGE", "message": "Request body exceeds 16 KiB"}})
            return
        try:
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"error": {"code": "INVALID_REQUEST", "message": "Request body must be JSON"}})
            return
        if not isinstance(payload, dict):
            self._json(400, {"error": {"code": "INVALID_REQUEST", "message": "Request body must be a JSON object"}})
            return

        allowed, code, retry = GATE.allow(self.client_address[0])
        if not allowed:
            status = 429
            message = "Daily public API limit reached" if code == "DAILY_LIMIT" else "Too many requests"
            self._json(status, {"error": {"code": code, "message": message}}, retry_after=retry)
            return
        try:
            result = action(AffiliateClient.from_env(), payload)
        except AdapterError as error:
            status = 503 if error.code in {"NETWORK_ERROR", "TIMEOUT"} else 502
            if error.code in {"PERMISSION_DENIED", "AUTH_ERROR", "NOT_CONFIGURED"}:
                status = 503
            self._json(status, {"error": {"code": error.code, "message": error.message}})
        except (ValueError, TypeError, KeyError):
            self._json(400, {"error": {"code": "INVALID_REQUEST", "message": "Check the request fields"}})
        except Exception:
            self._json(502, {"error": {"code": "UPSTREAM_ERROR", "message": "The upstream service failed"}})
        else:
            self._json(200, result)

    @staticmethod
    def _search(client: AffiliateClient, payload: dict[str, Any]) -> dict[str, Any]:
        query = payload.get("query")
        if not isinstance(query, str) or not query.strip() or len(query) > 200:
            raise ValueError("query must contain 1 to 200 characters")
        page = payload.get("page", 1)
        page_size = payload.get("page_size", 10)
        if type(page) is not int or page < 1 or type(page_size) is not int or not 1 <= page_size <= 10:
            raise ValueError("page must be positive and page_size must be 1 to 10")
        filters = payload.get("filters") or {}
        if not isinstance(filters, dict):
            raise ValueError("filters must be an object")
        return client.search(
            query,
            page=page,
            page_size=page_size,
            min_price=filters.get("min_price"),
            max_price=filters.get("max_price"),
            min_coupon=filters.get("min_coupon"),
            sort=filters.get("sort", "relevance"),
            intent=payload.get("intent", "search"),
            locale=payload.get("locale"),
        )

    @staticmethod
    def _detail(client: AffiliateClient, payload: dict[str, Any]) -> dict[str, Any]:
        item_id = payload.get("item_id")
        if not isinstance(item_id, str) or not item_id.strip() or len(item_id) > 100:
            raise ValueError("item_id is required")
        return client.detail(item_id)

    @staticmethod
    def _coupon(client: AffiliateClient, payload: dict[str, Any]) -> dict[str, Any]:
        item_id, activity_id, me = payload.get("item_id", ""), payload.get("activity_id", ""), payload.get("me", "")
        if not all(isinstance(value, str) for value in (item_id, activity_id, me)):
            raise ValueError("coupon identifiers must be strings")
        if me and len(me) > 4096:
            raise ValueError("coupon token is too long")
        return client.coupon(item_id, activity_id, me=me)

    @staticmethod
    def _convert(client: AffiliateClient, payload: dict[str, Any]) -> dict[str, Any]:
        source = payload.get("source")
        if not isinstance(source, dict) or len(source) != 1:
            raise ValueError("source must contain exactly one of url, item_id, or taobao_password")
        if any(not isinstance(value, str) or len(value) > 4096 for value in source.values()):
            raise ValueError("source value must be a string of at most 4096 characters")
        return client.convert(
            url=source.get("url"),
            item_id=source.get("item_id"),
            taobao_password=source.get("taobao_password"),
            output=payload.get("output", "both"),
            locale=payload.get("locale"),
        )


def main() -> None:
    port = _positive_int("PORT", 8000)
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.daemon_threads = True
    server.serve_forever()


if __name__ == "__main__":
    main()
