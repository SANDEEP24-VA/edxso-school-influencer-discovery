# User Guide

1. **Start Backend & Frontend:**
   - Backend: `cd backend; uvicorn app.main:app --workers 1`
   - Frontend: `cd frontend; npm run dev`
   - Open `http://127.0.0.1:5173`.
2. **Run Discovery:**
   - On **Discovery Workspace**, keep `"K12 B2B Sales"` (or enter any 1–200 char phrase), choose **Demo Dataset** (`SYNTHETIC`) or **Manual Import** (`USER-SUPPLIED`), and click **Start Discovery**.
3. **Inspect Progress & Posts:**
   - Watch the 8-stage progress stepper reach `READY_FOR_ANALYSIS`, inspect the 5 discovered posts, and click **Run AI Analysis & Ranking**.
4. **Review Ranked Results & Export:**
   - Review **Sufficiently Supported Matches**, **Provisional Matches**, and **Insufficient Evidence** (`NULL` score) separately.
   - Click **Inspect** on any person to view the 6-criterion breakdown, verified evidence spans, and associated posts.
   - Click **Export CSV** or **Export JSON** to download formula-safe, traceable results.
