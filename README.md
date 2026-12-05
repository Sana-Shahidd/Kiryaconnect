# KiyaContact — WhatsApp orders, live stock and khata for a kiryana store

HackSphere Round 2. Customers send text, voice notes or list photos; the bot asks **one question at a time**,
checks live stock, prices and credit **in code**, and sends anything risky to the owner as a one-tap decision.

## Run (2 minutes)
Python 3.9+ (no packages) and Node 18+.

    cp .env.example .env            # put your GEMINI_API_KEY in it
    cd web && npm install && npm run build && cd ..
    python server.py                # open http://localhost:8000

Dev mode: `python server.py` and, in a second terminal, `cd web && npm run dev` (http://localhost:5173).

## Screens (icons for a non-technical owner)
| Icon | Screen | What it does |
|---|---|---|
| 🏠 | Home | Landing page, the first screen: today's prices from the catalog, buttons into chat and the owner pages. |
| 💬 | Chat | WhatsApp-style chat per customer: type, 🎤 record, 📎 attach a voice note or list photo. Answer buttons for every question. 🔊 reads replies aloud. |
| 🗂️ | Orders | Live board: 🆕 New · ❓ Needs clarification · 📦 Packed · 🚚 Delivered, plus today's orders, sales, khata and low-stock alerts. Tap a card for the bill (v2 changes highlighted), PDF in English/Urdu, WhatsApp, and ✏️ correct a wrong item (the bot learns 🧠). |
| 👆 | Decide | Decision cards: credit from new numbers or over limit, packed-order changes and duplicates (Approve / Reject, rejecting asks twice); complaints and questions (Done with an optional reply, or Skip). |
| 📦 | Stock | Stock bars, today's price and stock editing, ⬇️ stock sheet, 📥 load a new catalog CSV or customers JSON. |
| 📒 | Khata | Credit per customer with a 🟢🟡🔴 bar, ⬇️ daily sales & credit ledger (CSV). |
| 🔍 | Details | Trace per message: pipeline steps, extracted JSON, risk flags, model, tokens, time. ▶️ run a message file (`phone: message` per line). |

## Architecture
| File | Job | Model? |
|---|---|---|
| `llm.py` | Speech-to-text / OCR / text → JSON (`item, quantity, unit, brand, confidence`, intent, edits) | **Yes, only here** |
| `engine.py` | Units (dedh=1.5, paao=250 g, darjan=12), matching (aliases, fuzzy, customer history, learned corrections), stock, bulk prices, credit, risk checks, questions, edits, invoices, exports | No |
| `server.py` | HTTP API + serves the app | No |
| `web/` | React front end (same design as our Flood Relief Planner) | No |
| `data/` | `catalog.csv`, `customers.json`, `settings.json` — read at start, replaceable from the Stock screen | — |

Pipeline: message → (voice: speech-to-text, photo: OCR) → language detection → JSON → duplicate check → intent
(order / edit / complaint / answer) → matching → unit normalisation → household sanity → unit conflict →
stock + substitute with exact price difference → credit check → one question → confirm → stock, khata, ledger, bill.

Short replies to an open question (haan, nahi, 2, 5) are handled in code with no model call.
If no model key works, text goes to a small rule parser and the trace says so; voice and photos then ask the customer to type.

## Rules
- Ask one clear question at a time; never guess on money (price-changing choices, quantities, credit).
- `chawal` → ranked by this customer's history; asks only when the choice changes the price.
- Household quantity above `household_max` (catalog) → "That is 500 kg, did you mean 5 kg?".
- `2 anday` → "2 eggs or 2 dozen?".
- Same sender, same content within `duplicate_window_seconds` (120) → not booked twice, owner told.
- New number on credit above `new_number_credit_max` (Rs 5,000), or any customer over their limit → owner approval.
- Complaints and questions → owner queue.
- Edits after confirm change only affected lines, adjust stock and khata, send highlighted v2. Packed or delivered → owner must approve.
- Owner corrections are saved (`learned`) and used first next time: per customer, and for everyone unless the word means several items (like `chawal`).

## Limits
- PDF invoices (`/invoice/<id>.pdf?lang=en|ur`) are written by a headless Chrome, Edge or Chromium (set `CHROME_PATH` if needed). Without one, a print page opens instead.
- Real two-way WhatsApp needs Meta Cloud API keys (see `WHATSAPP.md`); it has been tested only against a simulated server.
- The Docker image has not been built or tested.
- State is one JSON file (`out/state.json`); 🔄 Reset in Details reloads the data files.
