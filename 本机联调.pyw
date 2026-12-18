"""Interactive local TOP check. The only console output is a status per operation."""
import os
import sys
import tkinter as tk
from tkinter import ttk
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
from scripts.taobao_affiliate_client import AffiliateClient, AdapterError
from scripts.taobao_top_client import TaobaoTopClient


def check(client, url, item_id, activity_id, keyword, report):
    def run(name, action):
        try:
            result = action()
        except AdapterError as error:
            report(name, error.code)
            if error.code in {"AUTH_ERROR", "TIME_ERROR", "NETWORK_ERROR", "TIMEOUT", "RATE_LIMIT"}:
                raise
        except ValueError:
            report(name, "INPUT_ERROR")
        else:
            report(name, "OK" if result else "NO_RESULT")
            return result
        return None

    if url:
        run("password", lambda: client.password(url).get("taobao_password"))
    if keyword:
        result = run("search", lambda: client.search(keyword, page_size=3, intent="deal")["items"])
        if result and not item_id:
            match = next((row for row in result if row.get("item_id")), {})
            item_id = match.get("item_id")
            activity_id = match.get("coupon_id")
            if not url and match.get("affiliate_url"):
                run("password", lambda: client.password(match["affiliate_url"]).get("taobao_password"))
    if item_id:
        item_id = str(item_id)
        item = run("detail", lambda: client.detail(item_id))
        if item and not activity_id:
            activity_id = item.get("coupon_id")
    if item_id and activity_id:
        run("coupon", lambda: client.coupon(item_id, str(activity_id)))
    elif url and urlsplit(url).hostname == "uland.taobao.com":
        # The coupon-only API accepts an encrypted voucher parameter. It may have expired.
        query = parse_qs(urlsplit(url).query)
        token = (query.get("me") or query.get("e") or [""])[0]
        if token:
            run("coupon", lambda: client.coupon(me=token))
        else:
            report("coupon", "SKIPPED")
    elif item_id:
        report("coupon", "SKIPPED")


def main():
    win = tk.Tk()
    win.title("淘宝联盟 · 本机联调")
    win.resizable(False, False)
    box = ttk.Frame(win, padding=20)
    box.grid()
    ttk.Label(box, text="测试淘宝联盟接口", font=("Microsoft YaHei UI", 14, "bold")).grid(
        row=0, column=0, columnspan=2, sticky="w")
    ttk.Label(box, text="仅请求 eco.taobao.com。密钥只在本机签名，不保存。不会下单或发送推广。",
              padding=(0, 8, 0, 12)).grid(row=1, column=0, columnspan=2, sticky="w")
    fields = {}
    for n, (key, label) in enumerate([
        ("APP_KEY", "App Key"), ("SECRET", "App Secret"),
        ("LINK", "联盟推广链接"), ("ITEM", "联盟商品 ID"),
        ("COUPON", "券 ID（可选）"), ("ADZONE_ID", "推广位 ID（搜索用）"),
        ("QUERY", "搜索词（获批后填）"),
    ], 2):
        ttk.Label(box, text=label).grid(row=n, column=0, padx=(0, 16), sticky="w")
        field = ttk.Entry(box, width=47, show="●" if key == "SECRET" else "", exportselection=False)
        field.grid(row=n, column=1, pady=4, ipady=3)
        if key != "SECRET":
            field.insert(0, os.environ.get("TAOBAO_TEST_" + key, ""))
        fields[key] = field
    status = tk.StringVar(value="填写 App Key、App Secret，再选填推广链接、联盟商品 ID 或搜索词之一。")
    ttk.Label(box, textvariable=status, wraplength=490, justify="left", foreground="#195368").grid(
        row=9, column=0, columnspan=2, sticky="w", pady=12)
    names = {"password": "淘口令", "search": "商品搜索", "detail": "商品详情", "coupon": "查券"}
    messages = {"OK": "通过", "NO_RESULT": "无结果", "SKIPPED": "缺少券参数，跳过",
                "PERMISSION_DENIED": "权限不足", "INPUT_ERROR": "输入格式不符",
                "AUTH_ERROR": "请核对密钥", "TIME_ERROR": "请核对系统时间",
                "TIMEOUT": "超时", "NETWORK_ERROR": "网络连接失败", "RATE_LIMIT": "接口限流",
                "INVALID_RESPONSE": "响应异常", "TAOBAO_ERROR": "接口返回业务错误",
                "NO_TAO_PASSWORD": "未生成口令"}
    def start():
        def get(key):
            return fields[key].get().strip()

        def missing(key, hint):
            status.set(hint)
            fields[key].focus_set()

        if not get("APP_KEY"):
            return missing("APP_KEY", "缺少 App Key。请填写淘宝联盟应用概览中的应用编号。")
        if not get("SECRET"):
            return missing("SECRET", "缺少 App Secret。每次测试后会自动清空，请在此窗口重新输入。")
        if not (get("LINK") or get("ITEM") or get("QUERY")):
            return missing("LINK", "缺少测试样本。测试淘口令请粘贴联盟推广链接，查商品请填联盟商品 ID。")
        if get("QUERY") and not get("ADZONE_ID").isdigit():
            return missing("ADZONE_ID", "搜索需要推广位 ID。搜索权限未获批时，请清空搜索词。")
        client = AffiliateClient(top_client=TaobaoTopClient(get("APP_KEY"), get("SECRET"), get("ADZONE_ID")))
        fields["SECRET"].delete(0, "end")
        lines = []
        def report(name, code):
            lines.append(names[name] + "　" + messages.get(code, "请求失败"))
            if sys.stdout:
                print(name, code if code in messages else "FAILED", flush=True)
            status.set("\n".join(lines))
            win.update_idletasks()
        button.config(state="disabled")
        status.set("正在请求淘宝联盟，请稍候…")
        win.update_idletasks()
        try:
            check(client, get("LINK"), get("ITEM"), get("COUPON"), get("QUERY"), report)
        except AdapterError:
            pass  # A connection or signature failure has already been reported.
        except Exception:
            status.set("\n".join(lines + ["测试未完成，请检查输入及网络。"]))
            if sys.stdout:
                print("check FAILED", flush=True)
        finally:
            status.set(status.get() + "\n已清空 App Secret。再次测试请重新输入。")
            button.config(state="normal")
            if sys.stdout:
                print("check FINISHED", flush=True)
    button = ttk.Button(box, text="开始测试", command=start)
    button.grid(row=10, column=1, sticky="e", ipady=4)
    ttk.Button(box, text="关闭", command=win.destroy).grid(row=10, column=0, sticky="w", ipady=4)
    win.update_idletasks()
    x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
    y = max(0, (win.winfo_screenheight() - win.winfo_reqheight()) // 2)
    win.geometry(f"+{x}+{y}")
    win.attributes("-topmost", True)
    win.after(1200, lambda: win.attributes("-topmost", False))
    fields["SECRET" if fields["APP_KEY"].get() else "APP_KEY"].focus_set()
    if sys.stdout:
        print("window READY", flush=True)
    win.mainloop()


if __name__ == "__main__":
    main()
