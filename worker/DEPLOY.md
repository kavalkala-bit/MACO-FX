# FX-05 · Telegram setup (free tier)

The Worker and Mini App are ready to deploy. No bot token, chat ID, webhook secret, Cloudflare account, or bot username is committed. The Mini App is the existing GitHub Pages app; `/start` and `/fx` give a Telegram Web App button in private chats and a regular link elsewhere. The web app does not use Telegram identity or accept financial operations, so no client-supplied `initData` is trusted.

## One-time owner setup

1. In Telegram, create/select the bot with `@BotFather` and keep its token private. Copy the bot's public username into `worker/wrangler.toml` as `BOT_USERNAME` (without `@`).
2. In PowerShell, enter this repository's `worker` directory. Install/use Wrangler through `npx wrangler`; it is free software. If Cloudflare is not already authorized, `npx wrangler login` opens Cloudflare's own sign-in flow. No paid plan is needed; stay on Workers Free. The current published limits are documented at <https://developers.cloudflare.com/workers/platform/limits/>.
3. Deploy the Worker, then set each secret through Wrangler's interactive prompt. Never put secret values in Git, a command argument, or a chat:

```powershell
npx wrangler deploy
npx wrangler secret put TELEGRAM_BOT_TOKEN
npx wrangler secret put WEBHOOK_SECRET
npx wrangler secret put FX_ALLOWED_CHAT_IDS
```

`WEBHOOK_SECRET` must contain only letters, digits, `_` or `-`. `FX_ALLOWED_CHAT_IDS` is a comma-separated allowlist; start with the owner's private chat ID. Before enabling the webhook, send the bot a message and retrieve that ID from `getUpdates` using a local PowerShell process that reads the token interactively. Do not publish the returned update JSON; it contains chat information. Once a webhook is active, Telegram disables `getUpdates` until the webhook is removed.

4. Set the Telegram webhook to `https://<your-worker-subdomain>/telegram` with Bot API `setWebhook`, sending `secret_token` equal to the `WEBHOOK_SECRET` value and `allowed_updates=["message"]`. Use a local secure prompt or a password manager; never paste the token into chat, a URL in a browser, or a shell command saved to history. Telegram verifies the secret in `X-Telegram-Bot-Api-Secret-Token` on each delivery.
5. In a private chat, send `/start`; check the inline “Открыть MACO FX” button launches the HTTPS Mini App. `/status`, `/help`, and `/rate` are available to allowlisted chats. In groups the button is a link; use `/rate` only in a private chat because the amount is visible in chat history.

This project does not configure BotFather or Cloudflare remotely. Those account-bound actions require the owner to authenticate and enter the secrets locally. The Worker fails closed unless the webhook secret, bot token, app URL, and chat allowlist are present.
