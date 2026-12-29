# MVP Overview & Integration Map
v2.2 draft · 2026-12-15 · status: review · archive: `archive/01`, `archive/02` (v1.2, superseded)

## 1. Projects
| # | Project | Spec | Port | Runs on 4 GB dev box | Effort |
|---|---|---|---|---|---|
| 1 | LLM Gateway | [04](04_llm_gateway_spec.md) | 8100 | yes | 2.5 wk |
| 2 | Prompt Optimizer | [05](05_prompt_optimizer_spec.md) | 8200 | yes | 3 wk |
| 3 | MyTutor | [06](06_mytutor_spec.md) | 8000/8001/5173 | no (≥16 GB) | 11.5 wk |

Effort includes the 100% coverage gate. Projects can be built in parallel; one developer working sequentially ≈ 17 wk.

## 2. Independence rules
- No shared code, packages, schemas, databases, volumes or repos. Each project has its own config, storage, CI, Dockerfile and semver.
- Integration only over HTTP, using the provider's published OpenAPI v3 (`/v1`). Consumers write their own client; importing another project's code is not allowed.
- Every integration is set by URL + key in config, so any implementation can be swapped (Gateway ↔ any OpenAI-compatible endpoint; Optimizer ↔ contract mock).
- Contract tests use mocks generated from the provider's OpenAPI. Each project runs alone and degrades gracefully when a dependency is down.
- A breaking change needs `/v2`; `/v1` stays for at least one release (enforced in CI by an OpenAPI diff).

## 3. Integration map
```
MyTutor ─/v1/run─> Optimizer ─OpenAI API─> Gateway ─> Groq | …
Future app A ─────> Optimizer        Future app B ───> Gateway (OpenAI SDK)
```
| Consumer → provider | Calls | Auth |
|---|---|---|
| MyTutor → Optimizer | `PUT /v1/templates/{id}`, `POST /v1/run`, `GET /v1/capabilities` | Bearer client key |
| Optimizer → Gateway | `POST /v1/chat/completions`, `GET /v1/capabilities` | Bearer client key |
| Any app → Gateway | OpenAI-compatible API | Bearer client key |

## 4. Shared conventions (each project implements them itself)
| Item | Rule |
|---|---|
| `X-Trace-Id` | Propagated end to end; generated if missing; in every log line |
| `X-Data-Class` | `minor` (default) \| `general`; each layer enforces its own rules |
| `X-Client-App` | Informational; the client key is authoritative |
| Error body | `{error:{type,code,message,trace_id,retry_after?}}` |
| Discovery | `/v1/capabilities`, `/health`, `/health/ready`, `/metrics` |
| Config | YAML + env overrides; secrets env-only; hot-reload `PATCH /v1/admin/config` (versioned) |
| Logs | JSON to stdout; never prompt, response or transcript text |

## 5. Under-18 compliance: which layer owns what
| Control | MyTutor | Optimizer | Gateway |
|---|---|---|---|
| Audio stays local | owns (local STT/TTS) | — | rejects non-text |
| PII removal | basic scrub | full redaction | re-scan + block |
| Minor-safe provider routing | — | forwards header | owns |
| No body logging | yes | yes | yes |
| Parent consent, data minimisation | owns | — | — |
| Provider terms review | — | — | owns |

Each layer is safe on its own.

## 6. Decisions
D1 3 independent projects, HTTP-only integration · D2 Gateway + Optimizer are reusable FastAPI services · D3 remote free-tier LLMs only; 1 account per provider; local LLM only as a config placeholder · D4 no audio or PII sent to AI models · D5 English only · D6 browser client; mobile hosting post-MVP · D7 MyTutor ≥16 GB RAM · D8 MyTutor owns its prompts and registers them through the Optimizer API · D9 hexagonal architecture + swappable components chosen in config · D10 100% line + branch coverage gate · D11 compact, token-optimised docs

## 7. Open items
O1 repo layout: 3 separate repos (recommended) or 3 independent top-level folders · O2 which providers pass the minor-safe gate (Gemini expected to fail); accept a single-provider MVP? · O3 parent consent wording · O4 student first name stored locally, or anonymous · O5 keep transcripts (proposed: no) · O6 12 pilot chapters + textbook edition · O7 MyTutor hardware tier · O8 start Gateway + Optimizer now on the current machine
