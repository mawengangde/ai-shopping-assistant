# AI shopping assistant

`ai-shopping-assistant` is an Agent Skills compatible, read-only shopping skill. Its public display alias is **AI shopping assitant**.

It helps an agent search Taobao and Tmall products, compare visible offers, identify coupons, and generate Taobao Alliance affiliate URLs or Tao commands through a configured adapter.

The service is free to users. Some generated links may be affiliate links and the publisher may receive a Taobao Alliance commission. The skill must disclose this relationship and must not promise the lowest price or hide material conditions.

## Supported hosts

The package follows the portable `SKILL.md` format and is intended for Claude Code, Codex, DeepSeek Harness, WorkBuddy, Qwen, and similar Agent Skills hosts. Host installation paths vary. Copy or clone this directory into the host's skills directory and restart or refresh the host's skill index when required.

## Quick start

1. Configure a hosted adapter or direct TOP mode without putting credentials in this repository.
2. For hosted mode, set `TAOBAO_ADAPTER_BASE_URL` and, if required, `TAOBAO_ADAPTER_TOKEN`. For direct TOP mode, set `TAOBAO_APP_KEY`, `TAOBAO_APP_SECRET`, and `TAOBAO_ADZONE_ID` in the runtime environment.
3. Install this directory as `ai-shopping-assistant`.
4. Test with a request such as `Compare Taobao wireless headphones under ¥300 and show affiliate links.`

## Public API

The Render service exposes a read-only JSON API. Skill users do not send Taobao credentials.

| Route | Purpose |
| --- | --- |
| `GET /healthz` | Health check |
| `POST /v1/search` | Search promotion materials |
| `POST /v1/detail` | Look up an Alliance item |
| `POST /v1/coupon` | Look up a coupon |
| `POST /v1/convert` | Convert a source or create a Tao password, subject to enabled permissions |

The API limits request bodies to 16 KiB and page size to 10. In-memory per-address and daily limits reset when the process restarts. Render Free sleeps after 15 minutes without traffic and can take about a minute to wake. This free configuration is for trying the service, not reliable public production traffic. See [Render Free limitations](https://render.com/docs/free).

### Deploy on Render

1. [Deploy this repository to Render](https://render.com/deploy?repo=https://github.com/mawengangde/ai-shopping-assistant) and review the Free web service before creating it.
2. Check that the source is `mawengangde/ai-shopping-assistant` and the branch is `main`. Automatic deployments are off. Review updates before deploying manually.
3. Enter `TAOBAO_APP_KEY`, `TAOBAO_APP_SECRET`, and `TAOBAO_ADZONE_ID` in the Render dashboard environment settings. Never put them in GitHub or `render.yaml`.
4. After deployment, check `https://<service>.onrender.com/healthz`.
5. Set the verified HTTPS service URL as `TAOBAO_ADAPTER_BASE_URL` on the skill host only. Leave `TAOBAO_ADAPTER_TOKEN` empty. A healthy service still needs a successful business request to confirm Alliance access. Never set the adapter URL on the server itself.

This repository is deployable source. No public endpoint is bundled yet. Search needs the upgraded product material permission and general link conversion needs separate approval. Confirm that your approved placement covers your distribution channel before serving affiliate links.

The API is public and has no caller token. In-memory limits are best-effort safeguards, not durable spending caps. Monitor Render and Taobao Alliance usage. Stop the service if traffic is unexpected.

### Local test on Windows

Use Python 3.11 or later with Tk. From the skill folder, double-click `本机联调.pyw`, or run `python -B 本机联调.pyw`. Enter the application credentials only in the local form. The app signs requests locally and sends them to the official HTTPS gateway. It does not save credentials. The console reports operation names and status codes only.

- To test Tao password creation, supply an existing Taobao Alliance promotion URL. No link conversion is needed.
- To look up an item, supply a current Alliance item ID. For coupon details use its activity ID, or try an eligible Alliance coupon link. An expired sample can fail even when the credentials are valid.
- Leave the search box empty until the product material permission is granted. Search needs the last segment of a PID belonging to the approved placement. Verify the actual distribution channel before publishing links.
- An OK result validates an API response only. No clicks, transactions, attribution or payouts are tested.

**本地操作**　双击 `本机联调.pyw`，在本机填写密钥和测试样本，点“开始测试”。搜索权限未通过时请留空搜索词。窗口只汇报结果，关窗后再次使用需要重新输入密钥。

### Command line

Run these examples from the skill root with the runtime environment already configured. Keep credentials out of commands, transcripts and files. Direct mode requires an empty `TAOBAO_ADAPTER_BASE_URL`. Use the form above to avoid putting promotion URLs into shell history.

```powershell
python -B -m scripts.taobao_cli detail "<alliance-item-id>"
python -B -m scripts.taobao_cli coupon "<alliance-item-id>" "<coupon-activity-id>"
python -B -m scripts.taobao_cli password "<existing-alliance-promotion-url>"
python -B -m scripts.taobao_cli search "无线耳机" --max-price 300
```

Run the offline test suite with `python -B -m unittest discover -s tests -v`.

## Repository layout

- `SKILL.md` contains activation, workflow, disclosure, and safety rules.
- `scripts/taobao_affiliate_client.py` contains the dependency-free HTTPS adapter client.
- `references/adapter-contract.md` defines the JSON contract.
- `references/compliance.md` contains disclosure and safety rules.
- `references/locales.md` contains multilingual trigger terms.
- `tests/` contains local mock tests.

## License

MIT. See `LICENSE`.
