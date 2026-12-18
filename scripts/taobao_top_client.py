"""Direct Taobao Alliance TOP API client.

Credentials are read from the process environment and never included in the
skill package or user-facing errors. The client uses the official TOP HTTP
endpoint and HMAC-MD5 signing described by Taobao Open Platform.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scripts.taobao_affiliate_client import AdapterError


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


urlopen = build_opener(_NoRedirect()).open
GATEWAY = "https://eco.taobao.com/router/rest"
PASSWORD_HOSTS = {"s.click.taobao.com", "uland.taobao.com", "temai.m.taobao.com", "ai.m.taobao.com"}


def _top_error(error):
    # A provider message can echo a URL, a signature or other private input.
    code = str(error.get("code", ""))
    sub = str(error.get("sub_code", "")).lower()
    if code == "11" or sub == "1911" or any(
        word in sub for word in ("permission", "no-auth", "no-access", "unauthorized")
    ):
        return AdapterError("PERMISSION_DENIED", "请检查应用权限包和业务场景授权。")
    if code == "7" or sub == "50002" or "limited" in sub:
        return AdapterError("RATE_LIMIT", "接口限流，请稍后重试。")
    if code in {"24", "25", "28", "29"} or "sign" in sub or "app-key" in sub:
        return AdapterError("AUTH_ERROR", "请核对应用和签名配置。")
    if code in {"30", "31"} or "timestamp" in sub:
        return AdapterError("TIME_ERROR", "请检查电脑系统时间。")
    if sub in {"50001", "10000"}:
        return AdapterError("NO_RESULT", "请换用有效的联盟商品或优惠券。")
    number = code if code.isdecimal() and len(code) <= 6 else "unknown"
    return AdapterError("TAOBAO_ERROR", f"淘宝接口返回错误，代码 {number}。")


class TaobaoTopClient:
    """Small dependency-free client for the enabled Taobao Alliance APIs."""

    SEARCH_METHOD = "taobao.tbk.dg.material.optional.upgrade"
    DETAIL_METHOD = "taobao.tbk.item.info.upgrade.get"
    COUPON_METHOD = "taobao.tbk.coupon.get"
    TAO_PASSWORD_METHOD = "taobao.tbk.tpwd.create"
    LINK_CONVERT_METHOD = "taobao.tbk.dg.general.link.convert"

    def __init__(
        self,
        app_key: str,
        app_secret: str,
        adzone_id: str,
        *,
        api_url: str = GATEWAY,
        session: str | None = None,
        relation_id: str | None = None,
        biz_scene_id: str = "1",
        timeout: float = 15.0,
    ) -> None:
        if not app_key.strip() or not app_secret.strip():
            raise ValueError("请填写 App Key 和 App Secret。")
        if api_url.rstrip("/") != GATEWAY:
            raise ValueError("直连测试仅支持淘宝官方 HTTPS 网关。")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.app_key = app_key.strip()
        self.app_secret = app_secret.strip()
        self.adzone_id = adzone_id.strip()
        self.api_url = api_url.rstrip("/")
        self.session = session.strip() if session else None
        self.relation_id = relation_id.strip() if relation_id else None
        self.biz_scene_id = biz_scene_id.strip() or "1"
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> "TaobaoTopClient":
        def required(name: str) -> str:
            value = os.environ.get(name, "").strip()
            if not value:
                raise AdapterError("NOT_CONFIGURED", f"{name} is not configured")
            return value

        raw_timeout = os.environ.get("TAOBAO_TIMEOUT_MS", "15000")
        try:
            timeout = float(raw_timeout) / 1000
        except ValueError as error:
            raise AdapterError("INVALID_CONFIG", "TAOBAO_TIMEOUT_MS must be a number") from error
        return cls(
            required("TAOBAO_APP_KEY"),
            required("TAOBAO_APP_SECRET"),
            os.environ.get("TAOBAO_ADZONE_ID", ""),
            api_url=os.environ.get("TAOBAO_API_URL", GATEWAY),
            session=os.environ.get("TAOBAO_SESSION"),
            relation_id=os.environ.get("TAOBAO_RELATION_ID"),
            biz_scene_id=os.environ.get("TAOBAO_BIZ_SCENE_ID", "1"),
            timeout=timeout,
        )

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
        if not self.adzone_id.isascii() or not self.adzone_id.isdigit() or int(self.adzone_id) <= 0:
            raise AdapterError("NOT_CONFIGURED", "搜索需要在本地填写推广位 PID 的最后一段数字。")
        query = query.strip()
        if not query:
            raise ValueError("query must not be empty")
        if page < 1 or page_size < 1 or page_size > 100:
            raise ValueError("page must be >= 1 and page_size must be between 1 and 100")
        params: dict[str, Any] = {
            "q": query,
            "page_no": page,
            "page_size": page_size,
            "adzone_id": self.adzone_id,
            "material_id": os.environ.get("TAOBAO_MATERIAL_ID", "80309"),
            "sort": self._sort_value(sort),
            "biz_scene_id": self.biz_scene_id,
        }
        if min_price is not None:
            params["start_price"] = min_price
        if max_price is not None:
            params["end_price"] = max_price
        if min_coupon is not None or intent == "deal":
            params["has_coupon"] = "true"
        if self.relation_id:
            params["relation_id"] = self.relation_id
        result = self._normalize_search(self._call(self.SEARCH_METHOD, params))
        if min_coupon is not None:
            def qualifies(item):
                try:
                    return Decimal(str(item["coupon_amount"])) >= Decimal(str(min_coupon))
                except InvalidOperation:
                    return False
            result["items"] = [item for item in result["items"] if qualifies(item)]
        return result

    def detail(self, item_id: str) -> dict[str, Any]:
        item_id = item_id.strip()
        if not item_id:
            raise ValueError("item_id must not be empty")
        params: dict[str, Any] = {
            "item_id": item_id,
            "biz_scene_id": self.biz_scene_id,
        }
        if self.relation_id:
            params["relation_id"] = self.relation_id
        return self._normalize_detail(self._call(self.DETAIL_METHOD, params))

    def coupon(self, item_id: str = "", activity_id: str = "", *, me: str = "") -> dict[str, Any]:
        if me and not (item_id or activity_id):
            params = {"me": me}
        elif item_id.strip() and activity_id.strip() and "," not in item_id and not me:
            params = {"item_id": item_id.strip(), "activity_id": activity_id.strip()}
        else:
            raise ValueError("查券需要单个联盟商品 ID 和券 ID，或独立的券参数 me。")
        response = self._call(self.COUPON_METHOD, params)
        data = response.get("tbk_coupon_get_response", {}).get("data")
        if not isinstance(data, dict) or data.get("coupon_amount") is None:
            raise AdapterError("NO_RESULT", "没有返回有效的券信息。")
        return {k: data.get(k) for k in ("coupon_amount", "coupon_start_fee", "coupon_start_time",
                                        "coupon_end_time", "coupon_remain_count", "coupon_activity_id")}

    def password(self, affiliate_url: str) -> dict[str, str]:
        """Create a Tao password from an existing official promotion link."""
        url = self._absolute_url(affiliate_url.strip())
        if not url or urlsplit(url).hostname not in PASSWORD_HOSTS:
            raise ValueError("请使用淘宝联盟生成的 HTTPS 推广链接。")
        response = self._call(self.TAO_PASSWORD_METHOD, {"url": url})
        data = response.get("tbk_tpwd_create_response", {}).get("data") or {}
        password = data.get("model") or data.get("password_simple")
        if not isinstance(password, str) or not password.strip():
            raise AdapterError("NO_TAO_PASSWORD", "淘宝没有返回淘口令。")
        return {"affiliate_url": url, "taobao_password": password}

    def convert(
        self,
        *,
        url: str | None = None,
        taobao_password: str | None = None,
        item_id: str | None = None,
        output: str = "both",
        locale: str | None = None,
    ) -> dict[str, Any]:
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

        if "url" in present:
            link = self._absolute_url(present["url"])
            if not link:
                raise ValueError("请提供有效的淘宝或天猫 HTTPS 链接。")
            if output == "taobao_password" and urlsplit(link).hostname in PASSWORD_HOSTS:
                return self.password(link)
        if "taobao_password" in present:
            raise AdapterError("PASSWORD_PARSE_UNAVAILABLE", "解析淘口令需要另外授权。")
        if not self.adzone_id.isascii() or not self.adzone_id.isdigit():
            raise AdapterError("NOT_CONFIGURED", "转链需要有效的推广位 ID。")
        # Only the separate, permissioned general conversion operation can attribute a new link.
        by_id = "item_id" in present
        source = present["item_id"] if by_id else link
        if "," in source:
            raise ValueError("每次仅支持一个转链对象。")
        params = {"adzone_id": self.adzone_id, "biz_scene_id": self.biz_scene_id,
                  ("item_id_list" if by_id else "material_list"): source}
        if self.relation_id:
            params["relation_id"] = self.relation_id
        response = self._call(self.LINK_CONVERT_METHOD, params)
        data = response.get("tbk_dg_general_link_convert_response", {}).get("data") or {}
        key = "item_url_list" if by_id else "material_url_list"
        rows = self._rows(data, key, key)
        if not rows:
            raise AdapterError("NO_PROMOTION_LINK", "未取得推广链接，请检查万能转链权限。")
        row = rows[0]
        if str(row.get("code") or "0") != "0":
            if str(row.get("code")) == "1001":
                raise AdapterError("PERMISSION_DENIED", "请检查万能转链权限和来源。")
            raise AdapterError("NO_PROMOTION_LINK", "淘宝未能转换该链接。")
        info = row.get("link_info_dto") or {}
        url = self._absolute_url(info.get("coupon_long_url") or info.get("coupon_short_url")
                                 or info.get("cps_long_url") or info.get("cps_short_url"))
        if not url:
            raise AdapterError("NO_PROMOTION_LINK", "淘宝没有返回有效推广链接。")
        if output == "affiliate_url":
            return {"affiliate_url": url}
        return self.password(url)

    def _call(self, method: str, business: Mapping[str, Any]) -> dict[str, Any]:
        params: dict[str, str] = {
            "app_key": self.app_key,
            "format": "json",
            "method": method,
            "sign_method": "hmac",
            "timestamp": self._timestamp(),
            "v": "2.0",
        }
        if self.session:
            params["session"] = self.session
        params.update({key: str(value) for key, value in business.items() if value is not None})
        params["sign"] = self._sign(params)
        body = urlencode(params).encode("utf-8")
        request = Request(
            self.api_url,
            data=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
                "User-Agent": "ai-shopping-assistant/0.1",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                status = int(response.status)
                raw = response.read()
        except HTTPError as error:
            status = int(error.code)
            raw = error.read()
        except (URLError, TimeoutError, OSError) as error:
            code = "TIMEOUT" if isinstance(getattr(error, "reason", error), TimeoutError) else "NETWORK_ERROR"
            raise AdapterError(code, "未能连接淘宝接口。") from None
        if status in (401, 403, 429):
            code = {401: "AUTH_ERROR", 403: "PERMISSION_DENIED", 429: "RATE_LIMIT"}[status]
            raise AdapterError(code, "淘宝网关拒绝了请求。", status=status)
        if not 200 <= status < 300:
            raise AdapterError("HTTP_ERROR", "淘宝网关请求失败。", status=status)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AdapterError("INVALID_RESPONSE", "淘宝接口未返回有效 JSON。") from None
        if isinstance(payload, dict) and isinstance(payload.get("error_response"), dict):
            raise _top_error(payload["error_response"])
        root = method.removeprefix("taobao.").replace(".", "_") + "_response"
        if not isinstance(payload, dict) or not isinstance(payload.get(root), dict):
            raise AdapterError("INVALID_RESPONSE", "返回的数据与请求的接口不匹配。")
        return payload

    def _sign(self, params: Mapping[str, str]) -> str:
        raw = "".join(f"{key}{params[key]}" for key in sorted(params) if key != "sign" and params[key] != "")
        digest = hmac.new(self.app_secret.encode("utf-8"), raw.encode("utf-8"), hashlib.md5)
        return digest.hexdigest().upper()

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _sort_value(value: str) -> str:
        sorts = {"relevance": "match_des", "price_asc": "final_promotion_price_asc",
                 "price_desc": "final_promotion_price_des", "sales": "total_sales_des"}
        if value not in sorts:
            raise ValueError("排序可选 relevance、price_asc、price_desc 或 sales。")
        return sorts[value]

    @staticmethod
    def _rows(root, key, entry):
        rows = root.get(key)
        if isinstance(rows, dict):
            rows = rows.get(entry)
        if rows is None:
            return []
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise AdapterError("INVALID_RESPONSE", "淘宝接口的记录格式不正确。")
        return rows

    @classmethod
    def _item(cls, row):
        basic = row.get("item_basic_info") or {}
        publish = row.get("publish_info") or {}
        price = row.get("price_promotion_info") or {}
        paths = cls._rows(price, "final_promotion_path_list", "final_promotion_path_map_data")
        coupon = next((p for p in paths if "券" in str(p.get("promotion_title", ""))), {})
        affiliate = cls._absolute_url(publish.get("coupon_share_url")) or cls._absolute_url(publish.get("click_url"))
        return {
            "item_id": row.get("item_id"),
            "title": basic.get("title") or basic.get("item_title") or row.get("title", ""),
            "shop_name": basic.get("shop_title"),
            "price": price.get("zk_final_price") or price.get("reserve_price"),
            "final_price": price.get("final_promotion_price"),
            "coupon_amount": coupon.get("promotion_fee") or price.get("coupon_amount"),
            "coupon_id": coupon.get("promotion_id"),
            "coupon_terms": coupon.get("promotion_desc"),
            "commission_rate": publish.get("income_rate"),
            "shipping_fee": basic.get("real_post_fee"),
            "product_url": cls._absolute_url(basic.get("item_url")),
            "affiliate_url": affiliate,
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }

    @classmethod
    def _normalize_search(cls, response: Mapping[str, Any]) -> dict[str, Any]:
        root = response["tbk_dg_material_optional_upgrade_response"]
        rows = cls._rows(root, "result_list", "map_data")
        if not rows and str(root.get("total_results", 0)) != "0":
            raise AdapterError("INVALID_RESPONSE", "淘宝返回了商品总数，但没有可解析的商品记录。")
        return {"items": [cls._item(row) for row in rows], "total_results": root.get("total_results", len(rows))}

    @classmethod
    def _normalize_detail(cls, response: Mapping[str, Any]) -> dict[str, Any]:
        root = response["tbk_item_info_upgrade_get_response"]
        rows = cls._rows(root, "results", "tbk_item_detail")
        if not rows:
            raise AdapterError("NO_RESULT", "未查到商品，请核对当前有效的淘宝联盟商品 ID。")
        return cls._item(rows[0])

    @staticmethod
    def _absolute_url(value: Any) -> str | None:
        if not isinstance(value, str) or "\\" in value or any(c.isspace() or ord(c) < 32 for c in value):
            return None
        link = "https:" + value if value.startswith("//") else value
        try:
            parts = urlsplit(link)
            if parts.scheme != "https" or parts.username is not None or parts.port not in (None, 443):
                return None
            host = parts.hostname or ""
            if host.endswith((".taobao.com", ".tmall.com")) and parts.path.strip("/"):
                return link
        except ValueError:
            pass
        return None
