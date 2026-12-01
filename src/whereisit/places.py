"""Places: which surface or spot a record is on, and which place a question asks about.

Gemini writes places in words ("on the table next to the laptop", "노트북 왼쪽 테이블 위").
config.yaml `places` lists the words for each place (English and Korean), so

  * a record gets ONE place: the first place word in its phrase ("on the table next to the
    laptop" -> table; "on the laptop on the desk" -> desk, because a laptop is not a place),
    plus how it relates to it (on / under / near),
  * a question gets the place it asks about ("what's on my desk?" -> desk),
  * `confusable_places` says which places people mix up (desk / table / bedside table ...),
    so when the question names a place the camera has never recorded, the app asks which
    recorded place was meant instead of answering about the wrong one.

Everything here is plain word matching: no model call, testable without a network.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# how an item relates to the place word that follows (English) or precedes (Korean) it
REL_ON, REL_UNDER, REL_NEAR = "on", "under", "near"
EN_RELATIONS = [  # longest first
    ("on top of", REL_ON), ("inside of", REL_ON), ("in front of", REL_NEAR), ("next to", REL_NEAR),
    ("underneath", REL_UNDER), ("beneath", REL_UNDER), ("below", REL_UNDER), ("under", REL_UNDER),
    ("inside", REL_ON), ("onto", REL_ON), ("atop", REL_ON), ("on", REL_ON), ("in", REL_ON), ("at", REL_ON),
    ("beside", REL_NEAR), ("behind", REL_NEAR), ("against", REL_NEAR), ("around", REL_NEAR), ("near", REL_NEAR),
    ("by", REL_NEAR),
]
KO_RELATIONS = [("위", REL_ON), ("안", REL_ON), ("속", REL_ON), ("에", REL_ON), ("아래", REL_UNDER),
                ("밑", REL_UNDER), ("옆", REL_NEAR), ("근처", REL_NEAR), ("앞", REL_NEAR), ("뒤", REL_NEAR)]

# "what's in the room / in view / do you see" means the whole picture, not a place
WHOLE_VIEW = re.compile(
    r"\b(?:in (?:the |my )?(?:current )?(?:view|photo|picture|image|room|camera|frame|shot)|"
    r"(?:you|camera) (?:can )?see|visible|around me|in here)\b", re.IGNORECASE)
WHOLE_VIEW_KO = re.compile(r"(방에|방\s*안|방안|화면|카메라|사진|보여|보이)")


@dataclass(frozen=True)
class PlaceHit:
    place: str          # canonical place, e.g. "table"; or the user's own word if it is in no list
    relation: str       # on | under | near
    known: bool = True  # False = not in config.yaml places (matched by its own word only)
    word: str = ""      # the words as written in the question ("desk", "책상"), to rewrite it


class Places:
    def __init__(self, places: dict[str, list[str]], confusable: list[list[str]]):
        self.words: dict[str, str] = {}                       # any word -> canonical place
        for main, others in places.items():
            for w in [main, *others]:
                self.words.setdefault(" ".join(str(w).lower().split()), main)
        self.en = sorted((w for w in self.words if re.fullmatch(r"[a-z ]+", w)), key=len, reverse=True)
        self.ko = sorted((w for w in self.words if re.search(r"[가-힣]", w)), key=len, reverse=True)
        self.groups = [[g for g in grp if g in places] for grp in confusable]
        self.names = list(places)

    # ---------- reading a place phrase ----------
    def canonical(self, word: str | None) -> str | None:
        w = " ".join((word or "").lower().split())
        if not w:
            return None
        if w in self.words:
            return self.words[w]
        if w.endswith("s") and w[:-1] in self.words:          # "shelves" handled by the list; "desks" here
            return self.words[w[:-1]]
        return None

    def _first_en(self, text: str) -> tuple[int, str, str] | None:
        """Earliest place word in English text: (position, word, canonical)."""
        best = None
        for w in self.en:
            m = re.search(rf"\b{re.escape(w)}(?:s|es)?\b", text)
            if m and (best is None or m.start() < best[0] or (m.start() == best[0] and len(m.group(0)) > len(best[1]))):
                best = (m.start(), m.group(0), self.words[w])
        return best

    def _first_ko(self, text: str) -> tuple[int, str, str] | None:
        best = None
        for w in self.ko:
            i = text.find(w)
            if i >= 0 and (best is None or i < best[0] or (i == best[0] and len(w) > len(best[1]))):
                best = (i, w, self.words[w])
        return best

    @staticmethod
    def _en_relation(before: str) -> str:
        before = re.sub(r"\b(?:the|my|a|an|your|this|that|of)\b", " ", before.lower())
        before = " ".join(before.split())
        for phrase, rel in EN_RELATIONS:
            if before.endswith(phrase):
                return rel
        return REL_ON

    @staticmethod
    def _ko_relation(after: str) -> str:
        after = after.strip()
        for word, rel in KO_RELATIONS:
            if after.startswith(word):
                return rel
        return REL_ON

    def of_record(self, label: str | None, label_ko: str | None = None) -> PlaceHit | None:
        """The place of one detection record, from its English phrase (else its Korean one)."""
        text = (label or "").lower()
        hit = self._first_en(text)
        if hit:
            return PlaceHit(hit[2], self._en_relation(text[: hit[0]]))
        ko = label_ko or ""
        hit = self._first_ko(ko)
        if hit:
            return PlaceHit(hit[2], self._ko_relation(ko[hit[0] + len(hit[1]):]))
        return None

    def record_matches(self, label: str | None, label_ko: str | None, asked: PlaceHit) -> bool:
        """Is this record at the place a question asks about?
        "what's on the desk" -> records ON the desk; "what's near the desk" -> on or near it."""
        if not asked.known:                                     # a word not in config: match the word itself
            w = asked.place.lower()
            return bool(re.search(rf"\b{re.escape(w)}", (label or "").lower())) or w in (label_ko or "")
        rec = self.of_record(label, label_ko)
        if rec is None or rec.place != asked.place:
            return False
        return asked.relation == REL_NEAR or rec.relation == asked.relation

    # ---------- reading a question ----------
    def of_question(self, question: str) -> PlaceHit | None:
        """The place a question asks about ("what's on my desk?" -> desk/on), or None for the whole view."""
        q = (question or "").strip()
        if re.search(r"[가-힣]", q):
            if WHOLE_VIEW_KO.search(q) and not self._first_ko(q):
                return None
            hit = self._first_ko(q)
            if hit:
                return PlaceHit(hit[2], self._ko_relation(q[hit[0] + len(hit[1]):]), word=hit[1])
            word = _ko_noun_before_list_word(q)
            return PlaceHit(word, REL_ON, known=False, word=word) if word else None
        low = q.lower()
        if WHOLE_VIEW.search(low) and not self._first_en(low):
            return None
        hit = self._first_en(low)
        if hit:
            return PlaceHit(hit[2], self._en_relation(low[: hit[0]]), word=hit[1])
        # a place word that is not in config.yaml ("what's on the piano?"): use the word itself
        m = re.search(r"\b(?:on top of|inside|under|beneath|below|on|in|at|near|by|beside|next to)\s+"
                      r"(?:the |my |a |your |this |that )?([a-z][a-z-]{2,20})\b", low)
        if m and m.group(1) not in ("it", "there", "here", "now", "today", "view", "room", "camera", "picture",
                                     "photo", "total", "general"):
            return PlaceHit(m.group(1).rstrip("s") if len(m.group(1)) > 4 else m.group(1),
                            self._en_relation(low[: m.start(1)]), known=False, word=m.group(1))
        return None

    def rest_of_label(self, label: str | None) -> str:
        """The record's phrase without its place: "on the table next to the laptop" -> "next to the laptop"."""
        text = (label or "").strip()
        hit = self._first_en(text.lower())
        if not hit:
            return text
        rels = "|".join(re.escape(p) for p, _ in EN_RELATIONS)
        span = re.compile(rf"(?:\b(?:{rels})\s+)?(?:(?:the|my|a|an|your)\s+)?{re.escape(hit[1])}\b[\s,]*", re.IGNORECASE)
        m = span.search(text)
        if not m:
            return text
        return " ".join((text[: m.start()] + " " + text[m.end():]).split()).strip(" ,")

    def ko_name(self, place: str) -> str:
        """A Korean word for a place ("table" -> "테이블"), from config.yaml; else the word itself."""
        for w, p in self.words.items():
            if p == place and re.search(r"[가-힣]", w):
                return w
        return place

    def confusable_with(self, place: str) -> list[str]:
        """Places people mix up with this one, from config.yaml confusable_places (in list order)."""
        out: list[str] = []
        for grp in self.groups:
            if place in grp:
                out += [g for g in grp if g != place and g not in out]
        return out

    def in_text(self, text: str) -> list[str]:
        """Every canonical place named in a short reply ("the table", "테이블이요"), in order of appearance."""
        low = (text or "").lower()
        found: list[tuple[int, str]] = []
        for w in self.en:
            m = re.search(rf"\b{re.escape(w)}(?:s|es)?\b", low)
            if m:
                found.append((m.start(), self.words[w]))
        for w in self.ko:
            i = low.find(w)
            if i >= 0:
                found.append((i, self.words[w]))
        out: list[str] = []
        for _, p in sorted(found):
            if p not in out:
                out.append(p)
        return out


def _ko_noun_before_list_word(q: str) -> str | None:
    """"피아노 위에 뭐 있어?" -> "피아노" (a place not in config.yaml)."""
    head = re.split(r"뭐|뭘|무엇|무슨|전부|모두|다 알려|목록", q, maxsplit=1)[0]
    toks = [t for t in re.findall(r"[가-힣]+", head)
            if t not in {"지금", "현재", "여기", "혹시", "그럼", "근데", "내", "제", "우리"}]
    while toks:
        t = toks.pop()
        for suf in ("위에는", "위에", "위", "안에", "안", "속에", "아래에", "아래", "밑에", "밑", "옆에", "옆",
                    "에는", "에서", "에"):
            if t.endswith(suf) and len(t) > len(suf):
                t = t[: -len(suf)]
                break
        if t and t not in {"위", "안", "속", "아래", "밑", "옆", "근처", "앞", "뒤"}:
            return t
    return None


# words that mean "yes" / "no" in a short reply
YES = re.compile(r"^\s*(?:yes|yeah|yep|yup|sure|right|correct|that's right|that one|ok(?:ay)?|exactly|"
                 r"응|어|네|예|맞아|맞아요|맞습니다|그래|그래요|좋아|ㅇㅇ)\b", re.IGNORECASE)
NO = re.compile(r"^\s*(?:no|nope|nah|neither|none|not really|아니|아니요|아뇨|아니야|둘 다 아니|ㄴㄴ)", re.IGNORECASE)
