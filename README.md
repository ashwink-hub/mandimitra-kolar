# 🌾 MandiMitra
**Voice-First Agricultural Market Intelligence & Net-Realisation Platform**

> **Most agri-apps show mandi prices. MandiMitra helps farmers answer what actually puts more money in their pocket—in their own language, over voice.**

[![Live Demo](https://img.shields.io/badge/Demo-mandimitra--kolar.onrender.com-16a34a?style=for-the-badge)](https://mandimitra-kolar.onrender.com/demo)
[![Telephony Bridge](https://img.shields.io/badge/Exotel%20Bridge-Live%20WebSocket-0ea5e9?style=for-the-badge)](https://mandimitra-exotel-bridge.onrender.com/healthz)
[![Language](https://img.shields.io/badge/Voice%20AI-Tamil%20First-f59e0b?style=for-the-badge)](#live-multi-turn-tamil-voice-flow)

---

## ⚡ Why This Matters (The Business Thesis)

A farmer can spend an entire season growing a crop and still lose margin on the final sale because:
1. **Highest price ≠ highest profit:** A mandi quoting ₹16/kg can net less than a local buyer at ₹12/kg once transport, mandi fees, loading, and spoilage are deducted.
2. **Low-connectivity & low-friction reality:** Smallholder farmers don't want complex dashboards—they need natural **voice conversations** in regional languages (starting with **Tamil**) and **explicit consent** before any logistics action is triggered.

**MandiMitra** combines conversational voice AI, persistent session memory, net-realisation economics, and consent-gated booking workflows into a scalable market-access layer for Indian agriculture.

---

## 🎙️ Live Multi-Turn Tamil Voice Flow (Proven End-to-End)

Real multi-turn Tamil conversation (**Groq Whisper STT → n8n Agent → Neon Postgres Memory → Tamil Neural TTS**) tested across three consecutive turns:

* **Turn 1 — Live Mandi Price Discovery (Tamil Voice In → Voice Out):**
  * **Farmer asks:** Kolar tomato price today for their produce.
  * **MandiMitra responds:** Gives Kolar market price range (`₹3` min to `₹20` max, `₹10/kg` average) in natural Tamil.
* **Turn 2 — Context Memory + Net-Profit Comparison + Consent Gate:**
  * **Farmer compares:** Local buyer at `₹12/kg` vs. alternate market at `₹16/kg` for the same `300 kg` batch.
  * **MandiMitra calculates:** `₹3,600` local realization vs. `~₹4,110` net realization after transport & costs (**`~₹510` higher net profit**), then asks for explicit confirmation (`ஆம் / இல்லை`) before booking transport.
* **Turn 3 — Consent-Gated Action Execution:**
  * **Farmer confirms:** Requests booking now.
  * **MandiMitra executes:** Logs the consent-gated transport booking flow with clear demo-mode safety disclosure.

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
