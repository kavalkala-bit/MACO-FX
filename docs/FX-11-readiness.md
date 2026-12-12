# FX-11 — Data Coverage & V1.0 Readiness

Baseline: GitHub `main` at `333a95ae6f2e0239bf9675c128098b820ef79f64`.

## Published data and evidence classes

Quote evidence is separate from provider/institution trust. `A` requires a confirmed exact input/output, verified conditions, and a non-expired offer. `B` is a public direct-provider buy/sell quote observed at `fetched_at`; `rate_date` remains separate and is never inferred from the observation time. `C` is aggregated or incomplete research data. The current snapshot contains no A offers. The interface displays classes and age independently of provider tier.

`Tver → Novi Sad` still has no exact complete transfer chain with confirmed total fees and net output. MTS, KWIKPAY, UniStream, and card-transfer candidates are listed for follow-up, but they do not become ranked routes without an exact quote. Cash-in and international transfer remain separate legs. Tver does not inherit Moscow cash rates. Novi Sad → Russia is likewise not presented as an executable route without a checked reverse-direction quote.

## API and Worker

GitHub Pages publishes the contents of `docs/` at the project root. Static paths therefore use `/MACO-FX/rates.json`, `/MACO-FX/geography.json`, `/MACO-FX/commercial_quotes.json`, `/MACO-FX/commercial_update_log.json`, and `/MACO-FX/discovery.json`. The OpenAPI server is the host root and each path includes the Pages project prefix. The Worker resolves its read-only proxy paths relative to the configured application root. Worker deployment and Telegram delivery remain inactive pending owner setup.

## Automation evidence

The workflow schedule is `23 7 * * *` UTC. The latest run observed before the next scheduled time was manual run #18 on 2026-12-12; it completed successfully as a workflow. Its data refresh had source-level failures and research-only results, which remain visible in the published update log. Workflow success is not treated as proof that quotes refreshed.

## Readiness decision

V1.0 is **not ready** for route-completion claims. The project can display local exchange observations and unpriced transfer candidates, but it still lacks an exact, currently verified Tver → Novi Sad route and has no exact reverse-direction route. Pricing completeness, cashier confirmation, and automated source reliability remain open.
