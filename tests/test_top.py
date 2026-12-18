"""All calls here stop at a fake HTTPS transport."""
import hmac
import io
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch, MagicMock
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import taobao_cli
from scripts.taobao_affiliate_client import AffiliateClient, AdapterError
from scripts.taobao_top_client import TaobaoTopClient


LINK = "https://s.click.taobao.com/sample?e=A%2B1&b=2"
ITEM = {
    "item_id": "sample-X",
    "item_basic_info": {"title": "耳机", "shop_title": "示例店"},
    "publish_info": {"click_url": "//s.click.taobao.com/sample"},
    "price_promotion_info": {
        "zk_final_price": "89.90", "final_promotion_price": "69.90",
        "final_promotion_path_list": {"final_promotion_path_map_data": [
            {"promotion_title": "商品券", "promotion_fee": "20", "promotion_id": "voucher-X"},
        ]},
    },
}
SEARCH = "tbk_dg_material_optional_upgrade_response"
DETAIL = "tbk_item_info_upgrade_get_response"


class DirectTests(unittest.TestCase):
    def setUp(self):
        env = {"TAOBAO_APP_KEY": "test", "TAOBAO_APP_SECRET": "demo-key", "TAOBAO_ADZONE_ID": "123"}
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.open = self.enterContext(patch("scripts.taobao_top_client.urlopen"))
        self.client = AffiliateClient.from_env()

    def reply(self, data):
        response = MagicMock(status=200)
        response.read.return_value = json.dumps(data).encode()
        self.open.return_value.__enter__.return_value = response

    def params(self):
        req = self.open.call_args.args[0]
        self.assertEqual(req.full_url, "https://eco.taobao.com/router/rest")
        self.assertEqual(req.get_method(), "POST")
        self.assertNotIn(b"demo-key", req.data)
        return {k: v[0] for k, v in parse_qs(req.data.decode()).items()}

    def test_password_cli_calls_only_tpwd(self):
        self.reply({"tbk_tpwd_create_response": {"data": {"model": "test model"}}})
        with patch.object(sys, "argv", ["cli", "password", LINK]), patch("sys.stdout", new_callable=io.StringIO) as out:
            status = taobao_cli.main()
        self.assertEqual(self.params()["method"], "taobao.tbk.tpwd.create")
        self.assertEqual(self.params()["url"], LINK)
        self.assertEqual(self.open.call_count, 1)
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out.getvalue())["taobao_password"], "test model")

    def test_password_rejects_missing_or_unsafe_input(self):
        for url in ("", "http://s.click.taobao.com/x", "https://s.click.taobao.com.example.org/abc",
                    "https://item.taobao.com/item.htm?id=123", "https://s.click.taobao.com@other.example/x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.client.password(url)
        self.open.assert_not_called()

    def test_no_fake_password(self):
        self.reply({"tbk_tpwd_create_response": {"data": {}}})
        with self.assertRaisesRegex(AdapterError, "NO_TAO_PASSWORD"):
            self.client.password(LINK)

    def test_coupon_detail_permission(self):
        self.reply({"tbk_coupon_get_response": {"data": {"coupon_amount": "10.00","coupon_start_fee":"30"}}})
        result = self.client.coupon("sample-X", activity_id="voucher-X")
        self.assertEqual(self.params()["method"], "taobao.tbk.coupon.get")
        self.assertEqual(self.params()["item_id"], "sample-X")
        self.assertEqual(self.params()["activity_id"], "voucher-X")
        self.assertEqual(result["coupon_amount"], "10.00")

    def test_coupon_must_have_both_ids(self):
        with self.assertRaises(ValueError):
            self.client.coupon("sample-X")
        self.open.assert_not_called()

    def test_search_handles_nested_results_and_signed_filters(self):
        self.reply({SEARCH: {"total_results": 10, "result_list": {"map_data": [ITEM]}}})
        result = self.client.search("耳机 + USB", max_price=300, sort="price_asc", locale="zh-CN")
        self.assertEqual(len(result["items"]), 1)
        item = result["items"][0]
        self.assertEqual(item["affiliate_url"], "https://s.click.taobao.com/sample")
        self.assertEqual(item["coupon_id"], "voucher-X")
        self.assertEqual(item["coupon_amount"], "20")
        self.assertEqual(item["final_price"], "69.90")
        self.assertEqual(result["total_results"], 10)
        p = self.params()
        self.assertEqual(p["q"], "耳机 + USB")
        self.assertEqual(p["end_price"], "300")
        self.assertEqual(p["adzone_id"], "123")
        self.assertNotIn("language", p)
        self.assertEqual(p["sort"], "final_promotion_price_asc")
        self.assertEqual(p["sign_method"], "hmac")
        signed = p.pop("sign")
        raw = "".join(k + p[k] for k in sorted(p))
        self.assertEqual(signed, hmac.digest(b"demo-key", raw.encode(), "md5").hex().upper())

    def test_no_link_or_id_does_not_invent_one(self):
        self.reply({SEARCH: {"result_list": {"map_data": [{"item_basic_info": {"title": "耳机"}}]}}})
        item = self.client.search("耳机")["items"][0]
        self.assertIsNone(item["affiliate_url"])
        self.assertIsNone(item["item_id"])

    def test_no_results(self):
        self.reply({SEARCH: {"total_results": 0}})
        self.assertEqual(self.client.search("耳机")["items"], [])

    def test_detail_uses_first_record_only(self):
        self.reply({DETAIL: {"results": {"tbk_item_detail": [ITEM]}}})
        item = self.client.detail("sample-X")
        self.assertEqual(self.params()["method"], "taobao.tbk.item.info.upgrade.get")
        self.assertNotIn("promotion_type", self.params())
        self.assertEqual(item["shop_name"], "示例店")
        self.assertEqual(item["price"], "89.90")
        self.assertEqual(item["final_price"], "69.90")

    def test_empty_detail_is_not_success(self):
        self.reply({DETAIL: {"results": {"tbk_item_detail": []}}})
        with self.assertRaisesRegex(AdapterError, "NO_RESULT"):
            self.client.detail("sample-X")

    def test_permission_error_does_not_print_private_data(self):
        self.reply({"error_response": {"code": 11, "sub_code": "isv.permission-api-package-limit",
                                       "sub_msg": "demo-key " + LINK}})
        with self.assertRaises(AdapterError) as exc:
            self.client.search("耳机")
        self.assertEqual(exc.exception.code, "PERMISSION_DENIED")
        self.assertNotIn("demo-key", str(exc.exception))
        self.assertNotIn(LINK, str(exc.exception))

    def test_unexpected_payload(self):
        self.reply({"unrelated": {}})
        with self.assertRaisesRegex(AdapterError, "INVALID_RESPONSE"):
            self.client.search("耳机")

    def test_local_checker_uses_coupon_parameter_and_only_reports_status(self):
        import runpy
        check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "本机联调.pyw"))["check"]
        reports = []
        with patch.object(TaobaoTopClient, "_call", side_effect=[
            {"tbk_tpwd_create_response": {"data": {"model": "hidden"}}},
            {DETAIL: {"results": {"tbk_item_detail": [{"item_id": "sample-X", "item_basic_info": {"title": "手机壳"}}]}}},
            {"tbk_coupon_get_response": {"data": {"coupon_amount": "3.00"}}},
        ]) as api:
            check(self.client, "https://uland.taobao.com/coupon/edetail?e=a%2Bb%3D",
                  "sample-X", "", "", lambda *args: reports.append(args))
            self.assertEqual(reports, [("password", "OK"), ("detail", "OK"), ("coupon", "OK")])
            self.assertEqual(api.call_args.args, ("taobao.tbk.coupon.get", {"me": "a+b="}))

    def test_reject_unknown_gateway(self):
        with self.assertRaises(ValueError):
            TaobaoTopClient("test", "dummy", "123", api_url="https://example.org/")
        self.open.assert_not_called()

    def test_conversion_is_separate_from_password(self):
        self.reply({"tbk_dg_general_link_convert_response": {"data": {
            "material_url_list": {"material_url_list": [{"link_info_dto": {"cps_long_url": LINK}}]}}}})
        source = "https://item.taobao.com/item.htm?id=123"
        result = self.client.convert(url=source, output="affiliate_url")
        self.assertEqual(result["affiliate_url"], LINK)
        self.assertEqual(self.params()["material_list"], source)
        self.assertNotIn("material_url", self.params())

    def test_conversion_permission_in_row_precedes_link(self):
        self.reply({"tbk_dg_general_link_convert_response": {"data": {
            "item_url_list": {"item_url_list": [{"code": 1001, "link_info_dto": {"cps_short_url": LINK}}]}}}})
        with self.assertRaisesRegex(AdapterError, "PERMISSION_DENIED"):
            self.client.convert(item_id="sample-X")
        self.assertEqual(self.open.call_count, 1)

    def test_auth_failure_stops_remaining_calls(self):
        import runpy
        check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "本机联调.pyw"))["check"]
        self.reply({"error_response": {"code": 25, "msg": "invalid signature"}})
        status = []
        with self.assertRaisesRegex(AdapterError, "AUTH_ERROR"):
            check(self.client, LINK, "sample-X", "coupon-X", "", lambda *args: status.append(args))
        self.assertEqual(status, [("password", "AUTH_ERROR")])
        self.assertEqual(self.open.call_count, 1)

    def test_no_config(self):
        del os.environ["TAOBAO_APP_SECRET"]
        with self.assertRaisesRegex(AdapterError, "NOT_CONFIGURED"):
            AffiliateClient.from_env()
        self.open.assert_not_called()

    def test_timestamp_in_beijing(self):
        actual = datetime.strptime(TaobaoTopClient._timestamp(), "%Y-%m-%d %H:%M:%S")
        now = datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)
        self.assertLess(abs((now - actual).total_seconds()), 5)
