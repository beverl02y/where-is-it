"""LIST questions, answered by the rules: "What's on the desk?", "What do you see?", "책상 위에 뭐 있어?".

  1. Which place is asked about (app/places.py)? None = the whole camera view.
  2. Has this camera ever recorded that place? If not, and the owner explained it before
     ("desk" = the table in this room), use that. Otherwise ASK which recorded place was meant
     (desk / table / bedside table ...) instead of answering about the wrong place.
  3. List every item of the latest photo at that place — each one separately, so two pens of
     different colour or shape are two lines. Confirmed items (>= 75%) are stated as facts;
     weaker ones only as "possibly (not confirmed)".

No model call: instant, free, and the same records always give the same answer.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from . import korean as K
from .places import NO, REL_NEAR, REL_ON, REL_UNDER, YES, PlaceHit, Places
from .rag import LIST_EN, LIST_KO, _time_window

if TYPE_CHECKING:                                   # pragma: no cover
    from .db import DetectionRecord
    from .search import Answer, SearchEngine

MORE_LIST_EN = re.compile(r"\b(?:how many (?:things|items|objects|stuff)|show me everything|list (?:the |all )?"
                          r"(?:things|items|objects|everything)|anything (?:on|in|under|near)|"
                          r"what(?:'s|s| is| are)\b.{0,30}\b(?:next to|behind|in front of|beside|close to))\b", re.IGNORECASE)
PAST_EN = re.compile(r"\b(?:was|were|did|had|yesterday|earlier|ago|this morning|last night|before|used to)\b", re.IGNORECASE)
PAST_KO = re.compile(r"(었|았|였|어제|아까|아침|오전에|전에|그때)")
NUMBERS = {"one": 0, "two": 1, "three": 2, "four": 3, "five": 4}     # only as the whole reply ("two")
ORDINALS = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2,
            "fourth": 3, "4th": 3, "fifth": 4, "5th": 4,
            "첫": 0, "첫번째": 0, "첫 번째": 0, "두번째": 1, "두 번째": 1, "세번째": 2, "세 번째": 2,
            "네번째": 3, "네 번째": 3, "다섯번째": 4, "다섯 번째": 4}
REL_WORD = {REL_ON: "on", REL_UNDER: "under", REL_NEAR: "near"}
REL_KO = {REL_ON: "위", REL_UNDER: "아래", REL_NEAR: "근처"}


def is_list_question(question: str) -> bool:
    q = question or ""
    if K.is_korean(q):
        return bool(LIST_KO.search(q))
    return bool(LIST_EN.search(q) or MORE_LIST_EN.search(q))


def is_past(question: str) -> bool:
    q = question or ""
    return bool(PAST_KO.search(q) if K.is_korean(q) else PAST_EN.search(q))


def pick_option(reply: str, options: list[str], names: dict[str, list[str]] | None = None) -> int | None:
    """Which option a short reply chose: by name ("the table"), by number ("2", "the second one",
    "두 번째") or "yes" when there is only one option. None = no clear choice."""
    low = (reply or "").strip().lower()
    hits = []
    for i, opt in enumerate(options):
        words = [opt.lower(), *[n.lower() for n in (names or {}).get(opt, [])]]
        if any((re.search(rf"\b{re.escape(w)}", low) if re.fullmatch(r"[a-z0-9 \-']+", w) else w in low)
               for w in words if w):
            hits.append(i)
    if len(hits) == 1:
        return hits[0]
    m = re.fullmatch(r"\s*(?:no\.?\s*|number\s*|#)?(\d)\s*(?:번|번째)?\s*[.!]?\s*", low)
    if m and 1 <= int(m.group(1)) <= len(options):
        return int(m.group(1)) - 1
    m = re.fullmatch(r"\s*(?:the |number )?(one|two|three|four|five)\s*[.!]?\s*", low)
    if m and NUMBERS[m.group(1)] < len(options):
        return NUMBERS[m.group(1)]
    for word, i in sorted(ORDINALS.items(), key=lambda x: -len(x[0])):
        if (re.search(rf"\b{word}\b", low) if word.isascii() else word in low) and i < len(options):
            return i
    if len(options) == 1 and YES.search(low) and not NO.search(low):
        return 0
    return None


def _ro(word: str) -> str:
    """Korean 으로/로: "테이블로", "책상으로", "서랍로" -> "서랍으로" (ㄹ takes 로)."""
    last = word[-1:] or "x"
    if "가" <= last <= "힣":
        jong = (ord(last) - 0xAC00) % 28
        return word + ("로" if jong in (0, 8) else "으로")
    return word + "(으)로"


class Lister:
    def __init__(self, engine: SearchEngine):
        self.e = engine
        self.s = engine.s
        self.db = engine.db
        self.places = Places(self.s.places, self.s.confusable_places)

    # ---------- what this camera has recorded ----------
    def known_places(self, dev: str | None, now: datetime) -> dict[str, str]:
        """canonical place -> newest time it was seen (ISO), from recent records and this room's zones."""
        since = now - timedelta(days=max(self.s.rag_lookback_days, 7))
        out: dict[str, str] = {}
        for label, label_ko, t in self.db.place_phrases(dev, since):
            hit = self.places.of_record(label, label_ko)
            if hit and hit.place not in out:
                out[hit.place] = t
        for z in (self.db.get_zones(dev) if dev else []):
            hit = self.places.of_record(z["label"]) or (PlaceHit(self.places.canonical(z["name"]), REL_ON)
                                                         if self.places.canonical(z["name"]) else None)
            if hit and hit.place not in out:
                out[hit.place] = ""
        return out

    # ---------- the answer ----------
    def answer(self, question: str, now: datetime, dev: str | None, forced: PlaceHit | None = None,
               note: str = "", rag_available: bool = False) -> Answer | None:
        """A list answer, a clarify question, or None (not a list question / leave it to RAG)."""
        from .search import Answer
        if forced is None and not is_list_question(question):
            return None
        ko = K.is_korean(question)
        asked = forced or self.places.of_question(question)
        known = self.known_places(dev, now)

        if asked is not None and asked.known and asked.place not in known:
            alias = self.db.place_alias(dev, asked.place)
            if alias and alias in known:              # the owner told us before: "desk" = the table
                note = note or (f"(“{asked.word or asked.place}” = {self.places.ko_name(alias)}) " if ko
                                else f"(Taking “{asked.word or asked.place}” to mean the {alias}, as you told me.) ")
                asked = PlaceHit(alias, asked.relation, True, asked.word)
            else:
                return self._clarify(question, asked, known, now, ko)
        if asked is not None and not asked.known and not self._unknown_word_seen(asked, dev, now):
            return self._clarify(question, asked, known, now, ko)

        if is_past(question) and forced is None and rag_available:
            return None                               # "what WAS on my desk this morning?" -> RAG
        frame, when_note = self._frame_for(question, now, dev)
        if frame is None:
            msg = "아직 카메라 사진이 들어오지 않았어요." if ko else "No camera images have been received yet."
            ans = Answer("not_found", note + msg)
            ans.final = True
            return ans
        recs = self.db.detections_in_frame(frame.id, dev)
        if asked is not None:
            recs = [r for r in recs if self.places.record_matches(r.location_label, r.location_ko, asked)]
        fresh = (now - frame.captured_at) <= timedelta(seconds=self.e.current_window(frame))
        ans = self._list(recs, asked, frame, fresh, now, ko, when_note, dev)
        ans.message = note + ans.message
        ans.final = True
        return ans

    def _unknown_word_seen(self, asked: PlaceHit, dev: str | None, now: datetime) -> bool:
        since = now - timedelta(days=max(self.s.rag_lookback_days, 7))
        return any(self.places.record_matches(label, ko, asked) for label, ko, _ in self.db.place_phrases(dev, since))

    def _frame_for(self, question: str, now: datetime, dev: str | None):
        """The latest photo, or the latest one inside a time the question names ("this morning")."""
        window = _time_window(question, now.astimezone(self.e.tz)) if is_past(question) else None
        if window:
            f = self.db.latest_frame_between(dev, window[0], window[1])
            if f is not None:
                return f, ""
        return self.db.latest_frame(dev), ("" if not window else "window-empty")

    # ---------- clarify: which place did you mean? ----------
    def _clarify(self, question: str, asked: PlaceHit, known: dict[str, str], now: datetime, ko: bool) -> Answer:
        from .search import Answer
        word = asked.word or asked.place
        if asked.known:
            cands = [p for p in self.places.confusable_with(asked.place) if p in known]
        else:                                          # a word in no list ("piano"): offer recorded places
            cands = []
        cands.sort(key=lambda p: known.get(p, ""), reverse=True)    # most recently seen first
        if not cands:
            cands = sorted(known, key=lambda p: known[p], reverse=True)
        cands = cands[:4]
        if not cands:
            msg = (f"카메라 기록에 {K.josa(word, '이가')} 없어요. 아직 카메라가 기록한 장소가 없어요." if ko else
                   f"The camera hasn't recorded {self._a(word)} in this room, and no places have been recorded yet.")
            ans = Answer("not_found", msg)
            ans.final = True
            return ans
        if ko:
            names = [self.places.ko_name(p) for p in cands]
            opts = " 또는 ".join(names) if len(names) <= 2 else ", ".join(names[:-1]) + " 또는 " + names[-1]
            msg = (f"카메라 기록에는 {K.josa(word, '이가')} 없어요. 혹시 {K.josa(opts, '을를')} 말씀하신 건가요?"
                   if asked.known else
                   f"카메라 기록에서 “{word}”{'을' if K.has_batchim(word) else '를'} 찾지 못했어요. "
                   f"카메라가 본 장소는 {opts}예요. 어느 곳을 말씀하신 건가요?")
            options = names
        else:
            names = [f"the {p}" for p in cands]
            opts = " or ".join(names) if len(names) <= 2 else ", ".join(names[:-1]) + " or " + names[-1]
            msg = (f"I haven't seen {self._a(word)} in this room. Did you mean {opts}?" if len(cands) == 1 and asked.known
                   else f"I haven't seen {self._a(word)} in this room, but the camera has recorded {opts}. "
                   f"Which one did you mean?" if asked.known else
                   f"I haven't recorded anything at “{word}”. The places the camera has seen are {opts}. "
                   f"Which one did you mean?")
            options = [p for p in cands]
        ans = Answer("clarify", msg, location=None)
        ans.options = options + (["아니요"] if ko else ["No"])
        ans.pending = {"kind": "place", "question": question, "asked": asked.place if asked.known else word,
                       "word": word, "relation": asked.relation, "options": cands}
        ans.final = True
        return ans

    @staticmethod
    def _a(word: str) -> str:
        return ("an " if word[:1].lower() in "aeiou" else "a ") + word

    # ---------- the list ----------
    def _list(self, recs: list[DetectionRecord], asked: PlaceHit | None, frame, fresh: bool, now: datetime,
              ko: bool, when_note: str, dev: str | None) -> Answer:
        from .search import Answer, pct
        thr = self.s.confirm_threshold
        sure = [r for r in recs if r.confidence >= thr]
        maybe = [r for r in recs if r.confidence < thr]
        e = self.e
        if ko:
            when = e._when_ko(frame.captured_at, now)
            where = (f"{self.places.ko_name(asked.place)} {REL_KO[asked.relation]}" if asked and asked.known
                     else f"“{asked.word}” {REL_KO[asked.relation]}" if asked else "카메라 화면")
            head = (f"지금 {where}에" if fresh else f"마지막 사진({when})에서 {where}에")
            if not recs:
                msg = (f"{head} 보이는 물건이 없어요 ({when} 사진). 다른 물건 아래에 있거나 카메라에 보이지 않는 "
                       f"물건은 알 수 없어요.")
                return Answer("not_found", msg)
            parts = [f"{e._label_ko(r)} ({self._place_detail_ko(r, asked)}{pct(r.confidence)})" for r in sure]
            msg = f"{head} 물건 {len(sure)}개가 보여요" + ("" if fresh else " (그 뒤로 바뀌었을 수 있어요)") + \
                f": {', '.join(parts)}." if sure else f"{head} 확실히 보이는 물건은 없어요."
            if maybe:
                msg += " 가능성 (확인되지 않음): " + ", ".join(
                    f"{e._label_ko(r)} ({self._place_detail_ko(r, asked)}{pct(r.confidence)})" for r in maybe) + "."
            if not fresh:
                msg = f"카메라가 최근 사진을 보내지 않았어요 (마지막 사진: {when}). " + msg
        else:
            when = e._when(frame.captured_at, now)
            where = (f"{REL_WORD[asked.relation]} the {asked.place}" if asked and asked.known
                     else f"{REL_WORD[asked.relation]} the {asked.word}" if asked else "in the camera view")
            if not recs:
                msg = (f"I can't see anything {where} in the {'current camera view' if fresh else 'latest photo'} "
                       f"(photo {when}). Things under other objects or out of view can't be seen.")
                return Answer("not_found", msg)
            n = len(sure)
            parts = [f"{self._label(r)} ({self._place_detail(r, asked)}{pct(r.confidence)})" for r in sure]
            if fresh:
                msg = (f"{where[0].upper() + where[1:]} I can see {n} item{'s' if n != 1 else ''} right now "
                       f"(photo {when}): {self._join(parts)}." if sure else
                       f"I can't clearly see anything {where} right now (photo {when}).")
            else:
                msg = (f"The camera hasn't sent a recent image, so this is from the latest photo ({when}) and may "
                       f"have changed. {where[0].upper() + where[1:]} there {'were' if n != 1 else 'was'} {n} "
                       f"item{'s' if n != 1 else ''}: {self._join(parts)}." if sure else
                       f"The latest photo ({when}) shows nothing clearly {where}.")
            if maybe:
                msg += " Possibly also (not confirmed): " + self._join(
                    [f"{self._label(r)} ({self._place_detail(r, asked)}{pct(r.confidence)})" for r in maybe]) + "."
        if when_note == "window-empty":
            msg = ("그 시간의 사진이 없어서 가장 최근 사진으로 답할게요. " if ko else
                   "There is no photo from that time, so this is the latest photo. ") + msg
        top = sure[0] if sure else None
        status = ("current" if fresh else "last_seen") if sure else "possible"
        loc = (f"{REL_WORD[asked.relation]} the {asked.place if asked.known else asked.word}" if asked else None)
        ans = Answer(status, msg, object=None, location=loc,
                     seen_at=e._local_iso(frame.captured_at) if sure else None,
                     confidence=round(top.confidence, 3) if top else None, confirmed=bool(sure))
        ans.items = [{"object": r.object, "appearance": r.appearance or r.object, "location": r.location_label,
                      "confidence": round(r.confidence, 3), "confirmed": r.confidence >= thr} for r in sure + maybe]
        return ans

    def _label(self, r: DetectionRecord) -> str:
        return r.appearance or self.e._display(r.object)

    def _place_detail(self, r: DetectionRecord, asked: PlaceHit | None) -> str:
        """For a place question, only what is left of the phrase ("next to the laptop"); else the full phrase."""
        if asked is None:
            return f"{r.location_label}, "
        hit = self.places.of_record(r.location_label, r.location_ko)
        if hit is None or hit.relation != REL_ON:
            return f"{r.location_label}, "
        rest = self.places.rest_of_label(r.location_label)
        return f"{rest}, " if rest else ""

    def _place_detail_ko(self, r: DetectionRecord, asked: PlaceHit | None) -> str:
        place = K.place_ko(r.location, r.location_label, r.location_ko)
        return f"{place}, "

    @staticmethod
    def _join(parts: list[str]) -> str:
        if len(parts) <= 2:
            return " and ".join(parts)
        return "; ".join(parts[:-1]) + f"; and {parts[-1]}"

    # ---------- the reply to "did you mean the table?" ----------
    def follow_up(self, reply: str, pending: dict, now: datetime, dev: str | None) -> Answer | None:
        from .search import Answer
        options = [str(o) for o in pending.get("options") or []][:6]
        question = str(pending.get("question") or "")[:300]
        asked = str(pending.get("asked") or "")[:40]
        word = str(pending.get("word") or asked)[:40]
        relation = pending.get("relation") if pending.get("relation") in REL_WORD else REL_ON
        ko = K.is_korean(question) or K.is_korean(reply)
        known = self.known_places(dev, now)
        options = [o for o in options if o in known]
        names = {o: [self.places.ko_name(o), *[w for w, p in self.places.words.items() if p == o]] for o in options}
        i = pick_option(reply, options, names)
        if i is None:
            chosen = [p for p in self.places.in_text(reply) if p in known]
            i = options.index(chosen[0]) if chosen and chosen[0] in options else None
            if i is None and len(chosen) == 1:     # a recorded place that was not offered: still fine
                options, i = options + chosen, len(options)
        if i is None:
            if NO.search(reply or ""):
                places = [self.places.ko_name(p) if ko else f"the {p}" for p in
                          sorted(known, key=lambda p: known[p], reverse=True)[:5]]
                msg = (f"알겠어요. 카메라 기록에 {K.josa(word, '이가')} 없어서 그곳에 뭐가 있는지는 알려 드릴 수 없어요. "
                       f"카메라가 본 장소: {', '.join(places)}." if ko else
                       f"OK. The camera hasn't recorded {self._a(word)}, so I can't say what is there. "
                       f"Places it has seen: {', '.join(places)}.")
                ans = Answer("not_found", msg)
                ans.final = True
                return ans
            return None                                # not an answer to the question: treat it as a new one
        place = options[i]
        if asked and asked in self.places.names and asked not in known:
            self.db.set_place_alias(dev, asked, place)  # remember: in this room "desk" means the table
            note = (f"알겠어요. 이 방에서는 “{word}”{'을' if K.has_batchim(word) else '를'} "
                    f"{_ro(self.places.ko_name(place))} 기억할게요. " if ko else
                    f"Got it — in this room I'll take “{word}” to mean the {place}. ")
        else:
            note = ""
        hit = PlaceHit(place, relation, True, word)
        if is_past(question) and self.e.rag:           # past question: let the AI answer with the right place
            return None if not question else self.e.ask_rewritten(
                self.rewrite(question, word, place, ko), now, dev, note)
        return self.answer(question, now, dev, forced=hit, note=note)

    def rewrite(self, question: str, word: str, place: str, ko: bool) -> str:
        new = self.places.ko_name(place) if ko else place
        out = re.sub(re.escape(word), new, question, count=1, flags=re.IGNORECASE) if word else question
        return out if out != question else question
