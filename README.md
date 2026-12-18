# EchoDesk

**AI customer support agent with long-term memory powered by Hindsight (Vectorize), Groq, FastAPI, SQLite, and React.**

Every conversation leaves ripples; memory is visible. EchoDesk pairs one isolated Hindsight memory bank per customer (`customer-<id>`) with an editorial dark-ink & amber workspace so support agents see *what* the AI remembers, *where* each phrase came from, *how confident* past fixes are, and *when* a customer is about to churn.

---

## Architecture Diagram

```mermaid
flowchart LR
    UI["React + Vite 3-Zone UI\n(Constellation | Chat | Briefing)"] -->|/api/* proxy| API["FastAPI Backend"]

    subgraph Core_Services ["Core Services"]
        API --> HS["HindsightService\n(hindsight-client)"]
        API --> GQ["GroqService\n(AsyncGroq)"]
        API --> INT["Intelligence Engine\n(Decay + Radar + Graph)"]
    end

    HS -->|acreate_bank / aretain / arecall / areflect / alist_memories / adelete_bank| HINDSIGHT[("Hindsight Memory Server\n1 Bank per Customer")]
    GQ -->|Chat + X-Ray + Time-Travel + Signals| GROQ["Groq LLM API"]
    INT --> DB[("SQLite (echodesk.db)\nCustomers, Tickets, Outcomes, Signals")]
    API --> DB
```

---

## Core Hindsight Operations (`hindsight-client`)

EchoDesk uses verified async methods on `hindsight_client.Hindsight`:

1. **Retain (`aretain`)**: Stores every customer/agent exchange and every `"Did this fix it?"` (`worked` / `failed`) feedback outcome into the customer's bank.
2. **Recall (`arecall`)**: Retrieves relevant past issues, preferences, and fix outcomes using Hindsight TEMPR search before Groq drafts a reply.
3. **Reflect (`areflect`)**: Synthesizes the **10-Second Pre-Call Briefing** (`who_they_are`, `recurring_issues`, `what_works`, `what_to_avoid`) over the customer's memory bank.
4. **Bank Management (`acreate_bank`, `alist_memories`, `adelete_bank`)**: Initializes isolated per-customer banks, populates the **Memory Constellation**, and powers **Forget Me**.

---

## 7 Unique Features

1. **Memory X-Ray**: Highlights phrases in agent replies that came from memory; clicking a phrase shows the original memory + date and ripples the matching node in the Memory Constellation (`X` to toggle).
2. **Time-Travel Toggle**: Replays any reply with memory **OFF** side-by-side against the memory-grounded reply (`T` on latest reply).
3. **Fix Confidence Meter**: Calculates exponentially time-decayed success rates (21-day half-life) for past solutions so recent outcomes outweigh stale ones.
4. **Pre-Call Briefing**: Uses `areflect` to generate a 10-second agent briefing before replying.
5. **Contradiction Alert**: Detects conflicts between new claims and stored memories (e.g., Maya Lin moving from San Francisco to Austin) and lets the agent confirm which truth to retain.
6. **Frustration Radar**: Scores customer sentiment across visits (`0–100`), plots a trend sparkline, and triggers an **At-Risk** churn alert when frustration escalates.
7. **Forget Me**: Permanently deletes a customer's Hindsight bank (`adelete_bank`) with a visible node-dissolve animation in the Memory Constellation.

---

## Quickstart

### 1. Configure Environment Variables

Copy `.env.example` to `.env` and add your Groq API key (and Hindsight URL/key if using Hindsight Cloud):

```bash
cp .env.example .env
```

Required keys in `.env`:
- `GROQ_API_KEY`: Your Groq API key (`gsk_...`)
- `HINDSIGHT_BASE_URL`: `http://localhost:8888` (local) or `https://api.hindsight.ai` (cloud)
- `HINDSIGHT_API_KEY`: Optional for local, required for Hindsight Cloud

### 2. Optional — Run Hindsight Locally with Groq

In a dedicated virtual environment or terminal:

```bash
pip install hindsight-api
set HINDSIGHT_API_LLM_PROVIDER=groq
set HINDSIGHT_API_LLM_API_KEY=gsk_your_groq_api_key_here
hindsight-api
```

### 3. Run the FastAPI Backend

```powershell
cd backend
.venv\Scripts\python.exe -m app.seed
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Once Hindsight is running, populate the 3 seeded customer memory banks:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/customers/maya-lin/seed-hindsight
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/customers/marcus-vance/seed-hindsight
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/customers/elena-rostova/seed-hindsight
```

### 4. Run the React (Vite) Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### 5. Run Tests & Production Build

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -v

cd ..\frontend
npm run build
```

---

## Keyboard Shortcuts

| Key | Action |
| --- | --- |
| `1` / `2` / `3` | Switch between Maya Lin, Marcus Vance, and Elena Rostova |
| `X` | Toggle Memory X-Ray highlights |
| `T` | Toggle Time-Travel comparison on the latest agent reply |
| `Enter` | Send simulated customer message (`Shift+Enter` for newline) |
| `?` | Open/close keyboard shortcuts modal |

---

## 3-Minute Demo Script

### `0:00 – 0:45` · Maya Lin (`1`) — Memory X-Ray & Contradiction Alert
1. Open **Maya Lin** (*Acme Robotics*, Pro). Point out the 3-zone dark-ink Echo layout: **Memory Constellation** (left), **Conversation** (center), and **Agent Briefing** (right).
2. Notice the amber **Contradiction Alert** banner: stored profile says *San Francisco, CA*, while Maya mentioned moving to *Austin, TX*. Click **Update to New** — SQLite updates and Hindsight retains the verified location.
3. Click the amber **Memory X-Ray** phrase `"exponential backoff with jitter"` inside her latest reply. Show the inline original memory & date, and watch the matching node ripple in the Memory Constellation.

### `0:45 – 1:40` · Marcus Vance (`2`) — Frustration Radar, Fix Confidence & Live Loop
1. Press `2` to switch to **Marcus Vance** (*Northstar Freight*, Enterprise).
2. Point to the **Frustration Radar** (`88/100 · CHURN RISK` sparkline) and **Fix Confidence Meter** (`Clear browser cache & cookies` at `0%` after 2 failures).
3. Send a new message from Marcus: *"Our dispatchers are still getting SAML errors after rotating certs — what should we check next?"*
4. Watch Hindsight **recall** his history, Groq tailor a concise executive reply skipping cookie-clearing steps, and **retain** the new turn. Click **Worked** under `"Did this fix it?"` and show the Fix Confidence Meter & Constellation update.

### `1:40 – 2:30` · Elena Rostova (`3`) — Time-Travel Toggle
1. Press `3` to switch to **Elena Rostova** (*Atelier Studio*, Starter).
2. Press `T` (or click **Time-Travel** on her latest reply) to replay her Cloudflare SSL question with **Memory OFF** side-by-side against **Memory ON**. Contrast generic stateless troubleshooting with her personalized *Cloudflare CNAME DNS-Only (grey cloud)* dashboard instructions.

### `2:30 – 3:00` · Forget Me (`adelete_bank`)
1. In Elena's **Agent Briefing** panel, click **Forget Me (Delete Memories)** → **Confirm Delete Bank**.
2. Watch the **Memory Constellation** nodes dissolve and fade out, leaving an empty bank (`wiped`) and confirming full customer memory erasure.
