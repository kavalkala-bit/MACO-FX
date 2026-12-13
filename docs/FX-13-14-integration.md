# FX-13 / FX-14 integration preparation

## Current state

- Browser observations remain local to the user's browser and can be exported as JSON.
- Telegram webhook processing and notification delivery remain inactive until the owner deploys the Worker and supplies secrets. No bot token, webhook secret, chat IDs, KV ID, or personal data is committed.
- `/watch add`, `/watch list`, `/watch remove`, `/watch pause`, `/watch resume`, and `/watch target` are implemented for private, allowlisted Telegram chats when the owner configures the `FX_KV` binding. A scheduled Worker job checks published snapshots and deduplicates event delivery using a year-long KV event key.
- Notification triggers cover route appearance/reappearance, best-route changes, a materially improved effective output rate, and changed transfer-condition history. Notifications state the amount, currencies, and indicative rate; the user must verify fees and availability at the provider.
- Movement permissions in a new watch default to false. The notification system never initiates a transfer or financial action.

## Owner setup (free tier; not activated by this repository)

1. Create a Telegram bot with BotFather and a Cloudflare Worker on the free plan.
2. Create a KV namespace, copy `worker/wrangler.example.toml` to a local-only `worker/wrangler.toml`, and replace the namespace ID and bot username. Do not commit the local file.
3. Set `TELEGRAM_BOT_TOKEN`, `WEBHOOK_SECRET`, and `FX_ALLOWED_CHAT_IDS` with `wrangler secret put`; use the owner's private chat ID in the allowlist. Never put secrets into source files, chat messages, or shell history.
4. Review the Worker, deploy it, and configure Telegram's webhook using the secret token header. Test `/help`, then `/watch add ...`, `/watch list`, `/watch target ID RATE`, `/watch pause ID`, `/watch resume ID`, and `/watch remove ID` in a private chat.
5. Only after the owner accepts scheduled delivery, uncomment the six-hour cron in the local Wrangler config and deploy again. No paid service or upgrade is needed by this design.

The example configuration is inert and has a placeholder KV namespace ID. No Worker is deployed by this change.

## FX-14 agent contract

- Read the current snapshot, geography, commercial quote history, refresh log, and unpriced discovery candidates using the public static JSON URLs listed in `docs/api/v1/agent.openapi.json`.
- For an indicative route calculation, call the separately deployed Worker `POST /api/v1/calculate` with `calculation.schema.json`. The endpoint reads public snapshots, enforces explicit movement permissions, and returns provenance. GitHub Pages itself remains GET-only.
- Submit a new provider or quote as a `maco-fx.catalog-proposal.v1` document through the repository's manual review issue process. Include the exact public source URL, observation timestamp, source quote date if shown, denomination, direction, input/output, fees, limits, expiry, and uncertainty. Missing facts remain null/unknown; fetch time is never presented as rate date.
- An agent may discover sources and draft proposals, but cannot promote trust/evidence classes, edit the public snapshot, merge changes, alter provider credentials, or initiate a financial operation.

## Deduplication behavior and limits

Each private chat stores its own subscriptions under a KV key. Each sent event has a deterministic subscription/type/signature key retained for one year. State is updated after successful Telegram delivery, so ordinary scheduled reruns do not repeat a notice. Telegram does not expose an idempotency token for `sendMessage`; a process crash between Telegram accepting a message and the KV write can still result in one duplicate on a later retry. No personal or payment credentials are stored in the subscription record.
