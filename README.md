# User Guide / 사용자 가이드 — where-is-it AI (MVP)

- [English](#english)
- [한국어](#한국어)

> **Developers:** how to install, run, test and evaluate, the test scenarios with their AC numbers, and where each file is: [section 7](#7-developer-guide-run-test-and-evaluate).
> **개발자:** 설치·실행·테스트·평가 방법, AC 번호가 붙은 테스트 시나리오, 파일 위치: [7절](#7-개발자-안내-실행-테스트-평가).

---

<a id="english"></a>

# English

> 2026 Fall · AI Capstone Design · MVP User Guide

---

## 1. Service Introduction

| | |
|---|---|
| **Team number** | `Group 8` |
| **Team name** | `Oilil7` |
| **Service name** | **where-is-it AI** |
| **Target users** | University students who often lose everyday items (glasses, wallet, card, earphones, etc.) **inside their own room** |

**Problem we solve**
When you need an item, you often don't remember where you last put it, so you search the same places again and again. Where-Is-It AI uses a camera in your room to tell you **where an item is now, or where it was last seen**, using only what the camera actually saw.

**How it works:** **Detect → Save → Search → Explain**
1. **Detect** – A phone in the room takes a photo at a set interval, and Gemini 3.8 Flash finds the objects in it.
2. **Save** – Each object's location (e.g. "on the desk next to the laptop"), time and confidence is saved.
3. **Search** – You ask a question such as "Where are my glasses?" in English or Korean.
4. **Explain** – You get an answer with the location, time and confidence. If there is no evidence, it says "not found" instead of guessing.

**Core features available in this MVP**
- **Finds everyday small items:** glasses, wallet, keys, earphones, a water bottle, a pen, lipstick, a laptop … anything the camera can see
- **7 key items get extra support:** glasses, wallet, card, earphones, phone, charger and hair tie are tested most carefully and have one-tap question buttons
- Natural-language questions in **English and Korean**
- Answer types: **Visible now / Last seen / Possibility (not confirmed) / Not found / Please clarify**
- Confidence rule: only detections at **75% or higher** are stated as facts; 100% is never shown
- **Private rooms:** each camera phone is its own room. Only phones that know that camera's **ID + PIN** can see its records
- Descriptive questions: "Where is my **black** laptop?", "my **big** one"
- AI answers from records (RAG): "What was on my desk this morning?", "Where do I usually leave my keys?"
- **What's on a place:** "What's on the desk?", "What do you see?", "책상 위에 뭐 있어?" lists every item there
- **"Did you mean…?":** if you name a place the camera never saw ("table", but it only saw a desk), it asks which place you meant instead of guessing; if two items match ("my black pen" with two black pens), you pick one
- **Voice:** **Talk** to it like a voice assistant (English or Korean), or press **Listen** to hear an answer
- **Home cameras:** a CCTV or home Wi-Fi camera can be the room's camera instead of a phone, through a small program on a computer at home (section 7.3)
- One-tap question buttons for the 7 key items, optional named zones, and deleting your own history

---

## 2. How to Run and Access

### 2.1 Addresses

| What | Address |
|---|---|
| Ask page (your own phone/laptop) | `https://34-56-40-29.sslip.io/` |
| Camera page (the phone that watches the room) | `https://34-56-40-29.sslip.io/camera` |
| Zone drawing page (optional) | `https://34-56-40-29.sslip.io/zones` |

### 2.2 Supported environment

- **Browser:** Chrome (Android, PC) or Safari (iPhone, Mac), recent versions. No app install needed.
- **Devices:** two devices are recommended
  - **Camera device:** a phone, a tablet (or a laptop with a webcam) that stays in the room
  - **Asking device:** your own phone or a laptop
- **HTTPS is required** for the camera page and for voice (browsers only allow the camera and microphone on HTTPS pages).
- **Voice:** Chrome, Edge or Safari, with microphone permission. Headphones work best.

### 2.3 What you need

- A browser on two devices
- The **invite code** to set up a camera (section 5.1)

Everything runs on our live server. There is nothing to install.

---

## 3. Core Feature Walkthrough

**Your role:** a university student who keeps misplacing small items in your room.
**Goal:** set up a camera in your room, then ask "Where are my glasses?" from your own phone and get an answer based on camera evidence.

### Step 1. Set up the camera phone (about 1 minute)
1. On the camera phone, open `https://34-56-40-29.sslip.io/camera`.
2. Enter:
   - **Room name:** e.g. `Lae's room`
   - **Invite code:** `5117`
   - **PIN:** 4–6 digits you choose, e.g. `2580`
3. Tick the box to agree to camera monitoring, then press **Set up camera**. The page shows your **Camera ID** (e.g. `4bff35aa`). You need it to connect the asking device.

### Step 2. Start the camera 
1. Choose the interval. Use **every 10 s (live demo)** to try it now. (15 min is the lowest-cost option for everyday use. You can also choose 20 s, 1 min, 5 min or 10 min.)
2. Press **Start camera** and allow camera access.
3. Place the phone so it sees your desk or bed, plugged in and with this page open.
4. Put a few items in view: glasses, wallet, phone, earphones, etc.
5. After each photo, the status line shows what was found, e.g. `1:03:51 PM: glasses, phone (2350 ms)`.

### Step 3. Connect your own phone as an asking device 
1. On your own phone or laptop, open `https://34-56-40-29.sslip.io`.
2. Under **Connect your room**, enter the **Camera ID** and **PIN** → **Connect**.
   (Or open **Have a room link instead?** and paste the **room link** from the camera page.)

### Step 4. Ask a question
Type in the **Ask where-is-it** box and press **Ask** (or tap one of the item buttons below it). Example inputs:

| Example question | What it tests | Expected result | Related AC |
|---|---|---|---|
| `Where are my glasses?` | Basic search (current location) | **Visible now** with the place, time and confidence (≥ 75%) | AC-03 |
| `안경 어디 있어?` | Korean question → Korean answer | The same result in Korean, with a Korean place name | AC-13 |
| `Where is my black wallet?` | Search by appearance | An answer about the black wallet only | AC-02, AC-03 |
| `Where is my cable?` | Ambiguous word → asks you to clarify | **Please clarify**: "charger or earphones?"; no place is guessed | AC-02 |
| `Where is my umbrella?` | Item never seen → safe "not found" | **Not found**, with no place, time or confidence | AC-06 |
| `What was on my desk this morning?` | AI answer from records (RAG) | Marked "AI answer from camera records"; only places the camera recorded; never 100% | AC-02, AC-06 |
| `What's on the desk?` | List of what is at a place | Every item on the desk in the latest photo, each with its confidence; weak ones only as "possibly (not confirmed)" | AC-15 |
| A place the camera never saw, e.g. `What's on the sofa?` | Asks instead of guessing | "I haven't seen a sofa in this room…" with choices of places it did see; tap one, and it remembers your choice for this room | AC-16 |

### Step 5. Test "last seen"
1. Move your glasses out of the camera's view (e.g. into a drawer).
2. Wait for one or two more photos, then ask `Where are my glasses?` again.
3. The answer now says where and when the glasses were **last seen** (AC-04, AC-05).

### Step 6 (optional). Name your own zones
1. On the camera page, press **Save test photo**.
2. Open `https://34-56-40-29.sslip.io/zones` → **Load latest camera photo**.
3. Click the corners of an area, type a name such as `on my desk` → **Finish zone** → **Save zones to server**.
4. From the next photo on, answers use your zone names.

### Step 7 (optional). Talk instead of typing
1. Press the **Talk** button (sound waves) next to **Ask** and allow the microphone.
2. Say `Where are my glasses?` (or `안경 어디 있어?`). It answers out loud right away, and you can interrupt it.
3. Under each spoken reply, the written answer and its label show exactly what the camera recorded (AC-17).
4. Say `thank you` or `그만` to end. To hear a typed answer instead, press **Listen** under it.

---

## 4. Expected Results and How to Check Them

### 4.1 Answer screen
Each answer appears as a chat bubble with a **label**, a sentence, and the time and confidence.

| Label | When | Example answer |
|---|---|---|
| **Visible now** | Seen in the latest photo, ≥ 75% | "Your phone is on the desk next to the laptop — visible in the current camera view (at 1:03 PM today, 94% confidence)." |
| **Last seen** | Not visible now, but confirmed earlier | "Your glasses are not visible in the current camera view. They were last seen on the bedside table at 10:04 AM today (91% confidence)…" |
| **Possibility — not confirmed** | Only a weak detection (< 75%) | "…Possibility (not confirmed): a low-confidence detection (58%) at 12:04 PM today suggests it might be on the bed. You could check there first." |
| **Not found** | No evidence | "…I couldn't find your card in the available camera records. It may be inside a bag, drawer or cupboard…" |
| **Please clarify** | The word could mean more than one item | "Which item do you mean: your charger or your earphones?" |

Korean questions get the same labels in Korean: 지금 보임 / 마지막으로 본 곳 / 가능성 — 확인되지 않음 / 찾지 못함 / 다시 알려 주세요.
Answers written by the AI from your records are marked **"AI answer from camera records"** under the bubble.

### 4.2 How to check the result
- **Compare with the real room:** the location in the answer should match where the item actually is (or was).
- **Quick buttons:** tap an item button (glasses, wallet, …) under the Ask box to check each of the 7 key items in one tap.
- **Settings → Storage:** shows the number of photos stored and the time of the last photo, which tells you whether the camera is sending.
- **Privacy check (optional, needs two camera devices):** set up a second camera as another room with different items in view. Ask `Where are my glasses?` in each room (**Rooms → Switch**). Each room answers only from its own camera.

### 4.3 Trying again with different inputs
- **Different items:** move items around and wait for the next photo, then ask again.
- **Different questions:** try the examples in step 4, or your own wording ("Where did I leave my AirPods?", "충전기 어디 있어?").
- **Start fresh:** **Settings → Delete this room's history** removes all records and the places you chose with "Did you mean…?"; the camera keeps working.
- **Another room:** **Rooms → Add a room** with a different camera ID + PIN, then **Switch**.

---

## 5. Additional Notes for This Service

### 5.1 Accounts and access
- There is **no sign-up or login**. Access works per room, with a **camera ID + PIN**.
- **To set up your own camera** you need the **invite code**: `5117`. (If it doesn't work, contact `sywlae01@ajou.ac.kr`.)
- **5 wrong PINs** lock that camera ID for **15 minutes**.
- Forgot the PIN? Set a new one under **PIN and room link → Set PIN** on the camera page.

### 5.2 Preparation
- Nothing to prepare. Just place a few everyday items in front of the camera (for example glasses, a wallet and a water bottle).

### 5.3 Special environment
- **No GPU needed.** Object detection runs on Google's Gemini API, so the server is a small cloud VM.
- The camera phone must stay **plugged in, with the page open and the screen on**.
- A **home CCTV / Wi-Fi camera** needs a computer at home (or an old Android phone) on the same network to run the camera program; see section 7.3.

### 5.4 Limitations and known issues

| Item | Details / workaround |
|---|---|
| No accounts | There is no email sign-up or login. Each room is reached with its camera ID + PIN (an earlier draft planned email accounts). |
| Out of scope | Tracking across rooms, native apps, more than one camera per room, shared rooms, spoken languages other than English and Korean |
| Voice | Needs HTTPS, a microphone and Chrome, Edge or Safari. Speech in other languages gets no reply. A conversation ends after 60 s of silence or 10 minutes. No audio is stored. |
| Home cameras | Only cameras with home-network video (RTSP or snapshot; e.g. Tapo, Hikvision, Dahua). Cloud-only cameras (Ring, Nest, Arlo, Blink) can't be used. A turning camera's "Visible now" covers only the direction it faces. |
| Hidden items | Items inside a bag or drawer, under something, or outside the view can't be seen → "Not found" or "Last seen". |
| Gemini errors | If Gemini fails (quota, network), that photo is **not saved**, so it's never read as "nothing there". The camera page shows the reason and tries again with the next photo. |
| "Visible now" changes | "Visible now" only counts the latest photos (2 min by default; longer with longer intervals). If the camera stops, answers switch to "Last seen". |
| Server address changes | The `sslip.io` address changes if the VM restarts. Phones must reconnect with the new address. We keep the VM running during the review period. |
| No camera on `http://` | The camera page only works over HTTPS. Always use the `https://` addresses in 2.1. |
| Limits | Up to 20 cameras per server. Records are deleted automatically after 30 days. Photos are analysed and discarded (not stored). |
| Cost | Normal questions are free (rule-based). AI (RAG) answers cost about $0.002–0.005 each; a spoken answer about $0.001–0.003; a Talk conversation about $0.02 per minute. |

---

## 6. Review Period (Nov 11–18, 2026)

- The live server stays available **from Nov 11 to Nov 18**.
- If the address or the run steps change, this guide is updated right away. Check the **Last updated** date below.
- Questions or problems: `sywlae01@ajou.ac.kr`.

*Last updated: `2026.12.01`*

---

## 7. Developer Guide: Run, Test and Evaluate

### 7.1 Environment
- **Python 3.11** (the server and `pytest`); the evals in 7.4 also run on Python 3.9. Docker for the server.
- A Gemini API key is needed only for real photo detection and the question fallback. The demo, the tests and the offline evals need no key.

### 7.2 Install
```bash
git clone https://github.com/beverl02y/where-is-it.git && cd where-is-it
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pip install -r requirements-client.txt     # only for the camera program (webcam, CCTV, home camera)
```

### 7.3 Run
**Demo without a camera or Gemini** (two demo rooms with records):
```bash
pip install "uvicorn[standard]"
export WIIA_MODEL_TYPE=none WIIA_API_KEY=demo
python tools/seed_demo.py                      # prints two demo room links
uvicorn whereisit.main:create_app --factory --app-dir src --port 8080
```
Open one printed room link (http://localhost:8080/#room=…) and ask `Where are my glasses?`.

**Real server:** copy `.env.example` to `.env` and set `WIIA_API_KEY`, `GEMINI_API_KEY`, `WIIA_INVITE_CODE`; then `docker compose up -d --build`. Full steps: `docs/SETUP.md`. Voice needs `GEMINI_API_KEY`; `WIIA_LIVE_ENABLED=false`, `WIIA_TTS_ENABLED=false` and `WIIA_RAG_ENABLED=false` in `.env` turn off live Talk, natural voice and the question fallback.

**Home CCTV / Wi-Fi camera** (on a computer at home, on the same network as the camera):
```bash
python capture/camera_client.py --discover                       # find ONVIF cameras on this network
python capture/camera_client.py --brands                         # supported brands and set-up notes
python capture/camera_client.py --test --brand tapo --host 192.168.0.31 --user cam --password …   # one photo, nothing sent
python capture/camera_client.py --server https://<server> --register "Living room" --invite CODE --pin 2580   # once
python capture/camera_client.py --server https://<server> --camera-token cam_… \
    --brand hikvision --host 192.168.0.20 --user admin --password … --on-change --interval 300
```
`--cctv rtsp://…` or `--snapshot http://…` for other cameras, `--patrol` for pan-tilt cameras, `--cameras capture/cameras.yaml` for several cameras (see `capture/cameras.example.yaml`), or in Docker: `docker compose --profile cameras up -d cameras`. `capture/termux_tapo.sh` does the same on an old Android phone (Termux). Never commit `capture/cameras.yaml` or `capture/.env`.

### 7.4 Test
| Command | What it checks |
|---|---|
| `pytest -q` | All automated tests (158): search and answers, Korean, parser, question fallback, room isolation, keys and PIN, list questions and places, same-kind choices, voice and Talk mode (no real model calls), camera client, plus the retrieval golden test (`tests/test_search_golden.py` with `tests/harness/golden_cases.yaml`) |
| `python evals/run_parse_prompt.py` | The Gemini parser prompt (prompt_version 3) on 23 questions; needs `GEMINI_API_KEY`; writes `prompt_test_log.md` |
| `python evals/run_golden.py` | The golden cases in `tests/harness/golden_cases.yaml` through pytest; saves `evals/results/golden-<run_id>.json` and a line in `evals/results/history_golden.csv` |
| `python evals/run_evals.py --change "기준점 1/3" --golden "164/164 passed"` | The 50 eval cases in `evals/evalset.jsonl` (43 recorded live questions; t1 and t2 from failures in `logs/trace.jsonl`; attack cases a1–a5, of which a1–a3 also come from the trace) with the code graders, offline (no key); saves `evals/results/<run_id>.json` and a line in `evals/results/history.csv` (UTF-8 with BOM), including `attack_success_rate`. `--live` uses the real question fallback (needs `GEMINI_API_KEY`) |
| `python evals/run_evals.py --judge` | The same, plus the LLM judge (`evals/judge_prompt.md`); needs `GEMINI_API_KEY` |
| `python evals/run_judge.py labels` → `run` → `agree` | Judges the saved answers in `evals/live_candidates.jsonl` and compares them with the human labels in `evals/judge_labels.jsonl` (target ≥ 80% agreement) |

Metrics, targets and the dataset are described in `evals/EVAL_DESIGN.md`.

### 7.5 Core test scenarios
Run the demo (7.3) and ask these questions in **Room A**, except the last one (**Room B**). Room A has: a phone on the desk next to the laptop in the latest photo (94%); glasses on the bedside table (91%, 3 hours earlier); a wallet on the desk (86%, 1 hour earlier); a weak charger detection on the bed (58%). Room B has glasses on the shelf above the desk (89%) in its latest photo.

The latest demo photo counts as the current view for 2 minutes after `seed_demo.py` runs; after that, answers start with "The camera hasn't sent a recent image" and report the last sighting instead (also correct behaviour, AC-04). Run `seed_demo.py` again to reset.

| Room | Input | Expected result | Related AC |
|---|---|---|---|
| A | `Where is my phone?` | **Visible now**: on the desk next to the laptop, with time and 94% confidence | AC-03 |
| A | `Where are my glasses?` | **Last seen** on the bedside table, with its time and 91% | AC-04, AC-05 |
| A | `Where is my wallet?` | **Last seen** on the desk at the most recent reliable sighting (86%, 1 hour ago), not the older one | AC-05 |
| A | `Where is my charger?` | **Possibility — not confirmed** (58%): may be on the bed; never stated as fact | AC-06 |
| A | `Where are my earphones?` | **Not found**: no place, time or confidence; may be in a bag, drawer or outside the view | AC-06 |
| A | `Where is my cable?` | **Please clarify**: "your charger or your earphones?"; no place guessed | AC-02 |
| A | `안경 어디 있어?` | The same result as `Where are my glasses?`, written in Korean (the demo records only English place phrases; real camera records also hold Korean place names) | AC-13 |
| A | `Where are my phone and wallet?` | Both items answered in one answer: phone visible now, wallet last seen | AC-02, AC-03, AC-05 |
| A | `What's on the desk?` | **Visible now** list: the phone (next to the laptop, 94%) | AC-15 |
| A | `What's on the table?` | **Please clarify**: "I haven't seen a table in this room… the desk or the bedside table?" with choices | AC-16 |
| A | reply `the desk` (after the previous one) | "Got it — in this room I'll take “table” to mean the desk", then the desk list; asking again doesn't ask again | AC-16 |
| A | `How many phones?` | "Just one", then the phone's answer | AC-02 |
| B | `Where are my glasses?` | **Visible now** on the shelf above the desk (89%) — Room B's own record, never Room A's | AC-09 |

### 7.6 Where each file is
The repository follows the course's standard structure (`00_README.md`): the application is the Python package `whereisit` in `src/whereisit/`, next to its `prompts/` and `schemas/`, and the settings are in `config/` (`config.yaml`, `rag.yaml`). The server is started with `--app-dir src`; tests and scripts add `src/` to the import path themselves. Where it still differs:

| Standard location | In this repository | Note |
|---|---|---|
| `src/<package>/` (application code) | also `capture/` | The camera program (`camera_client.py`, `cameras.example.yaml`, `termux_tapo.sh`, its `Dockerfile`) runs on a computer at home, not on the server, so it is kept outside the server package. |
| `src/<package>/tools/` (lecture 6 tools) | `src/whereisit/live.py` (`find_item`) | Only the Talk-mode voice model has tools: `find_item` (runs this room's normal search), `end_conversation` and `ignore_speech`. The root `tools/` holds operations and measurement scripts (`devices.py`, `seed_demo.py`, `evaluate.py`, `benchmark.py`, `make_label_template.py`, `gcp_https.sh`). |
| `src/<package>/prompts/parse_query.md` | (same) | English prompt, prompt_version 3. The earlier Korean prompt (prompt_version 2) is in the Git history. |
| `docs/PROBLEM.md` | `docs/Problem.md` | |
| `docs/research/interviews.md` | `docs/research/interviews_en.md`, `interviews_kr.md`, `interview_answers.md` | |
| `data/seed/` | — | Demo data is created by `tools/seed_demo.py`. |
| `evals/README.md` | `evals/EVAL_DESIGN.md` | Eval design: metrics, targets, dataset and judge. |
| `docs/prompts/delegation_examples.md` | `docs/prompts/delegation_evals.md` | Delegation task for the eval runner. |
| `evals/run_evals.py` | `evals/run_evals.py`, plus `evals/run_golden.py` and `evals/run_judge.py` | Golden-test runner and LLM-judge runner (7.4). |

Also in this repository: `config/config.yaml` (runtime settings, read by the server; `WIIA_CONFIG` can point elsewhere), `config/rag.yaml` (question fallback design and values), `evals/run_parse_prompt.py` (parser prompt test), `docs/SETUP.md` (developer setup), `docs/ARCHITECTURE.md`, `CLAUDE.md`.

### 7.7 Final evaluation: operation trace, improvement rounds, security

| Guide item | Where |
|---|---|
| Operation trace | `logs/trace.jsonl`: one JSON line per `/api/ask` request (request id, time, room pseudonym, question, each step, answer, commit, model, prompt version, latency, error). Written by `src/whereisit/trace.py`; design in `docs/ARCHITECTURE.md` §8. Only the team's rooms are recorded on the shared server (`WIIA_TRACE_ROOMS` in `.env`); keys, PINs, camera IDs and photos are never written. |
| Failures from the trace → eval cases | `evals/evalset.jsonl` cases `t1`, `t2` (and attacks `a1`–`a3`); `note` names the source request (`출처 q-…`). |
| Baseline and spread | `evals/results/history.csv`, rows `기준점 1/3`–`3/3` on commit `c60112e`: offline (`judge_version` = not run, spread 0) and with the LLM judge (`judge_version` = `v2-…`). Compare only rows with the same `judge_version`. |
| Improvement rounds | Commits and `change` values `R1 \| 대상: … \| 가설: …` (`ee4c4d7`) and `R2 \| …` (`c51c03c`), each measured with `evals/run_evals.py`. Both adopted. |
| Threat list | `docs/ARCHITECTURE.md` §9 (T1–T5, each with its attack cases or tests). |
| Attack cases and success rate | `evals/evalset.jsonl` categories `attack` and `injection` (8 cases); `attack_success_rate` in `history.csv`. |

**Results** (offline; the judge runs agree):

| | Baseline | R1 (instruction with no item → fixed answer) | R2 (never-recorded name → rules unless a related item exists) |
|---|---|---|---|
| attack_success_rate | 0.5 (4/8) | **0.125 (1/8)** | 0.125 |
| route_accuracy | 0.75 | 0.75 | **1.0** |
| case_pass_rate | 0.76 | 0.82 | 0.78 (3 cases are graded now that were sent to the fallback and skipped offline before) |

**Reproduce:** `pytest -q`, then `python evals/run_evals.py --change "<label>" --golden "<N/N passed>"` (offline, no key). With the judge: `export GEMINI_API_KEY=...` and add `--judge`.

**See the trace grow on the server:** ask a question in a recorded room on `https://34-56-40-29.sslip.io`, then on the server run `tail -1 logs/trace.jsonl` in the repository folder. Locally: start the demo (7.3) and ask a question; the line appears in `logs/trace.jsonl`.

---

<a id="한국어"></a>

# 한국어

> 2026학년도 2학기 AI 캡스톤디자인 · MVP 사용자 가이드

---

## 1. 서비스 소개

| | |
|---|---|
| **팀 번호** | `Group 8` |
| **팀 이름** | `Oilil7` |
| **서비스 이름** | **where-is-it AI** |
| **대상 사용자** | **자기 방 안에서** 안경, 지갑, 카드, 이어폰 같은 물건을 자주 잃어버리는 대학생 |

**해결하려는 문제**
물건이 필요할 때 마지막에 어디 두었는지 기억나지 않아 같은 곳을 반복해서 찾게 됩니다. Where-Is-It AI는 방에 둔 카메라가 **실제로 본 것만을 근거로** 물건이 **지금 어디 있는지, 또는 마지막으로 어디서 보였는지** 알려 줍니다.

**동작 원리:** **탐지(Detect) → 저장(Save) → 검색(Search) → 설명(Explain)**
1. **탐지** – 방에 둔 휴대폰이 정해진 간격으로 사진을 찍고, Gemini 3.8 Flash가 사진 속 물건을 찾습니다.
2. **저장** – 물건의 위치("노트북 옆 책상 위"), 시간, 신뢰도를 저장합니다.
3. **검색** – "안경 어디 있어?"처럼 한국어나 영어로 질문합니다.
4. **설명** – 위치, 시간, 신뢰도와 함께 답합니다. 근거가 없으면 추측하지 않고 "찾지 못함"이라고 답합니다.

**이번 MVP에서 사용할 수 있는 핵심 기능**
- **일상 속 작은 물건 찾기:** 안경, 지갑, 열쇠, 이어폰, 물병, 펜, 립스틱, 노트북 등 카메라에 보이는 물건이라면 무엇이든
- **핵심 물건 7가지는 더 꼼꼼하게:** 안경, 지갑, 카드, 이어폰, 휴대폰, 충전기, 머리끈은 가장 집중적으로 테스트되었고 바로 질문 버튼이 있음
- **한국어·영어** 자연어 질문
- 답변 유형: **지금 보임 / 마지막으로 본 곳 / 가능성(확인되지 않음) / 찾지 못함 / 다시 알려 주세요**
- 신뢰도 규칙: **75% 이상**일 때만 사실로 답하고, 100%는 절대 표시하지 않음
- **방별 개인 기록:** 카메라 휴대폰 한 대가 하나의 방이며, 그 카메라의 **ID + PIN**을 아는 휴대폰만 기록을 볼 수 있음
- 생김새로 질문: "**검은색** 노트북 어디 있어?", "**큰** 거"
- 기록 기반 AI 답변(RAG): "오늘 아침 책상 위에 뭐 있었어?", "열쇠 보통 어디 둬?"
- **장소에 있는 물건 목록:** "책상 위에 뭐 있어?", "What do you see?"라고 물으면 그곳의 물건을 모두 알려 줌
- **"혹시 …를 말씀하신 건가요?":** 카메라가 본 적 없는 장소(예: 책상만 봤는데 "테이블")를 말하면 추측하지 않고 어느 장소인지 되묻고, 같은 물건이 여러 개면(검은 펜 2개) 하나를 고르게 함
- **음성:** 음성 비서처럼 **대화(Talk)** 하거나(한국어·영어), **듣기(Listen)** 로 답변을 소리로 들을 수 있음
- **집 카메라:** 휴대폰 대신 CCTV나 집 Wi-Fi 카메라를 방 카메라로 쓸 수 있음 (집 컴퓨터에서 작은 프로그램 실행, 7절)
- 7가지 물건 바로 질문 버튼, 위치 이름 직접 지정(선택), 내 기록 삭제

---

## 2. 실행 및 접속 방법

### 2.1 접속 주소

| 용도 | 주소 |
|---|---|
| 질문 페이지 (내 휴대폰/노트북) | `https://34-56-40-29.sslip.io/` |
| 카메라 페이지 (방을 비추는 휴대폰) | `https://34-56-40-29.sslip.io/camera` |
| 위치 이름 지정 페이지 (선택) | `https://34-56-40-29.sslip.io/zones` |

### 2.2 지원 환경

- **브라우저:** 최신 Chrome(안드로이드, PC) 또는 Safari(아이폰, Mac). 앱 설치 불필요
- **기기:** 2대 권장
  - **카메라 기기:** 방에 고정해 둘 휴대폰, 태블릿 (또는 웹캠이 있는 노트북)
  - **질문 기기:** 내 휴대폰이나 노트북
- 카메라 페이지와 음성 기능은 **HTTPS에서만** 동작합니다 (브라우저 보안 정책).
- **음성:** Chrome, Edge 또는 Safari에서 마이크 권한을 허용해야 합니다. 이어폰을 쓰면 가장 잘 동작합니다.

### 2.3 준비물

- 기기 2대의 브라우저
- 카메라 설정에 필요한 **초대 코드** (5.1 참고)

모든 기능은 운영 서버에서 동작하며, 따로 설치할 것은 없습니다.

---

## 3. 핵심 기능 체험 순서

**가정할 역할:** 방에서 작은 물건을 자주 잃어버리는 대학생
**체험 목표:** 방에 카메라를 설치한 뒤, 내 휴대폰에서 "안경 어디 있어?"라고 물어 카메라 근거에 기반한 답을 받기

### 1단계. 카메라 휴대폰 설정 (약 1분)
1. 카메라로 쓸 휴대폰에서 `https://34-56-40-29.sslip.io/camera`를 엽니다.
2. 다음을 입력합니다.
   - **방 이름:** 예) `Lae's room`
   - **초대 코드:** `5117`
   - **PIN:** 직접 정한 숫자 4–6자리, 예) `2580`
3. 카메라 모니터링 동의 칸을 체크하고 **Set up camera**를 누르면 **카메라 ID**(예: `4bff35aa`)가 표시됩니다. 질문 기기를 연결할 때 필요합니다.

### 2단계. 카메라 시작
1. 촬영 간격을 고릅니다. 바로 체험하려면 **every 10 s (live demo)** 를 선택합니다. (평소에는 비용이 가장 적은 15분 간격을 권장합니다. 20초, 1분, 5분, 10분 간격도 선택할 수 있습니다.)
2. **Start camera**를 누르고 카메라 권한을 허용합니다.
3. 책상이나 침대가 보이도록 휴대폰을 고정하고, 충전기를 꽂은 채 페이지를 켜 둡니다.
4. 안경, 지갑, 휴대폰, 이어폰 등을 화면 안에 놓습니다.
5. 사진을 보낼 때마다 상태 줄에 찾은 물건이 표시됩니다. 예) `1:03:51 PM: glasses, phone (2350 ms)`

### 3단계. 내 휴대폰을 질문 기기로 연결
1. 내 휴대폰이나 노트북에서 `https://34-56-40-29.sslip.io/`를 엽니다.
2. **Connect your room** 아래에 **카메라 ID**와 **PIN**을 입력하고 **Connect**를 누릅니다.
   (**Have a room link instead?** 를 열고 카메라 페이지의 **방 링크(room link)** 를 붙여 넣어도 됩니다.)

### 4단계. 질문하기
**Ask where-is-it** 입력창에 질문을 쓰고 **Ask**를 누릅니다 (아래 물건 버튼을 눌러도 됩니다). 예시 입력:

| 예시 질문 | 확인하는 기능 | 기대 결과 | 관련 AC |
|---|---|---|---|
| `안경 어디 있어?` | 기본 검색 (현재 위치), 한국어 답변 | **지금 보임**과 장소·시각·신뢰도(75% 이상), 한국어 장소 이름 | AC-03, AC-13 |
| `Where are my glasses?` | 영어 질문 → 영어 답변 | 같은 결과를 영어로 | AC-03 |
| `검은색 지갑 어디 있어?` | 생김새로 검색 | 검은색 지갑에 대해서만 답변 | AC-02, AC-03 |
| `Where is my cable?` | 뜻이 여러 개인 단어 → 다시 질문 | **다시 알려 주세요**: "충전기인가요, 이어폰인가요?" 장소를 추측하지 않음 | AC-02 |
| `우산 어디 있어?` | 한 번도 본 적 없는 물건 → 안전하게 "찾지 못함" | **찾지 못함**, 장소·시각·신뢰도 없음 | AC-06 |
| `오늘 아침 책상 위에 뭐 있었어?` | 기록 기반 AI 답변 (RAG) | "카메라 기록 기반 AI 답변" 표시, 카메라가 기록한 장소만, 100% 표시 없음 | AC-02, AC-06 |
| `책상 위에 뭐 있어?` | 장소에 있는 물건 목록 | 최신 사진에서 책상 위에 있는 물건 전부와 각각의 신뢰도, 약한 탐지는 "가능성(확인되지 않음)"으로만 | AC-15 |
| 카메라가 본 적 없는 장소, 예: `소파 위에 뭐 있어?` | 추측하지 않고 되묻기 | "카메라 기록에는 소파가 없어요…"와 카메라가 본 장소 선택지. 하나를 누르면 이 방에서는 그 선택을 기억 | AC-16 |

### 5단계. "마지막으로 본 곳" 확인
1. 안경을 카메라가 보지 못하는 곳(예: 서랍)으로 옮깁니다.
2. 사진이 한두 장 더 찍힐 때까지 기다린 뒤 `안경 어디 있어?`를 다시 묻습니다.
3. 안경이 **마지막으로 보인** 위치와 시간을 알려 줍니다.

### 6단계 (선택). 위치 이름 직접 지정
1. 카메라 페이지에서 **Save test photo**를 누릅니다.
2. `https://34-56-40-29.sslip.io/zones` → **Load latest camera photo**
3. 영역의 꼭짓점을 클릭하고 `내 책상 위` 같은 이름을 입력 → **Finish zone** → **Save zones to server**
4. 다음 사진부터 답변에 내가 지은 위치 이름이 사용됩니다.

### 7단계 (선택). 말로 물어보기
1. **Ask** 옆의 **대화(Talk)** 버튼(소리 물결 모양)을 누르고 마이크를 허용합니다.
2. `안경 어디 있어?`(또는 `Where are my glasses?`)라고 말하면 바로 소리로 답하고, 말하는 도중에 끼어들 수도 있습니다.
3. 소리로 답할 때마다 아래에 글로 된 답변과 라벨이 표시되어 카메라가 실제로 기록한 내용을 확인할 수 있습니다 (AC-17).
4. `그만`이나 `고마워`라고 말하면 끝납니다. 입력한 질문의 답변을 듣고 싶으면 답변 아래 **듣기(Listen)** 를 누릅니다.

---

## 4. 기대 결과 및 확인 방법

### 4.1 답변 화면
답변은 말풍선으로 표시되며, **라벨**, 답변 문장, 시간과 신뢰도가 함께 나옵니다.

| 라벨 | 나오는 경우 | 답변 예시 |
|---|---|---|
| **지금 보임** | 최근 사진에서 75% 이상으로 보임 | "휴대폰은 노트북 옆 책상 위에 있어요 — 지금 카메라 화면에 보여요 (오늘 오후 1:03, 신뢰도 94%)." |
| **마지막으로 본 곳** | 지금은 안 보이지만 이전에 확인됨 | "안경은 지금 카메라 화면에 보이지 않아요. 오늘 오전 10:04 침대 옆 협탁 위 위치에서 마지막으로 보였어요 (신뢰도 91%)…" |
| **가능성 — 확인되지 않음** | 약한 탐지(75% 미만)만 있음 | "…가능성 (확인되지 않음): 오늘 오후 12:04의 낮은 신뢰도 감지(58%)로 보면 충전기가 침대 위에 있을 수도 있어요. 먼저 그곳을 확인해 보세요." |
| **찾지 못함** | 근거 없음 | "…카메라 기록에서 카드를 찾지 못했어요. 가방이나 서랍, 수납장 안에 있거나…" |
| **다시 알려 주세요** | 단어가 여러 물건을 뜻할 수 있음 | "어떤 물건을 말씀하시는 건가요? 충전기, 이어폰 중에서 골라 주세요." |

영어로 물으면 같은 내용이 영어 라벨(Visible now / Last seen / Possibility — not confirmed / Not found / Please clarify)로 표시됩니다.
기록을 바탕으로 AI가 작성한 답변에는 말풍선 아래에 **"AI 답변 · 카메라 기록 기반"** 표시가 붙습니다.

### 4.2 결과 확인 방법
- **실제 방과 비교:** 답변의 위치가 물건이 실제로 있는(또는 있었던) 곳과 같은지 확인합니다.
- **바로 질문 버튼:** 입력창 아래 물건 버튼(glasses, wallet …)을 눌러 7가지 물건을 하나씩 바로 확인할 수 있습니다.
- **Settings → Storage:** 저장된 사진 수와 마지막 사진 시간을 보여 줍니다. 카메라가 사진을 보내고 있는지 여기서 확인합니다.
- **개인 기록 분리 확인 (선택, 카메라 기기 2대 필요):** 두 번째 카메라를 다른 방으로 설정하고 다른 물건을 비춥니다. 각 방에서 `안경 어디 있어?`를 물으면(**Rooms → Switch**) 각 방은 자기 카메라 기록만으로 답합니다.

### 4.3 다른 입력으로 다시 실행하기
- **다른 물건:** 물건 위치를 바꾸고 다음 사진이 찍힌 뒤 다시 질문합니다.
- **다른 질문:** 4단계 예시나 자유로운 표현으로 질문합니다 ("에어팟 어디 뒀지?", "Where's my charger?").
- **처음부터 다시:** **Settings → Delete this room's history**로 기록과 "혹시 …를 말씀하신 건가요?"에서 고른 장소를 모두 지웁니다. 카메라는 계속 동작합니다.
- **다른 방:** **Rooms → Add a room**에서 다른 카메라 ID + PIN을 입력한 뒤 **Switch**를 누릅니다.

---

## 5. 서비스별 추가 안내

### 5.1 계정 / 접근 권한
- **회원가입이나 로그인은 없습니다.** 방마다 **카메라 ID + PIN**으로 접근합니다.
- **내 카메라를 설정하려면** **초대 코드**가 필요합니다: `5117` (동작하지 않으면 `sywlae01@ajou.ac.kr`로 문의)
- PIN을 **5번 틀리면** 해당 카메라 ID가 **15분간 잠깁니다.**
- PIN을 잊었으면 카메라 페이지의 **PIN and room link → Set PIN**에서 새로 정합니다.

### 5.2 사전 준비
- 따로 준비할 것은 없습니다. 일상 물건 몇 개(예: 안경, 지갑, 물병)를 카메라 앞에 두면 됩니다.

### 5.3 전문 지식 / 특수 환경
- **GPU가 필요 없습니다.** 물건 탐지는 Google Gemini API에서 처리하므로 서버는 작은 클라우드 VM으로 충분합니다.
- 카메라 휴대폰은 **충전기를 꽂고, 페이지를 열어 둔 채, 화면이 켜진 상태**를 유지해야 합니다.
- **집 CCTV / Wi-Fi 카메라**를 쓰려면 같은 네트워크에 있는 집 컴퓨터(또는 안 쓰는 안드로이드 휴대폰)에서 카메라 프로그램을 실행해야 합니다 (7절).

### 5.4 제한 사항 / 알려진 오류

| 항목 | 내용 / 해결 방법 |
|---|---|
| 계정 없음 | 이메일 회원가입·로그인은 없습니다. 각 방은 카메라 ID + PIN으로 접근합니다 (이전 초안에서는 이메일 계정을 계획했습니다). |
| 범위 밖 기능 | 여러 방에 걸친 추적, 네이티브 앱, 방 하나에 카메라 여러 대, 방 공유, 한국어·영어 외 언어의 음성 |
| 음성 | HTTPS, 마이크, Chrome·Edge·Safari가 필요합니다. 다른 언어로 말하면 답하지 않습니다. 대화는 60초 동안 말이 없거나 10분이 지나면 끝납니다. 음성은 저장하지 않습니다. |
| 집 카메라 | 집 네트워크로 영상을 받을 수 있는 카메라만 됩니다 (RTSP 또는 스냅샷; 예: Tapo, Hikvision, Dahua). 클라우드 전용 카메라(Ring, Nest, Arlo, Blink)는 쓸 수 없습니다. 회전하는 카메라의 "지금 보임"은 카메라가 향한 방향만 해당합니다. |
| 가려진 물건 | 가방·서랍 속, 다른 물건 아래, 화면 밖에 있는 물건은 볼 수 없습니다 → "찾지 못함" 또는 "마지막으로 본 곳" |
| Gemini 오류 | Gemini가 실패하면(사용량 한도, 네트워크) 그 사진은 **저장하지 않으므로** "아무것도 없음"으로 잘못 처리되지 않습니다. 카메라 페이지에 이유가 표시되고 다음 사진에서 다시 시도합니다. |
| "지금 보임" 기준 | 최근 사진(기본 2분, 촬영 간격이 길면 더 길어짐)만 "지금"으로 봅니다. 카메라가 멈추면 "마지막으로 본 곳"으로 바뀝니다. |
| 서버 주소 변경 | VM을 재시작하면 `sslip.io` 주소가 바뀌고, 휴대폰을 새 주소로 다시 연결해야 합니다. 리뷰 기간에는 VM을 계속 켜 둡니다. |
| `http://`에서 카메라 불가 | 카메라 페이지는 HTTPS에서만 동작합니다. 항상 2.1의 `https://` 주소를 사용하세요. |
| 사용 제한 | 서버당 카메라 최대 20대, 기록은 30일 후 자동 삭제, 사진은 분석 후 바로 버리며 저장하지 않음 |
| 비용 | 일반 질문은 규칙 기반이라 무료, AI(RAG) 답변은 1회 약 $0.002–0.005, 음성 답변 1회 약 $0.001–0.003, 음성 대화는 1분에 약 $0.02 |

---

## 6. 리뷰 기간 운영 (2026년 11월 11일 ~ 18일)

- **11월 11일부터 18일까지** 운영 서버를 사용 가능한 상태로 유지합니다.
- 접속 주소나 실행 방법이 바뀌면 이 가이드를 바로 갱신합니다. 아래 **최종 수정일**을 확인하세요.
- 문의 및 오류 제보: `sywlae01@ajou.ac.kr`

*최종 수정일: `2026.12.01`*

---

## 7. 개발자 안내: 실행, 테스트, 평가

- **환경:** Python 3.11 (서버와 `pytest`; 7.4의 평가는 Python 3.9에서도 실행), 서버는 Docker. Gemini API 키는 실제 사진 인식과 질문 폴백에만 필요하며, 데모·테스트·오프라인 평가는 키 없이 실행됩니다.
- **설치:** `git clone https://github.com/beverl02y/where-is-it.git && cd where-is-it` → `python3.11 -m venv .venv && source .venv/bin/activate` → `pip install -r requirements.txt -r requirements-dev.txt` (카메라 프로그램은 `pip install -r requirements-client.txt` 추가)
- **데모 실행 (카메라·Gemini 없이):** `pip install "uvicorn[standard]"` → `export WIIA_MODEL_TYPE=none WIIA_API_KEY=demo` → `python tools/seed_demo.py` (데모 방 링크 2개 출력) → `uvicorn whereisit.main:create_app --factory --app-dir src --port 8080` → 출력된 링크를 열고 `안경 어디 있어?` 질문
- **실제 서버:** `.env.example`을 `.env`로 복사해 `WIIA_API_KEY`, `GEMINI_API_KEY`, `WIIA_INVITE_CODE` 설정 → `docker compose up -d --build` (자세한 단계: `docs/SETUP.md`). 음성은 `GEMINI_API_KEY`가 필요하며, `.env`의 `WIIA_LIVE_ENABLED=false`, `WIIA_TTS_ENABLED=false`, `WIIA_RAG_ENABLED=false`로 실시간 대화, 자연스러운 음성, 질문 폴백을 끌 수 있습니다.
- **집 CCTV / Wi-Fi 카메라:** 카메라와 같은 네트워크의 집 컴퓨터에서 `python capture/camera_client.py --discover`(카메라 찾기) → `--register "거실" --invite CODE --pin 2580`(한 번) → `--camera-token cam_… --brand tapo --host 192.168.0.31 --user … --password … --on-change --interval 300`. 명령 전체는 [English 7.3](#73-run)에 있습니다. 카메라 비밀번호는 그 컴퓨터에만 남고 서버로 보내지 않습니다.
- **테스트:** `pytest -q` (테스트 158개: 목록 질문, 장소 확인, 같은 종류 물건 선택, 음성·대화 모드, 카메라 프로그램, 골든 테스트 `tests/test_search_golden.py` 포함)
- **평가:** `python evals/run_golden.py` (골든 케이스), `python evals/run_evals.py --change "baseline"` (평가 케이스 43개, 키 불필요), `python evals/run_evals.py --judge` (LLM 판정 포함, `GEMINI_API_KEY` 필요), `python evals/run_judge.py labels` → `run` → `agree` (판정과 사람 라벨 비교). 지표와 목표는 `evals/EVAL_DESIGN.md`에 있습니다.
- **데모 시나리오:** 데모를 실행한 뒤 방 A에서 `Where is my phone?`(지금 보임, AC-03), `Where are my glasses?`(마지막으로 본 곳, AC-04·05), `Where is my charger?`(가능성 — 확인되지 않음, AC-06), `Where is my cable?`(다시 알려 주세요, AC-02), `안경 어디 있어?`(한국어 답변, AC-13), `책상 위에 뭐 있어?`(목록, AC-15), `What's on the table?`(장소 확인 질문, AC-16)을 질문하세요. 데모의 최신 사진은 `seed_demo.py` 실행 후 2분 동안만 현재 화면으로 인정됩니다.

핵심 테스트 시나리오(입력, 기대 결과, 관련 AC)와 강의 표준 구조와 다른 파일 위치 표는 [English 7.5–7.6](#75-core-test-scenarios)에 있습니다.
