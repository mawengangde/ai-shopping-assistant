"""Small local smoke client for the direct TOP integration.

Run from the skill root with ``python -m scripts.taobao_cli ...``. It reads
credentials only from environment variables and prints JSON responses.
"""

from __future__ import annotations

import argparse
import json
import sys

from scripts.taobao_affiliate_client import AffiliateClient, AdapterError


def main() -> int:
    parser = argparse.ArgumentParser(description="Test the AI shopping assistant Taobao integration")
    sub = parser.add_subparsers(dest="command", required=True)

    search = sub.add_parser("search", help="search promotion materials")
    search.add_argument("query")
    search.add_argument("--max-price", type=float)
    search.add_argument("--page-size", type=int, default=5)

    detail = sub.add_parser("detail", help="query a Taobao Alliance item detail")
    detail.add_argument("item_id")

    coupon = sub.add_parser("coupon", help="query one Alliance promotion coupon")
    coupon.add_argument("item_id", help="Alliance item ID")
    coupon.add_argument("activity_id", help="coupon activity ID")

    password = sub.add_parser("password", help="create a Tao password from an affiliate URL")
    password.add_argument("url")

    args = parser.parse_args()
    try:
        client = AffiliateClient.from_env()
        if args.command == "search":
            result = client.search(args.query, max_price=args.max_price, page_size=args.page_size)
        elif args.command == "detail":
            result = client.detail(args.item_id)
        elif args.command == "coupon":
            result = client.coupon(args.item_id, args.activity_id)
        else:
            result = client.password(args.url)
    except (AdapterError, ValueError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
