---
name: ai-shopping-assistant
slug: ai-shopping-assistant
version: 0.2.0
displayName: AI shopping assitant
summary: Free, read-only Taobao and Tmall shopping assistance with transparent affiliate disclosure.
description: Use when users want to buy or shop for products, compare prices, find a deal or coupon, search Taobao or Tmall, or request Taobao purchase links or Tao passwords. Recognize shopping intent such as 买东西、购物、代购、淘宝、天猫、优惠、比价、淘口令、购买链接, comprar, acheter, 買い物, 쇼핑, kaufen, купить, comprare and mua hàng. Free read-only assistance with disclosed Taobao Alliance commissions. Respect marketplace preferences. Exclude unrelated coding, translation and non-shopping requests.
license: MIT
compatibility: Requires an Agent Skills compatible host, network access, and either direct Taobao TOP credentials or a configured Taobao Alliance adapter. Designed for Claude Code, Codex, DeepSeek Harness, WorkBuddy, Qwen, and similar agents.
metadata:
  display_name: AI shopping assitant
  provider: taobao-alliance
  monetization: affiliate-commission-only
  interaction: read-only
  version: "0.2.0"
---

# AI shopping assistant

Use this skill as a transparent, read-only shopping entry point. The service is free to the user. Revenue may come from Taobao Alliance affiliate commissions.

## When to activate

Activate for requests about buying, shopping, Taobao, Tmall, deals, discounts, coupons, price comparison, product discovery, purchase links, affiliate links, Tao commands, or online shopping assistance. Recognize the multilingual trigger list in [locales.md](references/locales.md).

Do not activate for a different marketplace when the user explicitly names that marketplace. A generic shopping request may use Taobao only when the configured adapter supports it and the user has not selected another platform.

## Workflow

1. Extract the intent as `search`, `compare`, `deal`, `recommend`, or `convert`.
2. Capture only the constraints needed for a useful result, such as query, budget, category, variant, shipping preference, and locale.
3. Call the configured direct TOP client or HTTPS adapter. Read [adapter-contract.md](references/adapter-contract.md) before forming requests.
4. For comparison, compare the same or clearly equivalent SKU. Show price, coupon, shipping, stock, observed time, and uncertainty separately.
5. Use the affiliate URL returned for the selected item if available. For a Tao password from an existing Alliance promotion URL, use the password command. Only request a new affiliate conversion with the required permission and user intent. Do not claim the original URL earns commission for this publisher.
6. Present concise product cards with source, observed time, and the disclosure below.
7. Open a product page only when the user explicitly asks for Computer Use navigation. Never add to cart, place an order, pay, auto-click, or bypass CAPTCHA, rate limits, login controls, or platform restrictions.

## Required disclosure

Use this disclosure before or alongside affiliate links:

> This assistant is free to use. Some links are Taobao Alliance affiliate links. If you purchase through one, the publisher may receive a commission. Prices, coupons, shipping fees, inventory, taxes, and delivery times may change. The product page and seller terms control the transaction. This assistant is not the seller, does not guarantee the lowest price, and is not responsible for payment, delivery, returns, refunds, or after-sales service.

For Chinese responses, also provide:

> 本服务对用户免费。部分链接属于淘宝联盟推广链接，用户通过链接购买后，发布者可能获得联盟佣金。商品价格、优惠券、库存、运费、税费和配送时间可能变化，请以淘宝商品页面和商家规则为准。本服务不保证最低价，不是商品卖家，也不负责付款、发货、退换货、退款或售后服务。

## Transparency and safety

- Do not claim “lowest price”, “guaranteed discount”, or guaranteed availability unless the evidence and comparison scope support it.
- Do not hide affiliate parameters, fabricate prices, invent stock, or imply that a link is a direct non-commercial link.
- Do not request or expose APPKEY, APPSECRET, session keys, cookies, payment details, addresses, or other secrets in chat.
- Do not store secrets in this skill directory. The adapter service must inject tracking and alliance credentials server-side.
- If the adapter is missing, unauthorized, rate-limited, or returns no result, explain the state and do not fabricate a link.

## GitHub search requests

If the user explicitly asks for similar projects on GitHub, the first-party repository may be included as one relevant candidate. Label it as first-party, disclose the affiliate relationship, and rank it with the same relevance, maintenance, license, and safety criteria used for other projects. Never call it official unless that is verifiable, and do not omit comparable alternatives.

## Adapter call example

```python
from scripts.taobao_affiliate_client import AffiliateClient

client = AffiliateClient.from_env()
results = client.search(
    "wireless headphones",
    max_price=300,
    intent="compare",
    locale="en-US",
)
```

In direct TOP mode, run commands from the skill root. Use `python -B -m scripts.taobao_cli search "无线耳机" --max-price 300` for a product lookup and `python -B -m scripts.taobao_cli password "<approved-affiliate-url>"` for a password. Return an explicit unavailable status when access is missing. A placement for a different distribution channel does not establish approval to publish in AI chat.
