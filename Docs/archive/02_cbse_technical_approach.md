# Technical Approach Specification: CBSE Audio Tutor (Local MVP)
**Version:** 1.2 | **Architecture:** Consolidated 2-Service REST Microservices | **License:** MIT / Apache 2.0

---

## 1. Architectural Pattern & Topology
To balance microservice modularity with low local-machine serialization overhead, the backend is structured as **two decoupled FastAPI REST services** sharing local disk volumes for `.wav` audio and extracted `.png` NCERT diagrams:

```text
+---------------------------------------------------------------------+
|                 React 19 + Vite + TypeScript UI (:5173)             |
|  [CBSE Launchpad]   [Tutor Stage + Web Audio]   [PIN Admin Drawer]  |
+----------------------------------+----------------------------------+
                                   | REST (JSON + HTTP Audio Stream)
                                   v
+---------------------------------------------------------------------+
| Service A: Core Gateway & Tutor Orchestrator (:8000)                |
| * Pedagogical State Machine (Explain / Doubt / Practice)            |
| * Centralized Config Engine (config.yaml + SQLite Overrides)        |
| * Semantic Cache Lookup/Write & Audio/Diagram Static File Server    |
| * Multi-Provider LLM Router (LiteLLM) + Dual-Output Parser          |
| * Sliding-Window Memory (Last 4 turns) & Mastery Tracker (SQLite)   |
+----------------------------------+----------------------------------+
                                   | Internal REST (localhost:8001)
                                   v
+---------------------------------------------------------------------+
| Service B: AI Speech & NCERT Knowledge Worker (:8001)               |
| * STT Engine: Faster-Whisper (small/base, CPU int8, Indian English) |
| * TTS Engine: Kokoro-82M / Piper TTS (Sentence-streamed WAV)        |
| * NCERT Ingestion: Docling (Text, Activity Boxes, Equations, PNGs)  |
| * Web Scraper: Crawl4AI (Optional supplementary URLs)               |
| * Vector Store: ChromaDB + all-MiniLM-L6-v2 Local Embeddings        |
+---------------------------------------------------------------------+
```

---

## 2. Service Responsibilities & OpenAPI v3 Contracts

| Service | Endpoint | Contract & Behavior |
| :--- | :--- | :--- |
| **Orchestrator (`:8000`)** | `POST /api/v1/tutor/turn-audio` | `multipart/form-data` (`audio`, `session_id`, `class_id`, `chapter_id`, `mode`) -> Returns `{transcript, display_card, diagram_url, citation, audio_url, cache_hit, trace_id}` |
| **Orchestrator (`:8000`)** | `POST /api/v1/tutor/turn-text` | JSON `{text, session_id, class_id, chapter_id, mode}` -> Identical response schema |
| **Orchestrator (`:8000`)** | `GET /api/v1/audio/{clip_id}` | Streams generated or cached `.wav` clip via HTTP range response |
| **Orchestrator (`:8000`)** | `GET /api/v1/progress/{class_id}` | Reads/updates student chapter progress & quiz mastery in SQLite |
| **Orchestrator (`:8000`)** | `GET / PATCH /api/v1/config/{ns}` | Hot-reloads centralized config namespaces (`curriculum`, `pedagogy`, `persona`, `llm`, `speech`, `rag`, `cache`) |
| **AI Worker (`:8001`)** | `POST /internal/v1/stt` | Transcribes audio blob -> `{text, confidence, duration_ms}` |
| **AI Worker (`:8001`)** | `POST /internal/v1/tts` | Synthesizes `{spoken_text, voice_id, speed}` -> Writes `.wav` to shared volume, returns `{clip_id}` |
| **AI Worker (`:8001`)** | `POST /internal/v1/ncert/ingest` | Parses NCERT PDF + metadata -> Extracts chunks, 4–5 micro-concepts & PNG figures into ChromaDB/disk |
| **AI Worker (`:8001`)** | `POST /internal/v1/ncert/query` | Hybrid metadata + vector search -> Top-K NCERT chunks, page numbers & matching `diagram_url` |

---

## 3. Core Engineering Pipelines

### A. Turn Execution Pipeline (<1.5s Target)
1. **Transcribe:** Gateway forwards audio blob to `Worker /stt` (`Faster-Whisper int8`).
2. **Cache Check:** If query is standalone (no follow-up pronouns), check ChromaDB `query_cache` collection (`cosine >= 0.94` within `chapter_id`). On hit, return cached JSON + `audio_url` immediately (`~50ms`, `0 tokens`).
3. **Retrieve:** Query `Worker /ncert/query` filtered by `{class, subject, chapter_id}` (`top_k=2`). If `max_score < 0.35`, trigger syllabus-guardrail response.
4. **Reason & Dual-Format:** Gateway constructs prompt (Class-calibrated Persona + Mode rules + Top-2 NCERT chunks + Last 4 turns) and calls `LiteLLM` with structured JSON output (`spoken_text` + `display_card`).
5. **Synthesize & Persist:** Gateway sends `spoken_text` to `Worker /tts` (`Kokoro-82M`), receives `clip_id`, writes standalone turns to semantic cache, and returns response with `audio_url`.

### B. NCERT PDF Ingestion Pipeline
* **Layout-Aware Parsing (`Docling`):** Preserves section headings, NCERT tables, equations, and `"Activity" / "Do You Know?"` callouts.
* **Diagram Extraction:** Saves figures as `/data/diagrams/{chapter_id}_fig_{n}.png`, indexing captions and page numbers alongside text chunks.
* **Micro-Concept Indexing:** Groups section headings into sequential concept nodes stored in SQLite (`chapter_concepts`) to power `Guided Walkthrough` mode.

---

## 4. Multi-Layer Caching & Token Optimization
* **Layer 1 — Semantic Query & Audio Cache:** ChromaDB `cache` collection + SQLite mapping to local `.wav` files; LRU eviction capped at `500 MB`.
* **Layer 2 — Pre-Generated Filler Clips:** Static `.wav` responses synthesized at boot for instant playback during LLM generation.
* **Layer 3 — Config Version Header (`X-Config-Version`):** Services cache config in memory and refresh only when version increments on `PATCH /api/v1/config`.
* **Token Discipline:** Local embeddings (`all-MiniLM-L6-v2`) use zero API tokens; `top_k=2` chunking + 4-turn sliding window keeps LLM usage under `~650 tokens/turn`.

---

## 5. Centralized Configuration Schema (`config.yaml`)

```yaml
curriculum:
  board: "CBSE"
  classes: [6, 7, 8]
  subjects: ["Science", "Mathematics", "Social Science", "English"]
pedagogy:
  default_mode: "explain" # explain | doubt | practice
  socratic_homework_hints: true
  quiz_formats: ["MCQ", "Assertion-Reason", "Fill-in-the-Blank"]
  max_spoken_sentences: 4
persona:
  name: "Diya"
  tone: "warm, encouraging Indian mentor; relatable Indian analogies; clear speech"
  class_calibration:
    6: "concrete daily examples, storytelling tone, simple vocabulary"
    7: "cause-and-effect links, activity-based reasoning"
    8: "precise NCERT terminology, analytical depth, exam readiness"
llm:
  primary: "groq/llama-3.3-70b-versatile"
  fallbacks: ["gemini/gemini-2.5-flash-lite", "ollama/qwen2.5:3b"]
  temperature: 0.35
  max_tokens: 280
  history_window: 4
speech:
  stt_model: "faster-whisper-small"
  language_hint: "en"
  tts_engine: "kokoro-82m"
  voice_id: "af_heart"
  speed: 0.95
rag:
  chunk_size: 400
  chunk_overlap: 50
  top_k: 2
  min_relevance_score: 0.35
cache:
  enabled: true
  similarity_threshold: 0.94
  max_audio_disk_mb: 500
```

---

## 6. Tech Stack & Licensing Matrix

| Layer | Selected Technology | License | Hardware Footprint (Local) |
| :--- | :--- | :--- | :--- |
| **Frontend** | React 19, Vite, TypeScript, Tailwind CSS, Web Audio API | `MIT` | Browser only |
| **Backend & Routing** | Python 3.11+, FastAPI, Pydantic v2, HTTPX, LiteLLM | `MIT` | ~150 MB RAM |
| **Speech-to-Text** | Faster-Whisper (`small` / `base`, `int8` CPU) | `MIT` | ~500 MB – 1 GB RAM |
| **Text-to-Speech** | Kokoro-82M (Primary) / Piper TTS (Fallback) | `Apache 2.0` / `MIT` | ~400 MB RAM |
| **PDF & Web Ingestion** | Docling + Crawl4AI | `MIT` / `Apache 2.0` | ~1.2 GB RAM (during ingestion only) |
| **Vectors & Persistence** | ChromaDB (`all-MiniLM-L6-v2`) + SQLite | `Apache 2.0` / `Public Domain` | ~300 MB RAM + local disk |
