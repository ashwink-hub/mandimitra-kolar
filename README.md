# 🌾 MandiMitra
**Voice-First Agricultural Market Intelligence & Net-Realisation Platform**

> **Most agri-apps show mandi prices. MandiMitra helps farmers answer what actually puts more money in their pocket—in their own language, over voice.**

[![Live Demo](https://img.shields.io/badge/Demo-mandimitra--kolar.onrender.com-16a34a?style=for-the-badge)](https://mandimitra-kolar.onrender.com/demo)
[![Telephony Bridge](https://img.shields.io/badge/Exotel%20Bridge-Live%20WebSocket-0ea5e9?style=for-the-badge)](https://mandimitra-exotel-bridge.onrender.com/healthz)
[![Language](https://img.shields.io/badge/Voice%20AI-Tamil%20First-f59e0b?style=for-the-badge)](#live-multi-turn-tamil-voice-flow)

🎥 **[Watch the End-to-End Tamil Voice Demo Video (Google Drive)](https://drive.google.com/file/d/1geSAod2H7rhyq76w-cPJSfIaGQNC34rh/view?usp=sharing)**

---

## ⚡ Why This Matters (The Business Thesis)

A farmer can spend an entire season growing a crop and still lose margin on the final sale because:
1. **Highest price ≠ highest profit:** A mandi quoting ₹16/kg can net less than a local buyer at ₹12/kg once transport, mandi fees, loading, and spoilage are deducted.
2. **Low-connectivity & low-friction reality:** Smallholder farmers don't want complex dashboards—they need natural **voice conversations** in regional languages (starting with **Tamil**) and **explicit consent** before any logistics action is triggered.

**MandiMitra** combines conversational voice AI, persistent session memory, net-realisation economics, and consent-gated booking workflows into a scalable market-access layer for Indian agriculture.

---

## 🎙️ Live Multi-Turn Tamil Voice Flow (Proven End-to-End)

Real multi-turn Tamil conversation (**Groq Whisper STT → n8n Agent → Neon Postgres Memory → Tamil Neural TTS**) tested across three consecutive turns:

- **Turn 1 — Live Mandi Price Discovery (Tamil Voice In → Voice Out):**
  - **Farmer asks:** Kolar tomato price today for their produce.
  - **MandiMitra responds:** Gives Kolar market price range (`₹3` min to `₹20` max, `₹10/kg` average) in natural Tamil.
- **Turn 2 — Context Memory + Net-Profit Comparison + Consent Gate:**
  - **Farmer compares:** Local buyer at `₹12/kg` vs. alternate market at `₹16/kg` for the same `300 kg` batch.
  - **MandiMitra calculates:** `₹3,600` local realization vs. `~₹4,110` net realization after transport & costs (**`~₹510` higher net profit**), then asks for explicit confirmation (`ஆம் / இல்லை`) before booking transport.
- **Turn 3 — Consent-Gated Action Execution:**
  - **Farmer confirms:** Requests booking now.
  - **MandiMitra executes:** Logs the consent-gated transport booking flow with clear demo-mode safety disclosure.

---

## 🏗️ System Architecture

```text
[Farmer Voice / Browser / Exotel Voicebot]
                 │
                 ▼  (WebSocket / Audio Stream)
[Exotel Bridge (Render) & FastAPI Demo (/demo)]
                 │
                 ▼
[Groq Whisper STT (Tamil)] ──► [n8n Conversational Agent]
                                       │
                        ┌──────────────┴──────────────┐
                        ▼                             ▼
             [Neon Postgres Memory]       [Net-Realisation & Guardrails]
             (Multi-turn context)         (Price vs. transport/fees/consent)
                        │
                        ▼
             [Tamil Neural TTS → Audio Reply]
```

### Core Components
- **Conversational Agent & Orchestration (`n8n`):** Handles multi-turn intent routing, net-profit reasoning, and explicit consent checks.
- **Persistent Memory (`Neon Postgres`):** Maintains conversation context across turns so farmers don't repeat crop or quantity details.
- **Speech & Voice Pipeline (`Groq Whisper` + Tamil Neural TTS):** Transcribes Tamil speech and synthesizes natural Tamil voice responses.
- **Telephony & Web Bridge (`Render` + `Exotel` WebSocket):** Bridges voice/WebSocket streams (`wss://mandimitra-exotel-bridge.onrender.com/media`) and serves the `/demo` Kolar simulator & Judge X-Ray view.
- **Modular Backend (`FastAPI` & Python):** Clean separation across request handling, market pricing, net-value/spoilage/geo calculations, consent-gated booking logic, and security/webhook controls.

---

## 💰 Business Model & Path to Scale

MandiMitra starts as a voice-first advisory assistant and scales into a **B2B & market-access infrastructure layer**:

| Stakeholder | Value Delivered | Monetization / Commercial Path |
| :--- | :--- | :--- |
| **FPOs & Cooperatives** | Better selling timing, net-margin clarity, and coordinated dispatch | B2B SaaS / per-member or cooperative workflow plans |
| **Logistics & Cold-Chain Partners** | High-intent, consent-verified transport/storage enquiries | Verified partner lead/dispatch facilitation fees |
| **Institutional Buyers & Agri-Enterprises** | Structured supply visibility & regional procurement intelligence | Enterprise data & procurement workflow agreements |

### Rollout Roadmap
1. **Phase 1 (Current):** Kolar pilot workflow, multi-turn Tamil voice pipeline, net-realisation logic, and consent-gated booking flow.
2. **Phase 2 (Next):** Live official mandi feeds (Agmarknet / `data.gov.in`), field-calibrated transport/spoilage cost curves, and expanded regional dialects.
3. **Phase 3 (Scale):** Verified FPO, warehouse, and fleet partner integrations across high-volume horticultural clusters.

---

## 🛡️ Trust, Guardrails & Honest Prototype Status

- **Consent-First Actions:** No booking or external action proceeds without explicit user confirmation.
- **Transparent Assumptions:** Current demo runs with demonstration/sample pricing and simulated bookings where live partner APIs or PSTN trial provisioning are not yet connected; official feeds and partner verifications plug in cleanly via modular service boundaries.
- **Privacy & Safety:** Built with input validation, webhook/API security patterns, and explicit simulation disclosures.

---

## 🚀 Quick Start (Local)

```bash
git clone [https://github.com/ashwink-hub/mandimitra-kolar.git](https://github.com/ashwink-hub/mandimitra-kolar.git)
cd mandimitra-kolar
pip install -r requirements.txt
python -m mandimitra.cli seed-demo
python -m mandimitra.cli serve
```

- **Interactive Demo UI:** `http://127.0.0.1:8000/demo`
- **API Docs:** `http://127.0.0.1:8000/docs`
- **Test Suite:** `pytest`
