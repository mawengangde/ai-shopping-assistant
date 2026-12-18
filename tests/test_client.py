import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.taobao_affiliate_client import AffiliateClient, AdapterError


class FakeTransport:
    def __init__(self, status=200, payload=None):
        self.status = status
        self.payload = payload or {}
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({
            "method": method,
            "url": url,
            "headers": headers,
            "body": json.loads(body),
            "timeout": timeout,
        })
        return self.status, json.dumps(self.payload).encode("utf-8")


class AffiliateClientTests(unittest.TestCase):
    def test_search_sends_user_query_without_tracking_secrets(self):
        transport = FakeTransport(payload={"items": [{"item_id": "1"}]})
        client = AffiliateClient(
            "https://adapter.example",
            token="secret-token",
            transport=transport,
        )

        result = client.search("wireless headphones", page=2, page_size=5, max_price=300)

        self.assertEqual(result["items"][0]["item_id"], "1")
        self.assertEqual(transport.calls[0]["method"], "POST")
        self.assertEqual(transport.calls[0]["url"], "https://adapter.example/v1/search")
        self.assertEqual(transport.calls[0]["body"]["query"], "wireless headphones")
        self.assertEqual(transport.calls[0]["body"]["page"], 2)
        self.assertEqual(transport.calls[0]["body"]["filters"]["max_price"], 300)
        self.assertNotIn("secret-token", json.dumps(transport.calls[0]["body"]))

    def test_convert_requires_one_supported_source(self):
        client = AffiliateClient("https://adapter.example", transport=FakeTransport())
        with self.assertRaises(ValueError):
            client.convert(output="both")

    def test_non_success_response_has_safe_error(self):
        transport = FakeTransport(status=429, payload={"error": {"code": "RATE_LIMIT", "message": "slow down"}})
        client = AffiliateClient("https://adapter.example", transport=transport)
        with self.assertRaises(AdapterError) as raised:
            client.search("tea")
        self.assertEqual(raised.exception.code, "RATE_LIMIT")
        self.assertNotIn("secret-token", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
