# Security policy

Do not report or commit APPKEY, APPSECRET, session keys, cookies, access tokens, payment details, addresses, or private order data.

Configure secrets through the host environment or a secret manager. Report suspected credential exposure privately to the repository owner and rotate the affected credential immediately.

The hosted API is public and does not use caller authentication. In-memory request limits reset on restarts and Render Free wake-ups. Do not treat the free single-process configuration as a durable quota or production abuse protection. Monitor outbound requests and Alliance API usage. Keep `TAOBAO_APP_SECRET` only in Render's secret environment settings.
