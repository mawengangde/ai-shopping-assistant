# Changelog

## 0.2.0 - 2026-12-18

- Added a public, read-only JSON API service and Render Free Blueprint.
- Added body-size, page-size, per-address, and in-memory daily request limits.
- Connected hosted detail and coupon queries and extended the default hosted timeout to 90 seconds.

## 0.1.0 - 2026-12-18

- Added the portable `ai-shopping-assistant` skill.
- Added the read-only HTTPS adapter client.
- Added multilingual triggers, affiliate disclosure, compliance rules, and mock tests.
- Added direct Taobao TOP API mode for item details, coupon lookup, and Tao password generation.
- Added a local `python -m scripts.taobao_cli` smoke client.
- Fixed direct TOP password routing, coupon parameters and nested search/detail records.
- Added a masked Windows test window and offline regression tests. The direct coupon command now takes an item ID and a coupon ID.
