# 5–10 Minute Demonstration Script

**Phrase:** `"K12 B2B Sales"`  
**Disclosure Note:** If running without local `sentence-transformers`/`Ollama`, explicitly state that the demo is using the isolated `EDXSO_E2E_TEST_AI_DOUBLES=true` test configuration, and never present test doubles as live model inference.

| Time | Screen | Action & Expected Result | Talking Points |
| :--- | :--- | :--- | :--- |
| **0:00–0:40** | `README` / Workspace | Introduce EDXSO's K12 outreach problem | Finding school influencers manually is slow; our tool starts from a phrase. |
| **0:40–1:30** | Discovery Workspace (`/`) | Show `"K12 B2B Sales"`, Demo Mode (`SYNTHETIC`), disabled Authorised Provider; click **Start Discovery** | Explain 3-mode compliance & why LinkedIn has no unrestricted public search API. |
| **1:30–2:30** | Progress & Posts (`/posts`) | Show `READY_FOR_ANALYSIS`, open 5 posts | Point out `DEMO` badges, author, date, snippet, and commenter counts. |
| **2:30–3:30** | Progress / CLI `people` | Highlight cross-post deduplication | Show how Radhika, Sanjay, and Priya appear once with `2/5` engagement breadth. |
| **3:30–5:30** | Progress → Results | Click **Run AI Analysis & Ranking** | Explain field-aware MiniLM + Qwen3 (`temp=0`) + prompt-injection isolation. |
| **5:30–6:45** | Ranked Dashboard | Show Supported, Provisional & Insufficient (`NULL`) groups | Explain 6-criterion weights, `NOT_ASSESSABLE` vs `0`, and `N/A` demo confidence. |
| **6:45–7:30** | Profile Detail Drawer | Click **Inspect** on Radhika Nair | Show verified `supporting_text` spans, 6 criteria, and linked posts. |
| **7:30–8:15** | Export CSV & JSON | Click **Export CSV** & **Export JSON** | Highlight OWASP formula-injection neutralization and pipe-delimited traceability. |
| **8:15–9:00** | Diagnostics (`/diagnostics`) | Show truthful dependency status | Summarize Architecture v2.2, production provider path, and Q&A. |
