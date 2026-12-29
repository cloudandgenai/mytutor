# Prompt Optimizer — Project Spec
v1.1 draft · 2026-12-15 · standalone reusable FastAPI service · overview: [03](03_mvp_final_spec.md)

## 1. Purpose
Applies prompt engineering and context engineering to every LLM call: versioned templates, token-budgeted assembly, compression, PII redaction, validated JSON output and a semantic cache. App-agnostic; no dependency on other projects.
- Upstream: any OpenAI-compatible endpoint, set in config (the Gateway is recommended).
- Templates are owned by consuming apps and registered through the API. The Optimizer ships only generic examples.

**In scope:** template registry; context assembly; token budget; compression; history window; PII redaction; output contract; semantic cache; compose-only mode; metrics.
**Out of scope:** automatic prompt tuning, A/B tests, LLM-written history summaries (placeholder only), non-English, local models.

## 2. Functional requirements
| ID | Requirement |
|---|---|
| PO-1 | A template is `id, semver, system/user Jinja2 (sandboxed), variables schema, sections{priority, max_tokens}, output_schema, model_alias, max_output_tokens, fallback_output, cache_policy`. Each version is immutable |
| PO-2 | Assembly order: `system → persona → task_rules → context → history → user_input`. Each section is rendered and counted separately |
| PO-3 | Budget: `max_input_tokens`, counted × (1 + margin). Trims in reverse priority order (context sentences → history turns → optional rules). `system` and `user_input` are never trimmed; if they alone exceed the budget → `budget_unsatisfiable` |
| PO-4 | Compression: remove duplicate chunks (similarity ≥ threshold); keep only the top sentences of each chunk relative to the query; keep chunk ids and metadata for traceability |
| PO-5 | History: keep the last N turns verbatim; `rolling_summary` is a placeholder (off) |
| PO-6 | PII redaction on all variables, context and history before composing or caching. Entities become typed placeholders. The report lists types and counts only, and no mapping is sent upstream |
| PO-7 | Output contract: JSON mode upstream → validate against the schema → repair → 1 retry with the validation error → `fallback_output` with `degraded:true`. Schema-declared length limits are enforced |
| PO-8 | Semantic cache (opt-in `cacheable`): key = `template@version` + exact `scope` match + embedding of the normalised, redacted input. Hit only if similarity ≥ threshold **and** key nouns overlap. LRU + TTL eviction; purge by scope |
| PO-9 | Upstream client forwards `X-Trace-Id`, `X-Data-Class`, `X-Client-App`; maps upstream 429/503 to typed errors |
| PO-10 | Client keys → `client_app`. Templates, cache and metrics are namespaced per app |
| PO-11 | Metrics per template: tokens before and after optimisation, output tokens, cache hit rate, repair/retry/degraded rates, latency |
| PO-12 | `GET /v1/capabilities` lists `pii_redaction, output_contract, semantic_cache, compose_only, version` |

## 3. API (`/v1`, OpenAPI v3)
| Endpoint | Notes |
|---|---|
| `PUT /v1/templates/{id}` | Register a version; idempotent when the content hash matches |
| `GET /v1/templates[/{id}?version=]` | List or fetch |
| `POST /v1/compose` | `{template_id, version?, variables, context[{id,text,score?,metadata}], history[], user_input, scope}` → `{messages, token_report{before,after,kept_context_ids}, redaction_report}`. No LLM call |
| `POST /v1/run` | Compose input + `cacheable` → `{output, degraded, cache_hit, token_report, redaction_report, provider, model, trace_id}` |
| `POST /v1/redact` | `{text}` → `{text, entities[{type,count}]}` |
| `DELETE /v1/cache?scope=` | Purge |
| `GET /v1/metrics?template_id=` | |
| `GET /v1/capabilities`, `GET\|PATCH /v1/admin/config`, `/health`, `/health/ready`, `/metrics` | Ready includes upstream reachability |

Errors: `template_not_found` 404 · `variables_invalid` 422 · `budget_unsatisfiable` 422 · `upstream_unavailable` 503 · `upstream_rejected` 502 · `unauthorized` 401 · `rate_limited` 429.

## 4. Swappable components (ports and adapters)
| Port | Default | Alternatives | Config key |
|---|---|---|---|
| `TemplateStore` | `sqlite` | `filesystem` | `templates.store` |
| `Tokenizer` | `tiktoken_cl100k` | `hf_tokenizer` | `budget.tokenizer` |
| `Embedder` | `minilm_onnx` | `bge_small` | `embeddings.engine` |
| `Compressor` | `dedupe_sentence_filter` | `none`, `llmlingua` (future) | `compression.engine` |
| `PiiRedactor` | `presidio_regex` | `regex_only` | `pii.engine` |
| `OutputRepairer` | `json_repair` | `none` | `output.repair_engine` |
| `CacheStore` | `chroma_sqlite` | `memory`, `redis` | `cache.store` |
| `UpstreamClient` | `openai_compat` | `mock` | `upstream.type` |
| `KeywordExtractor` (noun overlap) | `spacy_nouns` | `regex_tokens` | `cache.keyword_engine` |

## 5. Config (`config/optimizer.yaml`; data files in `config/data/`)
```yaml
server: {host: 127.0.0.1, port: 8200, admin_token_env: OPTIMIZER_ADMIN_TOKEN, max_body_kb: 512, cors_origins: []}
auth: {mode: static_keys, clients: [{app: mytutor, key_env: PO_KEY_MYTUTOR, data_class: minor, rpm: 120}]}
upstream: {type: openai_compat, base_url: "http://127.0.0.1:8100/v1", api_key_env: PO_UPSTREAM_KEY, timeout_s: 25}
templates: {store: sqlite, seed_dir: ./examples/templates}
budget: {default_max_input_tokens: 1500, safety_margin: 0.10, tokenizer: tiktoken_cl100k}
compression: {engine: dedupe_sentence_filter, dedupe_threshold: 0.90, max_sentences_per_chunk: 4,
              history_verbatim_turns: 4, rolling_summary: false}
embeddings: {engine: minilm_onnx}
pii: {enabled: true, engine: presidio_regex, spacy_model: en_core_web_md, patterns_file: data/pii_patterns.yaml}
output: {repair_engine: json_repair, max_retries: 1}
cache: {enabled: true, store: chroma_sqlite, similarity_threshold: 0.94, keyword_engine: spacy_nouns,
        require_noun_overlap: true, max_entries: 20000, ttl_days: 30}
storage: {sqlite_path: ./data/optimizer.db, vector_path: ./data/cache_vectors}
logging: {level: INFO, format: json, log_bodies: false}
```
No literals in code: every threshold, regex, message and mapping lives in config or data files. A missing key makes startup fail.

## 6. Compliance
PII is redacted before anything is cached, composed or sent upstream · no body logging · the cache stores only redacted input and output · `X-Data-Class` is forwarded (taken from the client key's default) · reports contain types and counts only.

## 7. NFRs
Overhead < 150 ms p95 (excluding the LLM) · ≥ 30% fewer input tokens than naive concatenation with no quality loss (eval set) · ≥ 98% schema-valid outputs · < 1.2 GB RAM · runs on a 4 GB dev machine.

## 8. Engineering standards (ENG)
- **Architecture:** hexagonal. `api → application → domain ← adapters`. The domain has no framework or I/O imports (enforced by import-linter). Adapters are injected from a registry based on config.
- **12-factor:** config in YAML with env overrides; secrets in env only; stateless processes; JSON logs to stdout.
- **Code:** Python 3.11; ruff (lint + format); `mypy --strict`; Pydantic models at every boundary; small pure functions; no global mutable state.
- **Tests:** pytest, pytest-asyncio, respx, hypothesis (property tests for budgeting, trimming, redaction and cache keys). Unit > integration > contract > e2e. No network in unit tests. **100% line + branch coverage, enforced** (`--cov-branch --cov-fail-under=100`). `pragma: no cover` only for `TYPE_CHECKING` / `__main__`, and each use is reviewed. Optional mutation testing on redaction and budget code.
- **CI (`make ci`, GitHub Actions):** ruff → mypy → import-linter → pytest + coverage gate → bandit, pip-audit, gitleaks, licence allowlist (MIT/Apache/BSD) → OpenAPI diff (breaking-change gate) → Docker build.
- **Dependencies:** `uv` with a committed lockfile; versions pinned; Renovate/Dependabot updates.
- **API hygiene:** published OpenAPI; versioned paths; body size limits; timeouts; CORS allowlist; per-key rate limits; typed errors.
- **Data:** migrations (yoyo); backup and restore script.
- **Security:** OWASP ASVS L1; sandboxed Jinja2; input validation; secret scanning; least privilege.
- **Workflow:** trunk-based development with short-lived branches; Conventional Commits; PR review; semver + CHANGELOG; ADRs in `docs/adr/`.
- **Definition of done:** acceptance criteria met · 100% coverage · CI green · OpenAPI, README and CHANGELOG updated · ADR written if the architecture changed.

## 9. Structure
```
prompt-optimizer/  pyproject.toml uv.lock Makefile Dockerfile .env.example .pre-commit-config.yaml
  config/{optimizer.yaml, data/pii_patterns.yaml}
  src/prompt_optimizer/{api/, application/, domain/{templates,context,budget,privacy,output,cache}/,
    adapters/{template_store,tokenizer,embedder,compressor,pii,repair,cache_store,upstream,keywords}/, core/{config,di,tracing,errors}/}
  tests/{unit,integration,contract,eval}/  examples/templates/  docs/{openapi.json, adr/}
```

## 10. Prerequisites
≥ 4 GB RAM, 2 GB disk (the current machine is enough) · Python 3.11, uv, Git, make · models ≈ 150 MB (spaCy `en_core_web_md`, MiniLM ONNX) · upstream: the Gateway or any OpenAI-compatible endpoint (a mock is included for tests).

## 11. Plan (≈ 3 wk)
O1 scaffold, CI, coverage gate, config + DI, auth, tracing, errors, health, capabilities (1.5d) · O2 template registry, versioning, sandboxed rendering (2d) · O3 tokenizer, section budget, trimming (1.5d) · O4 compression + history (1.5d) · O5 PII redactor + leak suite (1.5d) · O6 upstream client, `/v1/run`, output contract (2d) · O7 semantic cache + noun overlap (1.5d) · O8 metrics, eval harness, OpenAPI, README, hardening (2d)

## 12. Acceptance criteria
1. Every composed request is within `max_input_tokens`; `system` and `user_input` are never trimmed.
2. ≥ 30% token reduction on the eval set.
3. 0 PII leaks in composed messages and logs (leak suite: Indian names, phones, Aadhaar, emails, addresses).
4. ≥ 98% schema-valid outputs; otherwise `fallback_output` with `degraded:true`, never a crash.
5. A cache hit returns in < 100 ms; "Kharif crop?" never hits a cached "Rabi crop?".
6. Works against both the Gateway and a mock OpenAI server with config changes only.
7. 100% line + branch coverage, and CI green.

## 13. Open items
Default `max_input_tokens` (1500 proposed) · cache scope rules defined by apps only (proposed).
