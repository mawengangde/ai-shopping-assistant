# Adapter contract

## Authentication

The skill sends an optional bearer token to the configured adapter. The adapter, not the model, stores Taobao Alliance credentials and injects promotion tracking fields. In direct TOP mode, the local process reads the credentials from environment variables and never sends them to an intermediate service.

Environment variables:

```text
TAOBAO_ADAPTER_BASE_URL=https://your-adapter.example
TAOBAO_ADAPTER_TOKEN=
TAOBAO_TIMEOUT_MS=15000
```

Do not commit real values.

The bundled API has no caller token. Set `TAOBAO_ADAPTER_BASE_URL` to the Render URL in the skill host and keep Alliance credentials on the server. Public in-memory limits reset on process restarts.

## Direct TOP mode

The CLI uses the direct client if `TAOBAO_ADAPTER_BASE_URL` is empty. Configure `TAOBAO_APP_KEY` and `TAOBAO_APP_SECRET` in the local runtime. The desktop check takes the credentials from its form instead. Use `TAOBAO_ADZONE_ID` (the last segment of the placement PID) for search and new affiliate conversions. Browser sessions are never used for signing.

| Operation | Official method | Input |
| --- | --- | --- |
| `detail` | [taobao.tbk.item.info.upgrade.get](https://developer.alibaba.com/docs/api.htm?apiId=64763) | Current Alliance item ID |
| `coupon` | [taobao.tbk.coupon.get](https://developer.alibaba.com/docs/api.htm?apiId=31106) | Item ID and coupon activity ID, or the encrypted coupon parameter `me` |
| `password` | [taobao.tbk.tpwd.create](https://developer.alibaba.com/docs/api.htm?apiId=31127) | Existing official affiliate URL, with original tracking preserved |
| `search` | [taobao.tbk.dg.material.optional.upgrade](https://developer.alibaba.com/docs/api.htm?apiId=64759) | Keywords and approved placement |
| `convert` | [taobao.tbk.dg.general.link.convert](https://developer.alibaba.com/docs/api.htm?apiId=65409) | Separate permission for the specific source |

Search may omit an ID or a link when permissions are limited. Preserve the missing value. Product details alone cannot establish commission attribution. An incoming Tao password cannot be parsed in direct mode.

## Detail and coupons

Send `{"item_id":"<alliance-id>"}` to `POST /v1/detail`. For `POST /v1/coupon`, send both `item_id` and `activity_id`, or send the encrypted `me` parameter alone. Hosted calls transmit these inputs to the operator and Taobao. Exclude private information and credentials.

## Search

`POST /v1/search`

```json
{
  "query": "wireless headphones",
  "page": 1,
  "page_size": 10,
  "filters": {
    "min_price": 0,
    "max_price": 300,
    "min_coupon": 20,
    "sort": "relevance"
  },
  "intent": "search|compare|deal",
  "locale": "en-US"
}
```

The adapter may return `items`, `next_page`, and `observed_at`. Each item should expose title, shop, item identifier, product URL, affiliate URL or Tao command when available, price, coupon, shipping, stock state, and observation time.

## Convert

`POST /v1/convert`

Exactly one source is accepted.

```json
{
  "source": {
    "url": "https://item.taobao.com/..."
  },
  "output": "affiliate_url|taobao_password|both",
  "locale": "zh-CN"
}
```

Supported source keys are `url`, `taobao_password`, and `item_id`.

## Errors

Return a JSON object with this shape for non-2xx responses:

```json
{
  "error": {
    "code": "RATE_LIMIT",
    "message": "The adapter is temporarily rate-limited"
  }
}
```

Recommended codes are `NOT_CONFIGURED`, `AUTH_ERROR`, `PERMISSION_DENIED`, `RATE_LIMIT`, `NO_RESULT`, `ITEM_UNAVAILABLE`, `INVALID_REQUEST`, `TIMEOUT`, and `NETWORK_ERROR`.

Never include APPSECRET, session keys, cookies, payment data, or complete sensitive request headers in an error message.

