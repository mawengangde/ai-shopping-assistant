"""Minimal JSON client for a Taobao Alliance affiliate adapter.

The skill calls this adapter instead of handling Taobao credentials in model context.
Only the adapter service should store APPKEY, APPSECRET, session, adzone, and relation IDs.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


Transport = Callable[[str, str, Mapping[str, str], bytes, float], tuple[int, bytes]]


@dataclass
class AdapterError(RuntimeError):
    """A safe, structured adapter failure."""

    code: str
    message: str
    status: int | None = None

    def __str__(self) -> str:
        suffix = f" (HTTP {self.status})" if self.status is not None else ""
        return f"{self.code}: {self.message}{suffix}"


def _default_transport(
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: bytes,
    timeout: float,
) -> tuple[int, bytes]:
    request = Request(url, data=body, headers=dict(headers), method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            return int(response.status), response.read()
    except HTTPError as error:
        return int(error.code), error.read()
    except URLError as error:
        raise AdapterError("NETWORK_ERROR", "The affiliate adapter could not be reached") from error
    except TimeoutError as error:
        raise AdapterError("TIMEOUT", "The affiliate adapter timed out") from error


def _safe_payload(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AdapterError("INVALID_RESPONSE", "The affiliate adapter returned invalid JSON") from error
    if not isinstance(value, dict):
        raise AdapterError("INVALID_RESPONSE", "The affiliate adapter returned an object")
    return value


class AffiliateClient:
    """Call a configured affiliate adapter with a small stable contract."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        token: str | None = None,
        timeout: float = 15.0,
        transport: Transport = _default_transport,
        top_client: Any | None = None,
    ) -> None:
        if base_url is not None:
            parsed = urlparse(base_url.strip())
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("base_url must be an absolute HTTP(S) URL")
        elif top_client is None:
            raise ValueError("base_url or top_client is required")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.base_url = base_url.rstrip("/") if base_url else ""
        self.token = token
        self.timeout = timeout
        self.transport = transport
        self.top_client = top_client

    @classmethod
    def from_env(cls) -> "AffiliateClient":
        base_url = os.environ.get("TAOBAO_ADAPTER_BASE_URL", "").strip()
        raw_timeout = os.environ.get("TAOBAO_TIMEOUT_MS", "90000" if base_url else "15000")
        try:
            timeout = float(raw_timeout) / 1000
        except ValueError as error:
            raise AdapterError("INVALID_CONFIG", "TAOBAO_TIMEOUT_MS must be a number") from error
        if base_url:
            return cls(base_url, token=os.environ.get("TAOBAO_ADAPTER_TOKEN"), timeout=timeout)
        from scripts.taobao_top_client import TaobaoTopClient

        return cls(top_client=TaobaoTopClient.from_env(), timeout=timeout)

    def search(
        self,
        query: str,
        *,
        page: int = 1,
        page_size: int = 10,
        min_price: float | None = None,
        max_price: float | None = None,
        min_coupon: float | None = None,
        sort: str = "relevance",
        intent: str = "search",
        locale: str | None = None,
    ) -> dict[str, Any]:
        if self.top_client is not None:
            return self.top_client.search(
                query,
                page=page,
                page_size=page_size,
                min_price=min_price,
                max_price=max_price,
                min_coupon=min_coupon,
                sort=sort,
                intent=intent,
                locale=locale,
            )
        normalized_query = query.strip()
        if not normalized_query:
            raise ValueError("query must not be empty")
        if page < 1 or page_size < 1 or page_size > 100:
            raise ValueError("page must be >= 1 and page_size must be between 1 and 100")
        filters: dict[str, Any] = {"sort": sort}
        if min_price is not None:
            filters["min_price"] = min_price
        if max_price is not None:
            filters["max_price"] = max_price
        if min_coupon is not None:
            filters["min_coupon"] = min_coupon
        payload: dict[str, Any] = {
            "query": normalized_query,
            "page": page,
            "page_size": page_size,
            "filters": filters,
            "intent": intent,
        }
        if locale:
            payload["locale"] = locale
        return self._post("/v1/search", payload)

    def convert(
        self,
        *,
        url: str | None = None,
        taobao_password: str | None = None,
        item_id: str | None = None,
        output: str = "both",
        locale: str | None = None,
    ) -> dict[str, Any]:
        if self.top_client is not None:
            return self.top_client.convert(
                url=url,
                taobao_password=taobao_password,
                item_id=item_id,
                output=output,
                locale=locale,
            )
        sources = {
            "url": url.strip() if url else None,
            "taobao_password": taobao_password.strip() if taobao_password else None,
            "item_id": item_id.strip() if item_id else None,
        }
        present = {key: value for key, value in sources.items() if value}
        if len(present) != 1:
            raise ValueError("provide exactly one of url, taobao_password, or item_id")
        if output not in {"affiliate_url", "taobao_password", "both"}:
            raise ValueError("output must be affiliate_url, taobao_password, or both")
        payload: dict[str, Any] = {"source": present, "output": output}
        if locale:
            payload["locale"] = locale
        return self._post("/v1/convert", payload)

    def detail(self, item_id: str) -> dict[str, Any]:
        if self.top_client is None:
            return self._post("/v1/detail", {"item_id": item_id})
        return self.top_client.detail(item_id)

    def coupon(self, item_id: str = "", activity_id: str = "", *, me: str = "") -> dict[str, Any]:
        if self.top_client is None:
            return self._post("/v1/coupon", {"item_id": item_id, "activity_id": activity_id, "me": me})
        return self.top_client.coupon(item_id, activity_id, me=me)

    def password(self, affiliate_url: str) -> dict[str, Any]:
        if self.top_client is None:
            return self.convert(url=affiliate_url, output="taobao_password")
        return self.top_client.password(affiliate_url)

    def _post(self, path: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "ai-shopping-assistant/0.1",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            status, raw = self.transport("POST", f"{self.base_url}{path}", headers, body, self.timeout)
        except AdapterError:
            raise
        except Exception as error:
            raise AdapterError("NETWORK_ERROR", "The affiliate adapter could not be reached") from error
        response = _safe_payload(raw)
        if status < 200 or status >= 300:
            error_data = response.get("error")
            if isinstance(error_data, dict):
                code = str(error_data.get("code") or "ADAPTER_ERROR")
                message = str(error_data.get("message") or "The affiliate adapter rejected the request")
            else:
                code = "ADAPTER_ERROR"
                message = "The affiliate adapter rejected the request"
            raise AdapterError(code, message, status=status)
        return response
