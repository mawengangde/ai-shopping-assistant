import json
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import api_server


class FakeClient:
    calls = []

    def search(self, query, **kwargs):
        self.calls.append(("search", query, kwargs))
        return {"items": [{"item_id": "demo"}]}

    def detail(self, item_id):
        self.calls.append(("detail", item_id))
        return {"item_id": item_id}

    def coupon(self, item_id, activity_id="", *, me=""):
        self.calls.append(("coupon", item_id, activity_id, me))
        return {"coupon_amount": "2"}

    def convert(self, **kwargs):
        self.calls.append(("convert", kwargs))
        return {"affiliate_url": "https://example.test/affiliate"}


class APIServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), api_server.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        api_server.GATE = api_server.RequestGate(100, 100)
        FakeClient.calls = []
        self.client_patch = patch.object(api_server.AffiliateClient, "from_env", return_value=FakeClient())
        self.client_patch.start()
        self.addCleanup(self.client_patch.stop)

    def post(self, path, payload, headers=None):
        raw = json.dumps(payload).encode()
        request = Request(self.base + path, data=raw, headers={"Content-Type": "application/json", **(headers or {})})
        with urlopen(request, timeout=3) as response:
            return response.status, response.headers, json.loads(response.read())

    def test_health_has_no_credentials_and_cors(self):
        with urlopen(self.base + "/healthz", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), {"status": "ok"})
            self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")
        self.assertEqual(FakeClient.calls, [])

    def test_search_calls_client_with_bounded_page(self):
        status, _, body = self.post("/v1/search", {"query": "耳机", "page_size": 3, "filters": {"max_price": 200}})
        self.assertEqual(status, 200)
        self.assertEqual(body["items"][0]["item_id"], "demo")
        self.assertEqual(FakeClient.calls[0][0], "search")
        self.assertEqual(FakeClient.calls[0][2]["max_price"], 200)

    def test_detail_coupon_convert_routes(self):
        self.assertEqual(self.post("/v1/detail", {"item_id": "x"})[0], 200)
        self.assertEqual(self.post("/v1/coupon", {"item_id": "x", "activity_id": "y"})[0], 200)
        self.assertEqual(self.post("/v1/convert", {"source": {"url": "https://s.click.taobao.com/x"}})[0], 200)
        self.assertEqual([call[0] for call in FakeClient.calls], ["detail", "coupon", "convert"])

    def test_invalid_json_fields_and_route(self):
        with self.assertRaises(HTTPError) as bad:
            self.post("/v1/search", {"query": "x", "page_size": 11})
        self.assertEqual(bad.exception.code, 400)
        with self.assertRaises(HTTPError) as route:
            self.post("/v1/order", {})
        self.assertEqual(route.exception.code, 404)

    def test_keyless_client_over_http(self):
        client = api_server.AffiliateClient(self.base)
        self.assertEqual(client.detail("sample")["item_id"], "sample")
        self.assertEqual(client.coupon("sample", "voucher")["coupon_amount"], "2")
        self.assertEqual(client.search("耳机")["items"][0]["item_id"], "demo")
        client.password("https://s.click.taobao.com/sample")
        self.assertEqual(FakeClient.calls[-1][1]["output"], "taobao_password")

    def test_ip_limit(self):
        api_server.GATE = api_server.RequestGate(100, 1)
        self.post("/v1/detail", {"item_id": "sample"})
        with self.assertRaises(HTTPError) as limited:
            self.post("/v1/detail", {"item_id": "sample"})
        self.assertEqual(limited.exception.code, 429)
        self.assertEqual(json.loads(limited.exception.read())["error"]["code"], "RATE_LIMIT")
        self.assertEqual(len(FakeClient.calls), 1)

    def test_daily_limit_stops_calls(self):
        api_server.GATE = api_server.RequestGate(1, 10)
        self.assertEqual(self.post("/v1/search", {"query": "x"})[0], 200)
        with self.assertRaises(HTTPError) as limited:
            self.post("/v1/search", {"query": "y"})
        self.assertEqual(limited.exception.code, 429)
        self.assertEqual(json.loads(limited.exception.read())["error"]["code"], "DAILY_LIMIT")
        self.assertEqual(len(FakeClient.calls), 1)

    def test_oversized_request_is_rejected_before_client(self):
        request = Request(self.base + "/v1/search", data=b"x" * (api_server.MAX_BODY_BYTES + 1),
                          headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as rejected:
            urlopen(request, timeout=3)
        self.assertEqual(rejected.exception.code, 413)
        self.assertEqual(FakeClient.calls, [])


if __name__ == "__main__":
    unittest.main()
