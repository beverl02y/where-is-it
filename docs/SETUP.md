# Where-Is-It AI

A camera-based assistant that answers **"Where are my glasses?"** from camera evidence only.
It follows the SPEC principle **Detect → Save → Search → Explain**, using **Gemini 3.8 Flash**
to recognise objects. Every camera phone is its own private room.

```
 Camera phone (/camera)  ── photo every 15 min (10 s for demos) ──▶  Server (FastAPI on a Google Cloud VM)
   camera token                                                       DETECT  gemini_detector.py  Gemini 3.8 Flash:
                                                                              every object, confidence, place in words,
                                                                              colour / size / shape
 Your own phone (/)       ── "Where is my black laptop?" ──────────▶  SAVE    db.py               SQLite, one room per camera
   camera ID + PIN                                                    SEARCH  search.py           current view → history →
                                                                              possibility → safe "not found"
```

The step-by-step setup on Google Cloud (Cloud Shell, e2-micro VM, HTTPS, phone camera) is in the
**Where-Is-It AI — Build & Deploy Guide** document. This README describes the code.

## How the SPEC maps to the code

| SPEC | Where |
|---|---|
| §4.3 seven key objects | `config/config.yaml → objects` (`hint` for Gemini, `aliases` for questions) |
| AC-01 Object detection | `src/whereisit/gemini_detector.py` — one Gemini request per photo |
| §4.2 #2 Location recording | `src/whereisit/locate.py` (Gemini's place description, optional zones), `src/whereisit/db.py` |
| AC-02 Natural-language search | `src/whereisit/query_parser.py`, `POST /api/ask` |
| AC-03 Current detection ≥ 75 % | `search.py` step 1 (latest photo; window follows the camera interval) |
| AC-04 / AC-05 Last seen | `search.py` step 2 |
| AC-06 Possibility, labelled "not confirmed" | `search.py` step 3 |
| §6.2 ambiguous → clarify, no evidence → safe failure | `ambiguous_terms` in config; `search.py` step 4 |
| §6.2 never 100 %, never blame a person or pet | `pct()` caps at 99 %; Gemini prompt; tests |
| §6.3 targets | `tools/evaluate.py` (accuracy, false positives, false certainty), `tools/benchmark.py` (speed) |
| v2 separate records per user | `src/whereisit/main.py` (camera token, room key, camera ID + PIN), `src/whereisit/db.py` (`device_id` on every record) |

## Project layout

```
where-is-it/
├── src/whereisit/          the server: Python package `whereisit`
│   ├── main.py             web server: pages, API, keys
│   ├── gemini_detector.py  DETECT: photo → Gemini 3.8 Flash → objects
│   ├── detector.py         Detection record; "none" detector for demos/tests
│   ├── locate.py           where an object is, in words
│   ├── zones.py            optional named zones (point-in-polygon)
│   ├── db.py               SQLite: cameras, records, zones, PIN sessions
│   ├── query_parser.py     question → object (+ describing words like "black", "big")
│   ├── appearance.py       matching describing words (big = large, circle = round …)
│   ├── search.py           SEARCH + EXPLAIN: the answer
│   ├── listing.py          "what's on the desk?" lists, "desk or table?" follow-ups
│   ├── places.py           place words (desk, table, 책상 …) and confusable places
│   ├── live.py             Talk mode: live spoken conversation (Gemini Live relay, find_item tool)
│   ├── voice.py            natural voice (Gemini TTS) and speech -> text
│   ├── spoken.py           conversational spoken replies for voice questions
│   ├── static/             index.html (ask), camera.html (camera phone), zones.html
│   ├── prompts/            parse_query.md (parser prompt design)
│   └── schemas/            query.schema.json
├── config/                 config.yaml (thresholds, objects, Gemini and voice settings), rag.yaml
├── capture/                camera_client.py (webcam, CCTV, home IP cameras), cameras.example.yaml, Dockerfile
├── tools/                  devices.py (admin), seed_demo.py, evaluate.py, make_label_template.py,
│                           benchmark.py, gcp_https.sh
├── tests/                  automated tests (SPEC rules, Gemini parsing, isolation, PIN, appearance, lists, voice, cameras)
├── docs/, evals/           design documents; evaluation
├── Dockerfile, docker-compose.yml, .env.example
└── requirements*.txt
```

## Who can do what

Every camera phone is its own **room** with its own records, zones and test photos. Two people can use
the server at the same time and never see each other's records.

| Who | Holds | Can do |
|---|---|---|
| Camera phone | **camera token** (made when it is set up on `/camera`, kept in that phone) | upload photos and test photos — nothing else |
| Owner's own phone | **camera ID + PIN** (entered on the main page) or the **room link** `https://<server>/#room=…` | ask, see the overview, draw zones, delete history — for that room only |
| Server operator | `WIIA_API_KEY` | list / remove cameras (`/api/admin/devices`, `tools/devices.py`) — never sees records |

Setting up a camera needs the **invite code** (`WIIA_INVITE_CODE`), so strangers can't use your Gemini quota.
Five wrong PINs lock that camera ID for 15 minutes. PINs and keys are stored only as hashes.

## What Gemini returns, and how answers use it

For every portable object in a photo Gemini returns: a category (one of the 7 key objects or "other"),
a name, a box, its own confidence (0–1), **where it is in words** ("on the desk next to the laptop"),
and **what it looks like** (appearance phrase, colour, size, shape).

- Below 75 % confidence an item is only ever a *possibility*, never a fact.
- If Gemini fails (quota, network, missing key) the photo is **not** saved, so a failure never looks like
  "nothing there"; the camera page shows the reason and retries with the next photo.
- **Same-name items:** "Where is my laptop?" with two laptops lists both; "Where is my black laptop?" /
  "my big one" answers about the matching one (big = large, tiny = small, circle = round, grey = gray).
- **Any item:** with `detect_all_objects: true` you can also ask about things beyond the 7 ("water bottle").

## Hybrid RAG fallback (`src/whereisit/rag.py`)

Questions are answered in two steps:

1. **Rules first** (`src/whereisit/search.py`): "Where is my wallet?" / "지갑 어디 있어?" are answered instantly
   from the database: no AI call, no cost, and they follow the SPEC rules exactly.
2. **RAG fallback**, only when the rules can't help:
   - questions about the past or habits: "What was on my desk this morning?", "Where do I usually leave my keys?",
     "어디부터 찾아봐야 해?", "어제 지갑 어디 있었어?"
   - vague names: "the thing I drink water from", "물 마시는 거"
   - questions the rules couldn't understand (clarify / unsupported / never-seen name)

   **Retrieve** this camera's records from the last `rag.lookback_days` (matching words, Korean names and times,
   plus every item's latest sighting and usual places) → **augment** a Gemini prompt with them (ids like `R12`)
   → **generate** the answer in the user's language → **check** it in code: it must cite records it was given,
   anything under 75% becomes "possibility", and 100% is never shown. If Gemini fails or the check fails,
   the rule answer is used.

Answers carry `"source": "rules"` or `"source": "rag"`; the page labels RAG answers "AI answer from camera
records". Turn it off with `rag: enabled: false` in `config/config.yaml`. Cost: about $0.002–0.005 per RAG answer
(text only); normal "where is X" questions stay free.

## CCTV and home cameras (with a computer at home)

A CCTV camera, an NVR channel or a home Wi-Fi camera (Tapo, EZVIZ, Hikvision, Dahua/Imou/Amcrest,
Axis, Foscam, UniFi) can be a room's camera instead of a phone. `capture/camera_client.py` runs on a computer
**at home** (the cloud server can't reach your home network), reads the camera and sends a photo at your interval.
The camera page (`/camera` → *Use a CCTV or home Wi-Fi camera instead*) writes the exact command for you.

```bash
pip install -r requirements-client.txt
python capture/camera_client.py --discover                       # ONVIF cameras on this network
python capture/camera_client.py --test --brand tapo --host 192.168.0.31 --user cam --password …   # one photo, nothing sent
python capture/camera_client.py --server https://<server> --register "Living room" --invite CODE --pin 2580   # once
python capture/camera_client.py --server https://<server> --camera-token cam_… \
    --brand hikvision --host 192.168.0.20 --user admin --password … --on-change --interval 300
```

- **Sources:** `--brand` + `--host` (no RTSP path hunting; `--channel N` for an NVR, `--substream` for slow
  Wi-Fi), `--cctv rtsp://…` for any other camera, `--snapshot http://…` for a JPEG snapshot address,
  `--device 0` for a webcam, USB camera or HDMI capture card. `--brands` lists the brands with set-up notes.
- **`--on-change`** looks every `--interval` seconds but sends only when the picture changed (or at least every
  `--max-interval`), so an always-on CCTV costs little Gemini quota.
- **Several cameras:** `--cameras cameras.yaml` (see `capture/cameras.example.yaml`; passwords from environment
  variables). In Docker on a NAS / Raspberry Pi: `docker compose --profile cameras up -d cameras`.
- Camera passwords stay on that computer: they are never printed and never sent to the server, only photos are.
  Cloud-only cameras (Ring, Nest, Arlo, Blink, most Xiaomi) have no home-network video and can't be used.
- **Pan/tilt cameras (Tapo C200/C210/C211/C220 …): sweep the room.** `--ptz-test` turns the camera a little left
  and back (ONVIF, Tapo port 2020, same Camera Account). `--patrol` sweeps centre → left → centre → right: a photo
  at each position, then the camera turns `--move-gap` (10) s later, so it turns every `--interval` + 10 s
  (60 → 70 s, 3600 → 3610 s). RelativeMove, AbsoluteMove or ContinuousMove: whichever the firmware accepts.
  `--ptz-step` sets how far it turns; Ctrl+C turns it back. *Visible now* then covers only the direction the
  camera faces; items elsewhere are answered as *last seen* with their time.
- **An old Android phone instead of a computer:** `capture/termux_tapo.sh` runs in Termux (`pkg install ffmpeg curl`),
  reads the Tapo/RTSP camera and sends a photo every few minutes; fill in the server, camera token and camera address.
- On the camera page, a laptop with several cameras (webcam, USB camera, capture card) can pick which one to use.

## Voice: talk with it, like a voice assistant

**Talk** (the sound-wave button next to **Ask**) is a live spoken conversation (Gemini Live, `voice.live_model`, default `gemini-3.8-live`):
you just talk, it answers right away in a natural voice, and you can cut in while it is speaking. English and
Korean. Both sides of the conversation appear in the chat as they are said.

```
 browser ── mic, 16 kHz PCM ──▶ /api/live (this server, WebSocket) ── Gemini Live session ──▶ Gemini
 browser ◀── voice 24 kHz, words, answers ──                       ◀── voice, transcripts, find_item calls ──
```

- **Grounded:** the voice model has one tool, `find_item`, which runs this app's normal search for THIS room
  (the same rules as a typed question). It is told to say only what that result says and never to sound more
  sure than the result. Under each reply, *What the camera recorded* shows the exact written answer and its
  status label. (`src/whereisit/live.py`)
- **Private:** the Gemini key stays on the server (the browser talks only to `/api/live`); the room key is
  checked before Gemini is contacted. No audio is stored.
- **Korean and English only:** speech in another script (Thai, Japanese, Chinese ...) is ignored: it isn't
  shown and gets no reply. The model is also told to stay silent for other languages.
- **Ends by itself** when you say you're done ("thank you", "stop", "that's all", "그만", "고마워", "됐어" ...):
  it says a short goodbye ("You're welcome!", "네, 알겠어요!") and the conversation closes (`end_conversation`).
- **Voices:** Female / Male (`voice.voices` in `config/config.yaml`), the same voices for both languages.
- **Limits** (`config/config.yaml` → `voice:`): 10 minutes per conversation, ends after 60 s of silence, at most 4
  conversations at once. Cost: about $0.02 per minute of conversation (check current Gemini Live pricing).
- **While you speak**, an "I'm listening…" bubble in the chat shows moving sound bars and your words. While it
  speaks, its reply shows small sound bars. Headphones work best; with speakers, the page ignores quiet sound
  while the voice is playing so it doesn't interrupt itself.
- **Fallback:** if live voice is off (`WIIA_LIVE_ENABLED=false`) or unavailable, Talk mode uses a simpler loop:
  the browser's speech recognition (or `/api/transcribe`), then the answer read by Gemini TTS
  (`voice.tts_model`) as a conversational sentence built from the same record (`src/whereisit/spoken.py`).
- Typed questions are answered in text; **Listen** on an answer plays it.

## "What's on the desk?" and "did you mean the table?"

- **List questions** ("What's on the table?", "What do you see?", "What's next to the laptop?", "책상 위에 뭐 있어?")
  are answered by the rules (`src/whereisit/listing.py`) from the latest photo: every item at that place, each one separately
  (two black pens of different shape are two lines), unconfirmed ones only as "possibly (not confirmed)".
  Instant and free. Past questions ("what *was* on the desk this morning?") still go to the RAG fallback.
- **Places** (`places:` in `config/config.yaml`, English + Korean words) give every record one place: the first place word
  in its phrase. **`confusable_places`** lists places people mix up. If a question names a place the camera never
  recorded ("desk", but only a table was seen), the app asks *"I haven't seen a desk in this room. Did you mean the
  table?"* with tap/say-able choices, instead of answering about the wrong place. The answer is remembered for that
  room ("desk" = the table), so it asks only once; deleting the room's history forgets it.
- **Several of one kind** ("where is my black pen?" with two black pens): both are listed, the hint says what tells
  them apart (colour, shape or size), and each is offered as a choice — reply "the thick one", "2" or tap it.
  "How many pens?" is counted by the rules. An ambiguous word ("cable") offers charger / earphones the same way.

## Run it locally (no camera, no Gemini)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt && pytest -q          # all tests should pass
pip install "uvicorn[standard]" opencv-python-headless
export WIIA_MODEL_TYPE=none WIIA_API_KEY=demo
python tools/seed_demo.py                                   # prints two demo room links
uvicorn whereisit.main:create_app --factory --app-dir src --port 8080
```

Open http://localhost:8080, open **Room settings**, paste a demo room link and ask "Where are my glasses?".

## Run it for real

1. Copy `.env.example` to `.env` and fill in `WIIA_API_KEY` (admin), `GEMINI_API_KEY`
   ([Google AI Studio](https://aistudio.google.com/apikey)) and `WIIA_INVITE_CODE`.
2. `docker compose up -d --build` (about 2 minutes), then serve it over HTTPS (`tools/gcp_https.sh` on a
   Google Cloud VM — phones only allow the camera on HTTPS pages).
3. On the camera phone open `https://<server>/camera`: room name, invite code, PIN → **Set up** → **Start camera**.
4. On your own phone open `https://<server>/`, **Room settings** → camera ID + PIN → **Connect**.

Full cloud instructions, costs and troubleshooting: see the Build & Deploy Guide.

### Updating a server set up before the `src/` layout

Since December 2026 the code is in `src/whereisit/` (was `app/`) and the settings in `config/config.yaml`
(was `./config.yaml`). The database stays in `data/`, so rooms, PINs, room links and records are kept.

1. If you changed `config.yaml` on the server, note your changes first.
2. Get the new version as a whole (`git pull`, or replace the folder, keeping `.env` and `data/`).
   Don't copy the new files over the old folder by hand: old and new layouts would mix.
3. Copy your notes from step 1 into `config/config.yaml`.
4. `docker compose up -d --build`, then check `https://<server>/api/health` and ask one question.

If anything goes wrong, check out the previous version and run step 4 again; `data/` works with both.

## Configuration (`config/config.yaml`)

| Setting | Default | Meaning |
|---|---|---|
| `detection.model_type` | `gemini` | `none` = no detection (demo/tests) |
| `detection.confirm_threshold` | `0.75` | SPEC: a fact only at ≥ 75 % |
| `detection.store_threshold` | `0.15` | weaker detections are kept as possibilities |
| `detection.detect_all_objects` | `true` | also find items beyond the 7 key objects |
| `gemini.thinking_level` | `low` | `medium` = more careful, slower, costs more |
| `gemini.media_resolution` | `high` | helps with small items |
| `objects.<key>.hint` | — | what Gemini should look for |
| `location.mode` | `auto` | `zones` = only named zones |
| `server.retention_days` | `30` | older records are deleted |

## Admin

```bash
docker compose exec api python tools/devices.py list                 # cameras, photo counts
docker compose exec api python tools/devices.py remove CAMERA_ID     # camera + all its records
docker compose exec api python tools/devices.py pin CAMERA_ID 2580   # reset a forgotten PIN
```

## Measuring the SPEC targets

1. Press **Save test photo** on the camera page for 100–200 varied photos (saved in `data/devices/<id>/eval/images`).
2. `python tools/make_label_template.py --images data/devices/<id>/eval/images --out data/devices/<id>/eval/labels.csv`,
   then mark `present` = 1 where each object is visible.
3. `python tools/evaluate.py --csv … --images …` → accuracy, false positive rate, false-certainty rate, time per photo.
4. `python tools/benchmark.py --server https://… --room-key "<room link>"` → answer time.

## API reference

| Method | Path | Key | Purpose |
|---|---|---|---|
| POST | `/api/devices/register` | invite code (or admin key) | `{"name","invite_code","pin"}` → camera token + room key |
| GET / DELETE | `/api/camera` | camera token | camera info / remove camera and all its data |
| POST | `/api/camera/pin` | camera token | set / change the PIN (disconnects phones that used the old PIN) |
| POST | `/api/camera/room-key` | camera token | new room link (old one stops working) |
| POST | `/api/frames` | camera token | detect + save one photo (`file`, optional `captured_at`, `interval_s`) |
| POST | `/api/test-photos` | camera token | save a photo to `data/devices/<id>/eval/images` |
| POST | `/api/room/connect` | none | `{"camera_id","pin"}` → a private key for this phone |
| GET | `/api/room` | room key | room name, photo count, last photo time, voice options |
| WebSocket | `/api/live` | room key (first message) | Talk mode: live spoken conversation, answers only from this room |
| POST | `/api/ask` | room key | `{"question": "Where are my glasses?", "pending": …}` (`pending` = the previous answer's, for replies) |
| POST | `/api/speech` | room key | `{"text", "lang", "voice"}` → WAV in a natural voice (503 = use the browser voice) |
| POST | `/api/transcribe` | room key | `file` (WAV, ≤ 3 MB) → `{"text"}` |
| GET | `/api/objects` | room key | last confirmed location of every object in this room |
| DELETE | `/api/room/history` | room key | delete this room's records |
| GET / POST / DELETE | `/api/zones` | room key | this room's optional zones |
| GET | `/api/test-photos/latest` | room key | this room's latest test photo |
| GET / DELETE | `/api/admin/devices[/{id}]` | admin key | list / remove cameras |
| GET | `/api/health` | none | status and detector only |

Headers: `X-Camera-Token`, `X-Room-Key`, `X-API-Key`.
