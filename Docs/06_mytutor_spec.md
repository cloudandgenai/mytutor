# MyTutor — CBSE Audio Tutor — Project Spec
v2.2 draft · 2026-12-15 · consumer GenAI app · overview: [03](03_mvp_final_spec.md) · replaces `archive/01`, `archive/02`

## 1. Product
A voice-first, warm mentor tutor ("Diya") for **CBSE Classes 6–8**, grounded strictly in **NCERT** textbooks. English only. Under-18 safe. Follows NEP 2020: conceptual clarity, everyday Indian analogies, competency-based practice rather than rote learning. Students use a browser (laptop, or a phone on the LAN). Hosting is post-MVP.

**Users:**
- Student (ages 11–14): needs zero-friction voice, an encouraging tone, visible states (Listening / Thinking / Speaking), short answers, and diagrams and formulas on screen.
- Curator (PIN): uploads NCERT PDFs, checks extracted concepts and diagrams, monitors health, edits config.

**In scope:** 3 modes · Science + Social Science (12 pilot chapters; Maths is a stretch goal) · local speech-to-text and text-to-speech · local ingestion and retrieval · 3 screens + consent screen · local progress · audio cache.
**Out of scope:** hosting, accounts, English or Maths as full subjects, URL ingestion, other languages, native apps.

**Independence:** no code or schema dependency on other projects. LLM access goes only through the `LlmPort` adapter; MVP uses the Optimizer's HTTP API (URL + key from config), and tests use a contract mock.

## 2. Functional requirements
| ID | Requirement |
|---|---|
| MT-1 | **Explain (Guided Walkthrough):** each chapter has 4–5 micro-concepts. For each: explain in ≤ `max_spoken_sentences`, show key terms and diagram, check understanding, then re-explain or move on (state machine) |
| MT-2 | **Doubt:** open voice Q&A grounded only in the selected chapter |
| MT-3 | **Practice:** Step-1 hints for NCERT back exercises (never the answer) · 3-question quiz (MCQ, Fill-in-the-Blank, Assertion-Reason) generated in one call and graded locally with configured rules |
| MT-4 | **Grade calibration:** Class 6 concrete and story-like · Class 7 cause-and-effect and activity-based · Class 8 precise NCERT terms and analytical. Persona and calibration text are in config |
| MT-5 | **Syllabus guardrail:** top retrieval score < `rag.min_relevance_score` (calibrated, starts at 0.35) → configured redirect message, with no LLM call. Unsafe or distress topics → configured safety message ("talk to a trusted adult") |
| MT-6 | **Dual output:** the LLM returns `{spoken_sentences[], card{title, definitions[], formulas[], takeaways[]}, followup_check}`. `ncert_citation` (class, subject, chapter, page) and `diagram_url` come **only from retrieval metadata** |
| MT-7 | **Speech normaliser:** rules from a data file (CO₂ → "C O two", ¾ → "three-fourths", x² → "x squared") applied before text-to-speech |
| MT-8 | **Streaming turn (SSE):** `transcript → filler → card → audio_chunk{seq,clip_id}× → done{trace_id,tokens,cache_hit}` |
| MT-9 | **Ingestion (async job):** PDF + `{class, subject, edition, book_title, chapter_no, chapter_title}` → chunks of type body/box/table/exercise/figure caption → embeddings → vector store. Figures saved as `diagrams/{chapter_id}_fig_{n}.png` with page and caption. Box labels per book from a data file |
| MT-10 | **Micro-concepts:** one LLM call per chapter (`ingest.micro_concepts`) groups headings into 4–5 concepts; the curator can edit them |
| MT-11 | **Caching:** text is cached in the Optimizer (`cacheable` only for standalone questions, scope `{class,chapter,mode}`). MyTutor caches tutor audio `.wav` by hash of the text (LRU, `max_audio_disk_mb`). Filler phrases come from a data file and are synthesised at startup |
| MT-12 | **Progress:** per chapter `concepts_completed`, `quiz_scores`, `bookmarks` (aggregates only) |
| MT-13 | **Parent consent** before first use; the record (date, text version) is stored locally |
| MT-14 | **Degraded mode:** LLM unavailable → configured friendly message; cache and fillers keep working; UI shows a status badge |
| MT-15 | **Quick actions:** "Explain simpler", "Give example", "Next concept", "Hint please". Chip list and template mapping in config |
| MT-16 | **Feature flags** (config): each mode, quiz, hints, audio cache, consent requirement |

## 3. Screens
1. **Launchpad:** Class → Subject → Chapter from config, with progress bar and concept count.
2. **Tutor Stage** (mobile-responsive): mode switcher · avatar + state ring (Ready / Listening / Thinking / Speaking) · large tap-to-speak button · text fallback · Study Card (definitions, diagram, citation, quick-action chips).
3. **Curator Drawer** (PIN): PDF upload, job status, concept editor, diagram preview, health badges, config editor.
4. **Consent screen** on first launch.

Accessibility: WCAG 2.1 AA (contrast, keyboard use, captions for all speech, large touch targets).

## 4. Architecture
```
Web (React 19/Vite/TS :5173) ─REST+SSE─> Orchestrator (:8000) ─HTTP─> Worker (:8001)
Orchestrator ─LlmPort (text only, PII-scrubbed)─> Optimizer (external, URL from config)
```
- **Orchestrator** owns: sessions, pedagogy state machine, SSE, `LlmPort`, normaliser, SQLite, audio cache, config API, static diagram and audio serving.
- **Worker** owns: speech-to-text, text-to-speech, ingestion jobs, embeddings, vector store, retrieval, exercise index.
- Internal Worker API (localhost only): `POST /internal/v1/stt` · `POST /internal/v1/tts` · `POST /internal/v1/ncert/ingest` → `job_id` · `GET /internal/v1/jobs/{id}` · `POST /internal/v1/ncert/query` · `GET /internal/v1/ncert/exercises/{chapter_id}`.

## 5. Swappable components (ports and adapters)
| Port | Default | Alternatives | Config key |
|---|---|---|---|
| `LlmPort` | `optimizer_http` | `contract_mock`, `openai_compat` (future) | `llm.adapter` |
| `SttEngine` | `faster_whisper` | `mock` | `speech.stt.engine` |
| `TtsEngine` | `kokoro` | `piper` (future), `mock` | `speech.tts.engine` |
| `PdfParser` | `docling` | `pdfplumber` (low-RAM) | `ingestion.parser` |
| `Embedder` | `bge_small` | `minilm` | `rag.embedder` |
| `VectorStore` | `chroma` | `memory` | `rag.store` |
| `Chunker` | `section_aware` | `fixed_tokens` | `rag.chunker` |
| `QuizGrader` | `rules` (letter/keyword/fuzzy) | `llm` (future) | `pedagogy.quiz.grader` |
| `PiiScrubber` | `regex` | `none` | `privacy.scrubber` |
| `AudioCache` | `disk_lru` | `none` | `cache.audio.store` |
| `ProgressStore` | `sqlite` | `memory` | `progress.store` |
| Web `AudioCapture` / `AudioPlayer` | MediaRecorder / Web Audio | — | `web.audio.*` |

Pedagogy modes are plugins (a `Mode` interface with a registry). Adding a mode needs no change to the orchestrator core.

## 6. API (`/api/v1`, OpenAPI v3)
| Endpoint | Notes |
|---|---|
| `POST /tutor/turn-audio` | multipart (audio, session_id, class_id, chapter_id, mode) → SSE |
| `POST /tutor/turn-text` | JSON → SSE |
| `POST /tutor/action` | Quick-action chip |
| `GET /audio/{clip_id}` | `.wav` with range support |
| `GET /diagrams/{file}` | PNG |
| `GET /curriculum` | Classes → subjects → chapters, with progress |
| `GET\|PUT /progress/{class_id}` | |
| `GET\|POST /consent` | |
| `GET\|PATCH /config/{ns}` | Admin session |
| `POST /admin/ingest`, `GET /admin/jobs/{id}` | |
| `/health`, `/health/ready`, `/metrics` | Includes Worker and `LlmPort` status |

## 7. Integration contract (consumed)
- `llm.base_url` (default `http://127.0.0.1:8200/v1`) and `llm.api_key_env`.
- Calls: `PUT /v1/templates/{id}` at startup · `POST /v1/run` · `GET /v1/capabilities` · `GET /health/ready`.
- Headers: `X-Trace-Id`, `X-Data-Class: minor`, `X-Client-App: mytutor`.
- **Startup gate:** if `capabilities.pii_redaction` is not true, no learner text is sent and the app runs degraded.
- Templates owned by MyTutor (in `prompts/`): `tutor.{explain,doubt,hint,quiz,check_understanding,simplify,example}`, `ingest.micro_concepts`.
- Contract tests run against a mock generated from the Optimizer's OpenAPI.

## 8. Under-18 compliance
1. Student audio is processed in memory only, never written to disk, and never leaves the machine.
2. Only scrubbed text is sent to `LlmPort` (local regex scrub + the stored student name); no images.
3. No accounts · pseudonymous `session_id` · optional first name kept locally · `retain_transcripts:false` · progress stored as aggregates.
4. No third-party analytics, trackers or ads.
5. Logs never contain transcript or prompt text.
6. Parent consent before use (DPDP Act 2023 / Rules 2025, to confirm).
7. Configured safety redirects.
8. NCERT content is for local educational use only; it is not redistributed.

## 9. Config (`config/mytutor.yaml`; data files in `config/data/`)
```yaml
curriculum: {board: CBSE, classes: [6, 7, 8], subjects: [Science, Social Science], edition: NCF-2023, file: data/curriculum.yaml}
features: {explain: true, doubt: true, practice: true, quiz: true, hints: true, audio_cache: true, consent_required: true}
pedagogy: {default_mode: explain, max_spoken_sentences: 4, quiz: {formats: [MCQ, Assertion-Reason, Fill-in-the-Blank],
           count: 3, grader: rules, rules_file: data/grading_rules.yaml}, quick_actions_file: data/quick_actions.yaml}
persona: {name: Diya, file: data/persona.yaml}            # tone + per-class calibration text
messages: {file: data/messages.yaml}                      # guardrail, safety, degraded, consent text
llm: {adapter: optimizer_http, base_url: "http://127.0.0.1:8200/v1", api_key_env: MYTUTOR_OPTIMIZER_KEY,
      templates_dir: ./prompts, timeout_s: 25}
speech: {stt: {engine: faster_whisper, model: small, compute_type: int8, language: en, vad: true, glossary_prompt: true},
         tts: {engine: kokoro, voice_id: af_heart, speed: 0.95}, normaliser_rules: data/speech_rules.yaml,
         fillers_file: data/fillers.yaml}
ingestion: {parser: docling, box_labels_file: data/box_labels.yaml, max_concepts: 5}
rag: {embedder: bge_small, store: chroma, chunker: section_aware, chunk_tokens: 250, chunk_overlap: 40,
      top_k: 2, min_relevance_score: 0.35}
cache: {audio: {store: disk_lru, max_disk_mb: 500}, text_cacheable_modes: [doubt]}
privacy: {retain_transcripts: false, scrubber: regex, patterns_file: data/pii_patterns.yaml}
progress: {store: sqlite, path: ./data/mytutor.db}
server: {orchestrator_port: 8000, worker_port: 8001, cors_origins: ["http://localhost:5173"], max_audio_kb: 2048}
admin: {pin_hash_env: MYTUTOR_ADMIN_PIN_HASH}
```
No literals in code: every prompt, message, threshold, rule and label lives in config, data files or `prompts/`. A missing key makes startup fail.

## 10. NFRs (recommended hardware)
First sound (filler) < 1.0 s · first real sentence < 2.5 s p50 / < 4.0 s p95 · cache hit < 300 ms · grounding ≥ 85% · guardrail precision ≥ 90% · ingestion ≤ 5 min per chapter (background) · Chrome/Edge on desktop and Android · WCAG 2.1 AA · licences MIT/Apache/BSD (espeak-ng, GPL, installed separately and not bundled).

## 11. Engineering standards (ENG)
- **Architecture:** hexagonal. `api → application → domain ← adapters`. The domain has no framework or I/O imports (enforced by import-linter). Adapters are injected from a registry based on config.
- **12-factor:** config in YAML with env overrides; secrets in env only; stateless processes; JSON logs to stdout.
- **Code:** Python 3.11; ruff (lint + format); `mypy --strict`; Pydantic models at every boundary; small pure functions; no global mutable state. Web: TypeScript strict, ESLint, Prettier, feature-folder structure, typed API client generated from OpenAPI.
- **Tests (Python):** pytest, pytest-asyncio, respx, hypothesis (normaliser, grader, chunker, state machine). Unit > integration > contract > e2e. No network or real models in unit tests (mock adapters). **100% line + branch coverage, enforced** (`--cov-branch --cov-fail-under=100`).
- **Tests (web):** Vitest + Testing Library at 100% lines/branches/functions/statements; Playwright e2e for the 3 screens; axe accessibility checks.
- `pragma: no cover` / `istanbul ignore` only for `TYPE_CHECKING` / `__main__` / bootstrapping, and each use is reviewed.
- Model-dependent quality (speech recognition accuracy, grounding) is measured separately in `eval/` and not counted towards coverage.
- **CI (`make ci`, GitHub Actions):** ruff → mypy → import-linter → pytest + coverage gate → eslint → tsc → vitest + coverage gate → playwright → bandit, pip-audit, npm audit, gitleaks, licence allowlist → OpenAPI diff → Docker build.
- **Dependencies:** `uv` with a committed lockfile; pnpm with a lockfile; versions pinned; Renovate/Dependabot updates.
- **API hygiene:** published OpenAPI; versioned paths; body and audio size limits; timeouts; CORS allowlist; typed errors.
- **Data:** migrations (yoyo); backup and restore script for SQLite + vectors + diagrams.
- **Security:** OWASP ASVS L1; hashed admin PIN; input validation; secret scanning; least privilege.
- **Workflow:** trunk-based development with short-lived branches; Conventional Commits; PR review; semver + CHANGELOG; ADRs in `docs/adr/`.
- **Definition of done:** acceptance criteria met · 100% coverage · CI green · OpenAPI, README and CHANGELOG updated · ADR written if the architecture changed.

## 12. Structure
```
mytutor/  Makefile docker-compose.yml .env.example .pre-commit-config.yaml
  config/{mytutor.yaml, data/*.yaml}   prompts/*.yaml
  orchestrator/  pyproject.toml uv.lock  src/mytutor_orchestrator/{api/, application/,
      domain/{pedagogy/modes,session,progress,normaliser,grading}/, adapters/{llm,worker_client,audio_cache,store,scrubber}/, core/}
  worker/  pyproject.toml uv.lock  src/mytutor_worker/{api/, application/, domain/{ingestion,retrieval}/,
      adapters/{stt,tts,parser,embedder,vector_store}/, core/}
  web/  package.json pnpm-lock.yaml  src/{features/{launchpad,tutor-stage,curator,consent}/, shared/{api,audio,ui}/}
  tests/contract/optimizer_mock/   eval/{golden_qa,latency_bench}/   docs/{openapi/, adr/}
  data/  (gitignored: pdfs, diagrams, audio, vectors, sqlite)
```

## 13. Prerequisites
| | Minimum | Recommended |
|---|---|---|
| RAM | 16 GB | 32 GB |
| CPU | 4 cores / 8 threads, AVX2 | 8 cores |
| GPU | none | NVIDIA ≥ 6 GB (CUDA 12) |
| Disk | 40 GB SSD | 100 GB NVMe |

- **Peak RAM ≈ 10 GB:** OS + browser 4.5, Whisper 1, Kokoro 0.7, Docling 2.5 (only while ingesting), vectors + embeddings 0.6, services 0.5. Add 1.7 GB if the Gateway and Optimizer run on the same machine.
- **Software:** Python 3.11, uv, Node 22 LTS, pnpm, Git, make, espeak-ng, Chrome/Edge. Optional: mkcert, Docker, CUDA 12.
- **Models (≈ 2.5 GB):** faster-whisper small, Kokoro-82M, bge-small-en-v1.5, Docling layout models.
- **Content:** 12 pilot NCERT PDFs with metadata, consent text, admin PIN.
- **Integration:** an Optimizer URL + key (the contract mock is enough for development).

## 14. Plan (≈ 11.5 wk; new hardware needed from M2)
M1 scaffold, CI + coverage gates, config + DI, `LlmPort` + contract mock, prompts (1.5) · M2 Worker: parser, chunker, figures, embedder, vector store, retrieval, exercises, micro-concepts (1.5) · M3 Orchestrator: Doubt turn, guardrail, card + citation, SSE (1) · M4 speech: STT, TTS per sentence, normaliser, fillers, audio cache, latency spikes (1.5) · M5 web: Launchpad, Tutor Stage, Study Card, consent, accessibility (2.5) · M6 Explain + Practice modes, grader, quick actions (1.5) · M7 progress + Curator Drawer (1) · M8 eval, calibration, compliance checks, pilot with 2–3 students (1)

## 15. Acceptance criteria
1. Full voice conversation in all 3 modes for the 12 pilot chapters in Chrome on desktop and Android.
2. Latency NFRs met (benchmark report).
3. No student audio and no PII leaves the machine or reaches `LlmPort` (network capture + leak tests).
4. Every card's citation and diagram come from retrieval metadata.
5. Runs with only the contract mock (degraded states handled).
6. WCAG 2.1 AA checks (axe) pass.
7. 100% coverage (Python + web), and CI green.

## 16. Open items
12 pilot chapters + edition · student first name local or anonymous · retain transcripts (proposed: no) · consent wording · hardware tier.
