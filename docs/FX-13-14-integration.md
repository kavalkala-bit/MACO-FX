# FX-13 / FX-14 integration preparation

## Current state

- Browser observations remain local to the user's browser and can be exported as JSON.
- Telegram webhook processing and notification delivery remain inactive until the owner deploys the Worker and supplies secrets. No bot token, webhook secret, chat IDs, KV ID, or personal data is committed.
- `/watch add`, `/watch list`, `/watch remove`, `/watch pause`, `/watch resume`, and `/watch target` are implemented for private, allowlisted Telegram chats when the owner configures the `FX_KV` binding. A scheduled Worker job checks published snapshots and deduplicates event delivery using a year-long KV event key.
- Notification triggers cover route appearance/reappearance, best-route changes, a materially improved effective output rate, and changed transfer-condition history. Notifications state the amount, currencies, and indicative rate; the user must verify fees and availability at the provider.
- Movement permissions in a new watch default to false. The notification system never initiates a transfer or financial action.

## Owner setup (free tier; not activated by this repository)

Run `worker/Connect-TelegramCloudflare.ps1` from an interactive PowerShell session. It checks Cloudflare Wrangler access, obtains the bot username and private chat IDs, creates/reuses KV, writes the ignored `worker/wrangler.local.toml`, deploys the Worker, stores secrets through stdin, verifies all public Worker JSON and MACO Agent endpoints, checks invalid-input and webhook-secret rejection, sets Telegram commands, and registers the webhook. It does not edit tracked `worker/wrangler.toml` or perform GitHub authorization. Keep the bot token out of chat, files, and command history.

The setup stops with notifications unscheduled. Test `/start`, `/help`, `/status`, `/rate`, `/watch add`, `/watch list`, `/watch target ID RATE`, `/watch pause ID`, `/watch resume ID`, and `/watch remove ID` in the owner's private chat. Only after those checks pass, rerun with `-EnableSchedule` and type the explicit acceptance phrase. Do not register the webhook if the calculated API or smoke checks fail.

## Free-tier guardrails

The Worker caps the allowlist at 20 chats, subscriptions at five per chat, scans at most 21 watch keys per scheduled pass (stops if the cap is exceeded), delivers at most one notification per chat per run, and keeps an event deduplication key for one year. Daily delivery is additionally capped at five per chat. The optional schedule runs four times daily. These are conservative application caps; they cannot inspect remaining account quota, and other Cloudflare Workers/KV use shares the same account limits. Cloudflare currently documents Workers Free at 100,000 requests/day, 10 ms CPU per invocation and five Cron Triggers/account; KV Free documents 100,000 reads, 1,000 writes, 1,000 deletes, 1,000 list operations/day and 1 GB storage. Free-limit excess causes further operations to fail; it is not a paid overage authorization. See the current [Workers limits](https://developers.cloudflare.com/workers/platform/limits/), [KV limits](https://developers.cloudflare.com/kv/platform/limits/) and [KV pricing](https://developers.cloudflare.com/kv/platform/pricing/) pages.

The Telegram API does not provide an idempotency key for `sendMessage`. A process interruption after Telegram accepts a message but before the KV deduplication write can still result in one duplicate on retry. Telegram retries webhook requests that return non-2xx; this Worker returns success after handling a command and uses a secret-token header. `getUpdates` and webhook delivery are mutually exclusive; see the [Telegram Bot API](https://core.telegram.org/bots/api).

## FX-14 agent contract

- Read the current snapshot, geography, commercial quote history, refresh log, and unpriced discovery candidates using the public static JSON URLs listed in `docs/api/v1/agent.openapi.json`.
- For an indicative route calculation, call the separately deployed Worker `POST /api/v1/calculate` with `calculation.schema.json`. The endpoint reads public snapshots, enforces explicit movement permissions, and returns provenance. GitHub Pages itself remains GET-only.
- Submit a new provider or quote as a `maco-fx.catalog-proposal.v1` document through the repository's manual review issue process. Include the exact public source URL, observation timestamp, source quote date if shown, denomination, direction, input/output, fees, limits, expiry, and uncertainty. Missing facts remain null/unknown; fetch time is never presented as rate date.
- An agent may discover sources and draft proposals, but cannot promote trust/evidence classes, edit the public snapshot, merge changes, alter provider credentials, or initiate a financial operation.

## Deduplication behavior and limits

Each private chat stores its own subscriptions under a KV key. Each sent event has a deterministic subscription/type/signature key retained for one year. State is updated after successful Telegram delivery, so ordinary scheduled reruns do not repeat a notice. Telegram does not expose an idempotency token for `sendMessage`; a process crash between Telegram accepting a message and the KV write can still result in one duplicate on a later retry. No personal or payment credentials are stored in the subscription record.
