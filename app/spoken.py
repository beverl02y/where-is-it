"""Spoken answers: what the app SAYS when a question was asked by voice (microphone or Talk mode).

The written answer stays exact (status label, time, confidence) and is shown in the chat as before.
The spoken one sounds like a person replying in a conversation: short, everyday words, relative times
("about 18 minutes ago"), no percentages. It is built from the SAME record as the written answer, with
no model call, so it is instant, free, and can never say more than the camera evidence shows: anything
not confirmed is still said with "might" / "not sure" (SPEC 6.2, AGENTS.md rule 1).
"""
from __future__ import annotations

import random
import re
from datetime import datetime, timedelta


def ago_en(dt: datetime, now: datetime, tz) -> str:
    """'just a moment ago', 'about 18 minutes ago', 'at 2:27 this afternoon', 'yesterday around 9:05 PM'."""
    mins = (now - dt).total_seconds() / 60
    if mins < 1.5:
        return "just a moment ago"
    if mins < 60:
        return f"about {round(mins)} minutes ago"
    local, today = dt.astimezone(tz), now.astimezone(tz).date()
    clock = f"{local.hour % 12 or 12}:{local.minute:02d}"
    part = "this morning" if local.hour < 12 else "this afternoon" if local.hour < 18 else "this evening"
    if local.date() == today:
        return f"at {clock} {part}"
    ampm = "AM" if local.hour < 12 else "PM"
    if local.date() == today - timedelta(days=1):
        return f"yesterday around {clock} {ampm}"
    return f"on {local.strftime('%B')} {local.day} around {clock} {ampm}"


def ago_ko(dt: datetime, now: datetime, tz) -> str:
    """'방금', '18분 전', '오늘 오후 2시 27분', '어제 오후 9시 5분' (no particle: the sentence adds 에 / 이후로)."""
    mins = (now - dt).total_seconds() / 60
    if mins < 1.5:
        return "방금"
    if mins < 60:
        return f"{round(mins)}분 전"
    local, today = dt.astimezone(tz), now.astimezone(tz).date()
    clock = f"{'오전' if local.hour < 12 else '오후'} {local.hour % 12 or 12}시" + (f" {local.minute}분" if local.minute else "")
    if local.date() == today:
        return f"오늘 {clock}"
    if local.date() == today - timedelta(days=1):
        return f"어제 {clock}"
    return f"{local.month}월 {local.day}일 {clock}"


def ko_at(phrase: str) -> str:
    """'18분 전' -> '18분 전에'; '방금' stays '방금'."""
    return phrase if phrase == "방금" else phrase + "에"


def pick(*options: str) -> str:
    """A little variety, so Talk mode doesn't sound like a recording."""
    return random.choice(options)


def casual(message: str, lang: str = "en") -> str:
    """Any written answer made easier to listen to (lists, AI answers, clarify questions, refusals):
    the confidence numbers and symbols go, the words and every 'might' / 'not confirmed' stay."""
    t = message or ""
    t = re.sub(r"\((?:I read )?(“[^”]*” → “[^”]*”(?:, )?)+\.?\)\s*", "", t)          # "(I read “x” → “y”.)"
    t = re.sub(r",?\s*\d{1,2}% confidence", "", t)                                    # "(…, 95% confidence)"
    t = re.sub(r",?\s*신뢰도 \d{1,2}%", "", t)
    t = re.sub(r"\s*\(\s*\d{1,2}%\s*\)", "", t)                                         # "the desk (88%)"
    t = re.sub(r"\s*\(photo (?:at|from) [^)]*\)", "", t)                              # "(photo at 2:44 PM today)"
    t = re.sub(r"\(\s*\)", "", t)
    t = t.replace("Possibility (not confirmed):", "I'm not sure, but").replace("가능성 (확인되지 않음):", "확실하진 않지만")
    t = t.replace(" — ", ", ").replace("—", ", ").replace("→", " to ").replace("; ", ", ")
    t = re.sub(r"\s+([.,])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()
