# LLM Gateway — Project Spec
v1.1 draft · 2026-12-15 · standalone reusable service · overview: [03](03_mvp_final_spec.md)

## 1. Purpose
One OpenAI-compatible endpoint in front of several free-tier remote LLM providers. Handles credentials, quota tracking, fallback when a quota runs out, and minor-safe enforcement. App-agnostic; no dependency on other projects (HTTP only).

**In scope:** remote providers (1 account each, any number); model aliases; fallback; quota tracking; compliance guard; client keys; usage metering; hot-reload config.
**Out of scope:** local inference (`local` provider is a disabled placeholder), several keys per provider, embeddings/image/audio endpoints, billing, UI.

## 2. Functional requirements
| ID | Requirement |
|---|---|
| GW-1 | Provider registry from config: `id, enabled, priority, api_key_env, limits, timeout_s, minor_safe, adapter` |
| GW-2 | Model aliases (`fast`, `smart`, …) map to a model per provider. `provider/model` pins one provider and disables fallback |
| GW-3 | Quota tracker: RPM, RPD, TPM, TPD per provider; checked before each call; corrected from `x-ratelimit-*` and `retry-after`; stored so it survives restarts; resets at each provider's reset time |
| GW-4 | Fallback router: tries eligible providers by priority. Status/error → action table comes from config (§5) |
| GW-5 | SSE streaming pass-through; fallback only before the first token |
| GW-6 | JSON mode pass-through; for providers without it, the instruction is added to the system message |
| GW-7 | Compliance guard (§6) |
| GW-8 | Usage metering per client app and per provider (requests, tokens in/out, fallbacks, errors, latency) |
| GW-9 | Client auth: Bearer key → `client_app`, `data_class`, allowed aliases, rate limit |
| GW-10 | Admin: config get/patch with hot-reload, provider enable/disable, quota reset (admin token) |
| GW-11 | `GET /v1/capabilities` lists features and version |

## 3. API (`/v1`, OpenAPI v3)
| Endpoint | Auth | Notes |
|---|---|---|
| `POST /v1/chat/completions` | client | OpenAI-compatible. Response headers: `X-Provider, X-Model, X-Fallback-Count, X-Trace-Id, X-Quota-Remaining` |
| `GET /v1/models` | client | Aliases → providers currently serving them |
| `GET /v1/capabilities` | none | `{api, streaming, json_mode, data_classes, pii_guard, fallback, version}` |
| `GET /v1/providers/status` | client | State per provider (`available \| cooling_down \| exhausted \| disabled`) + remaining quota |
| `GET /v1/usage` | admin | Filters: app, provider, from, to |
| `GET\|PATCH /v1/admin/config` | admin | Validated and versioned |
| `POST /v1/admin/providers/{id}/{enable\|disable\|reset-quota}` | admin | |
| `GET /health`, `/health/ready`, `/metrics` | none | Ready = at least 1 eligible provider |

Errors: `quota_exhausted_all` 503 · `no_eligible_provider` 503 · `pii_detected` 422 · `non_text_content` 422 · `upstream_bad_request` 400 · `unauthorized` 401 · `rate_limited` 429.

## 4. Swappable components (ports and adapters)
| Port | Default adapter | Alternatives | Config key |
|---|---|---|---|
| `ProviderAdapter` | `litellm` | `openai_compat`, `ollama` (future) | `providers[].adapter` |
| `QuotaStore` | `sqlite` | `memory`, `redis` | `quota.store` |
| `PiiDetector` | `presidio_regex` | `regex_only`, `none` (general class only) | `compliance.pii.engine` |
| `UsageSink` | `sqlite` | `jsonl`, `prometheus` | `metering.sink` |
| `ClientAuth` | `static_keys` | `jwt` (future) | `auth.mode` |

The adapter is picked by name from a registry; domain code never branches on the adapter type.

## 5. Fallback policy (config: `routing.rules`)
| Trigger | Default action |
|---|---|
| 429 / quota error | Mark `cooling_down` until `retry-after` or reset time (`exhausted` if the daily limit is gone) → next provider |
| Pre-flight check says no quota | Skip this provider |
| 5xx / timeout / connection error | Retry once on the same provider (jittered backoff) → next provider |
| 400 / 422 | No fallback → `upstream_bad_request` |
| Context window exceeded | Next provider whose model has a larger context window |
| None left | 503 + earliest `retry_after` |

Limits: `routing.max_fallbacks` (3), `routing.request_deadline_s` (20).

## 6. Compliance guard (minor-safe by default)
- Data class is `minor` unless the client key allows `general` **and** the request header says `general`.
- `minor` class: no audio, image or file content parts; PII re-scan (Presidio + data-file regex: Indian mobile, Aadhaar, PIN code, email) → `block` (default) or `redact`; redaction placeholders like `[NAME]` pass; routed only to providers with `minor_safe:true`.
- Prompt and response text is never logged or stored; only hashes, token counts, latency, provider and redaction counts.
- **Provider terms gate (go-live blocker):** `minor_safe:true` only after a recorded review in `docs/provider_reviews.md` confirms (a) use by under-18s is allowed, (b) free-tier data is not used for training, (c) retention is acceptable. Gemini is expected to fail (its API terms restrict under-18 audiences; unpaid-tier data may be used to improve Google's products).

## 7. Config (`config/gateway.yaml`; data files in `config/data/`)
```yaml
server: {host: 127.0.0.1, port: 8100, admin_token_env: GATEWAY_ADMIN_TOKEN, max_body_kb: 256, cors_origins: []}
auth: {mode: static_keys, clients: [{app: optimizer, key_env: GW_KEY_OPTIMIZER, data_class: minor, rpm: 60}]}
compliance: {default_data_class: minor, allow_non_text: false, log_bodies: false,
             pii: {engine: presidio_regex, action: block, spacy_model: en_core_web_sm, patterns_file: data/pii_patterns.yaml}}
routing: {max_fallbacks: 3, request_deadline_s: 20, retry_same_provider: 1, rules_file: data/fallback_rules.yaml}
quota: {store: sqlite, path: ./data/gateway.db}
metering: {sink: sqlite}
aliases: {fast: {groq: llama-3.1-8b-instant, gemini: gemini-2.5-flash-lite},
          smart: {groq: llama-3.3-70b-versatile, gemini: gemini-2.5-flash}}
providers:   # limits: verify current free-tier values
  - {id: groq,       adapter: litellm, enabled: true,  priority: 1, api_key_env: GROQ_API_KEY,   minor_safe: true,  timeout_s: 8, limits: {rpm: 30, rpd: 1000, tpm: 12000, tpd: 100000}}
  - {id: gemini,     adapter: litellm, enabled: true,  priority: 2, api_key_env: GEMINI_API_KEY, minor_safe: false, timeout_s: 8, limits: {rpm: 15, rpd: 1000}}
  - {id: openrouter, adapter: litellm, enabled: false, priority: 3, api_key_env: OPENROUTER_API_KEY, minor_safe: false}
  - {id: local,      adapter: ollama,  enabled: false, priority: 9, base_url: "http://localhost:11434"}   # future
logging: {level: INFO, format: json}
```
No literals in code: every threshold, mapping, regex and message lives in config or data files. A missing key makes startup fail.

## 8. NFRs
Overhead < 30 ms p95 (including PII scan) · fallback switch < 100 ms + next provider · ≥ 20 concurrent requests · < 500 MB RAM · quota state survives restart · hot-reload drops no requests · binds to localhost by default.

## 9. Engineering standards (ENG)
- **Architecture:** hexagonal. `api → application → domain ← adapters`. The domain has no framework or I/O imports (enforced by import-linter). Adapters are injected from a registry based on config.
- **12-factor:** config in YAML with env overrides; secrets in env only; stateless processes; JSON logs to stdout.
- **Code:** Python 3.11; ruff (lint + format); `mypy --strict`; Pydantic models at every boundary; small pure functions; no global mutable state.
- **Tests:** pytest, pytest-asyncio, respx, hypothesis (property tests for parsers, budgets, quota maths). Unit > integration > contract > e2e. No network in unit tests. **100% line + branch coverage, enforced** (`--cov-branch --cov-fail-under=100`). `pragma: no cover` only for `TYPE_CHECKING` / `__main__`, and each use is reviewed. Optional mutation testing (mutmut) on compliance and routing code.
- **CI (`make ci`, GitHub Actions):** ruff → mypy → import-linter → pytest + coverage gate → bandit, pip-audit, gitleaks, licence allowlist (MIT/Apache/BSD) → OpenAPI diff (breaking-change gate) → Docker build.
- **Dependencies:** `uv` with a committed lockfile; versions pinned; Renovate/Dependabot updates.
- **API hygiene:** published OpenAPI; versioned paths; body size limits; timeouts; CORS allowlist; per-key rate limits; typed errors.
- **Data:** migrations (yoyo); backup and restore script.
- **Security:** OWASP ASVS L1, input validation, secret scanning, least privilege.
- **Workflow:** trunk-based development with short-lived branches; Conventional Commits; PR review; semver + CHANGELOG; ADRs in `docs/adr/`.
- **Definition of done:** acceptance criteria met · 100% coverage · CI green · OpenAPI, README and CHANGELOG updated · ADR written if the architecture changed.

## 10. Structure
```
llm-gateway/  pyproject.toml uv.lock Makefile Dockerfile .env.example .pre-commit-config.yaml
  config/{gateway.yaml, data/{pii_patterns.yaml, fallback_rules.yaml}}
  src/llm_gateway/{api/, application/, domain/{routing,quota,compliance,metering}/, adapters/{providers,quota_store,pii,usage}/, core/{config,di,tracing,errors}/}
  tests/{unit,integration,contract}/  docs/{openapi.json, adr/, provider_reviews.md}
```

## 11. Prerequisites
≥ 4 GB RAM, 1 GB disk (the current machine is enough) · Python 3.11, uv, Git, make · optional Docker · free Groq key + at least one other provider key in `.env` · outbound HTTPS.

## 12. Plan (≈ 2.5 wk)
G1 scaffold, CI, coverage gate, config + DI, auth, tracing, errors, health (2d) · G2 ProviderAdapter (LiteLLM), aliases, chat sync and streaming (1.5d) · G3 quota tracker + store (2d) · G4 fallback router + rules matrix tests (1.5d) · G5 compliance guard + leak tests (1.5d) · G6 metering, admin, hot-reload, capabilities (1.5d) · G7 OpenAPI, README, provider review doc, hardening (1.5d)

## 13. Acceptance criteria
1. The OpenAI Python SDK works against the Gateway unchanged.
2. A 429 from provider #1 → success on #2 with `X-Fallback-Count:1`; #1 shows `cooling_down`.
3. Quota state survives a restart; daily counters reset correctly.
4. A `minor` request containing a phone or Aadhaar number → 422 and no upstream call.
5. A `minor` request never reaches a provider with `minor_safe:false`.
6. Logs contain no body text (automated grep test).
7. 100% line + branch coverage, and CI green.

## 14. Open items
Which providers pass the terms gate; is a single-provider MVP acceptable? · PII action for `minor`: `block` (proposed) or `redact`.
