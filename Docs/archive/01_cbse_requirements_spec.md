# Requirements Specification: CBSE Audio-to-Audio Tutor (Local MVP)
**Version:** 1.2 | **Scope:** Local-Mode MVP | **Curriculum:** Indian CBSE (NCERT Classes 6–8)

---

## 1. Product Vision & Scope
* **Objective:** Build a friendly, human-like conversational audio tutor grounded strictly in **NCERT textbooks (Classes 6, 7, and 8)** for Science, Mathematics, Social Science, and English.
* **Pedagogical Goal (NEP 2020 Aligned):** Prioritize conceptual clarity, everyday Indian analogies, and competency-based practice over rote memorization.
* **MVP Boundaries:** Local execution on standard hardware (8–16GB RAM), zero runtime cost, no external multi-tenant auth, and permissive open-source licenses (`MIT` / `Apache 2.0`).

---

## 2. User Personas
1. **Student (Classes 6–8, Ages 11–14):**
   * *Needs:* Zero-friction voice interaction, encouraging mentor tone, visual cues (*Listening / Thinking / Speaking*), short spoken explanations, and visual NCERT diagrams/formulas on screen.
2. **Content Curator / Admin (Developer / Teacher):**
   * *Needs:* PIN-protected admin view to upload NCERT chapter PDFs, verify extracted diagrams/concepts, monitor service health, and adjust system configs without code changes.

---

## 3. Functional Requirements (FR)

### FR-1: Tri-Modal Pedagogical Workflow
* **Mode A — Guided Walkthrough (`Explain`):** Auto-segments each NCERT chapter into 4–5 **Micro-Concepts** during ingestion; teaches one concept in 3–4 sentences, shows key terms/diagrams, and checks understanding before advancing.
* **Mode B — Interactive Doubt Solving (`Doubt`):** Open audio Q&A grounded strictly in the selected NCERT chapter.
* **Mode C — NCERT Exam Prep (`Practice`):**
  * *Socratic Homework Guardrail:* Provides **Step-1 hints** for NCERT back-exercise problems instead of giving away direct answers.
  * *CBSE Competency Quiz:* Generates 3-question mini-quizzes (**MCQs, Fill-in-the-Blanks, Assertion-Reason**).

### FR-2: Class-Adaptive Persona & Safety Guardrails
* **Grade Calibration:** Automatically adjusts vocabulary and rigor (`Class 6`: concrete/story-driven; `Class 7`: cause-and-effect/activity-based; `Class 8`: formal NCERT terminology + analytical reasoning).
* **Indian English & NCERT Vocabulary:** Accurately transcribes Indian accents and domain terms (*Kharif, Rabi, Panchayat, Mansabdar*).
* **Syllabus-Only Boundary:** Politely redirects off-syllabus or inappropriate queries back to the active NCERT chapter when retrieval relevance falls below threshold (`< 0.35`).

### FR-3: Synchronized Dual-Output Response
* **Spoken Channel:** Phonetic, TTS-friendly English (e.g., *"CO two"*, *"three-fourths"*, *"x squared"*).
* **Visual Channel (`NCERT Study Card`):** Clean Markdown containing key definitions, formulas, bulleted takeaways, **`ncert_citation`** (*Class, Subject, Chapter, Page*), and **`diagram_url`** (extracted NCERT figure PNG).

### FR-4: NCERT Knowledge Ingestion
* Bulk/single PDF upload tagged with `{class, subject, chapter_no, chapter_title}`.
* Extracts body text, **"Do You Know?" / "Activity" boxes**, tables, equations, and embedded diagrams (`PNG`) with captions.
* Optional supplementary URL ingestion for curated educational articles.

### FR-5: Caching & Local Progress Tracking
* **Semantic & Audio Cache:** Reuses generated text and `.wav` audio for recurring standalone chapter questions (`similarity >= 0.94`) with zero LLM token usage.
* **Transition Fillers:** Plays pre-cached warm mentor phrases (*"Accha, great question! Let's check your chapter..."*) while the LLM generates responses.
* **Mastery State:** Tracks per-chapter `concepts_completed`, `quiz_scores`, and `bookmarks` locally.

---

## 4. Non-Functional Requirements (NFR)
* **Latency:** `< 1.5 seconds` from end of student speech to start of tutor audio playback.
* **Reliability & Fallback:** Automatic LLM provider failover (`Cloud Free Tier` -> `Secondary Free Tier` -> `Local 3B Model`) with friendly UI error states.
* **Centralized Configuration:** Zero hardcoded prompts, thresholds, or model names; all settings hot-reloadable via REST.
* **Observability:** `/health` endpoints, structured JSON logs with `trace_id`, and per-turn token/latency metrics.
* **Data Privacy:** 100% local storage (SQLite, ChromaDB, local audio/image disk); transient voice capture.

---

## 5. UI/UX Screen Requirements (3 Screens)
1. **CBSE Launchpad:** Config-driven selector for **Class (6/7/8)** -> **Subject** -> **NCERT Chapter** (showing progress bar & micro-concept count).
2. **Interactive Tutor Stage:**
   * Mode switcher (`Guided Lesson` | `Ask Doubt` | `NCERT Quiz`).
   * Animated Tutor Avatar + color-coded state ring (`Ready`, `Listening`, `Thinking`, `Speaking`) + large **Tap-to-Speak** mic button + text fallback bar.
   * Synchronized **NCERT Study Card** (definitions, extracted diagram, page citation, and quick-action chips: *"Explain simpler"*, *"Give example"*, *"Next concept"*, *"Hint please"*).
3. **Curator & Config Drawer (PIN-Protected):** NCERT PDF uploader, ingestion status table, diagram preview, service health badges, and live Config Editor.
