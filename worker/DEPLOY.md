# Telegram + Cloudflare Workers Free deployment

Run `Connect-TelegramCloudflare.ps1` in PowerShell from the repository's `worker` directory. It prompts for confirmation that the account uses Workers Free, authorizes Wrangler with Cloudflare if needed, obtains the bot username and private chat IDs, creates Workers KV, writes the Git-ignored `wrangler.local.toml`, deploys the Worker, stores secrets through Wrangler stdin, checks the public JSON/Agent API, and registers the webhook.

The script never edits the tracked `wrangler.toml`, never puts secrets in command arguments or shell history, and never contacts GitHub. It does not enable cron by default. Telegram API calls use the entered token only in process memory; failures are reported without printing token-bearing request URLs.

```powershell
Set-Location -LiteralPath '<repo>\worker'
.\Connect-TelegramCloudflare.ps1
```

Send `/start` to the bot in a private chat when prompted. The setup lists private chat IDs only; choose at most 20 IDs. In the newly deployed private chat, test `/start`, `/help`, `/status`, `/rate`, `/watch add`, `/watch list`, `/watch target`, `/watch pause`, `/watch resume`, and `/watch remove`. The Worker allows at most five stored watches per chat.

Only after the commands and API smoke tests pass, the owner can explicitly enable a six-hour cron:

```powershell
.\Connect-TelegramCloudflare.ps1 -EnableSchedule
```

The script asks for `COMMANDS-PASS` before writing a cron trigger and redeploying. Each scheduled pass handles at most 20 allowlisted private chats, sends at most one notification per chat per pass, and caps delivery at five per chat per UTC day. If more than 20 chat records exist, scheduled delivery stops rather than growing KV usage silently. Event keys expire after one year.

## Free-plan quota guardrails

Cloudflare's current published Workers Free limits are 100,000 Worker requests/day, 10 ms CPU/request, and 5 Cron Triggers per account. Workers KV Free includes 100,000 reads/day, 1,000 writes/day, 1,000 deletes/day, 1,000 list operations/day, and 1 GB stored data. Daily KV limits reset at 00:00 UTC; exceeding a Free limit rejects operations. Confirm the account is actually on Workers Free before running the setup script. The script intentionally caps subscriptions/delivery below the KV write allowance; unrelated Cloudflare usage in the same account still counts against account quotas.

## Telegram details

The setup uses `getMe`, `getWebhookInfo`, `getUpdates`, `setMyCommands`, and `setWebhook` with only `message` updates and `max_connections=5`. `getUpdates` and webhooks are mutually exclusive. If an existing webhook is configured, the script stops unless the owner types `REPLACE`; pending updates are not dropped. The Worker checks the webhook secret header and `FX_ALLOWED_CHAT_IDS`; watch management works only in private chats.

The setup does not buy an account plan, create a paid product, set up another billing resource, or turn on notifications before the optional post-acceptance cron step. Cloudflare and Telegram account authorization remain owner actions; no token is requested in chat.
