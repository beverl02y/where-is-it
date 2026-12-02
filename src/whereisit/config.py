"""Loads config.yaml into typed settings objects."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Zone:
    name: str
    label: str
    polygon: list[tuple[float, float]]


@dataclass
class ObjectClass:
    key: str
    display: str
    plural: bool
    hint: str            # what Gemini should look for, e.g. "earphones (earbuds, AirPods case ...)"
    aliases: list[str]   # words a user may type in a question


@dataclass
class Settings:
    db_path: str = "data/whereisit.db"
    api_key: str = ""
    timezone: str = "Asia/Seoul"
    save_frames: bool = False
    retention_days: int = 30
    trace_enabled: bool = True       # one JSON line per question in trace_path (src/whereisit/trace.py)
    trace_path: str = "logs/trace.jsonl"
    trace_rooms: tuple[str, ...] = ()  # only these trace room names are written; empty = every room
    model_type: str = "gemini"       # gemini | none (demo/tests)
    store_threshold: float = 0.15
    confirm_threshold: float = 0.75
    detect_all_objects: bool = True  # also find/answer about items beyond the 7 key objects
    current_window_seconds: int = 120
    objects: dict[str, ObjectClass] = field(default_factory=dict)
    ambiguous_terms: dict[str, list[str]] = field(default_factory=dict)
    same_items: dict[str, str] = field(default_factory=dict)   # other name -> one name ("facial mask" -> "face mask")
    location_mode: str = "auto"      # auto | zones
    zones: list[Zone] = field(default_factory=list)   # example zones (location.mode: zones)
    fallback_location: str = "in the room, outside the marked areas"
    gemini_model: str = "gemini-3.8-flash"
    gemini_thinking_level: str = "low"
    gemini_media_resolution: str = "high"
    gemini_max_image_side: int = 1600
    gemini_tiles: int = 2                 # 2 = also send 4 zoomed-in parts (sees far/small items)
    gemini_max_distance_m: float = 3.0    # look for items up to about this far from the camera
    gemini_timeout_s: float = 30
    gemini_name_hints: tuple[str, ...] = ()   # extra naming guidance for Gemini (what looks like what)
    rag_enabled: bool = True              # hybrid RAG fallback for questions the rules can't answer
    rag_model: str = ""                   # "" = same as gemini_model
    rag_lookback_days: int = 7
    rag_max_records: int = 40
    rag_max_items: int = 60
    rag_timeout_s: float = 15
    rag_thinking_level: str = "minimal"   # minimal = fastest answers; low = the earlier setting
    rag_max_output_tokens: int = 400      # an answer is 1-4 sentences
    gemini_max_objects: int = 40
    invite_code: str = ""            # needed to set up a new camera (WIIA_INVITE_CODE)
    max_devices: int = 20
    places: dict[str, list[str]] = field(default_factory=dict)        # place -> other words for it
    confusable_places: list[list[str]] = field(default_factory=list)  # places people mix up
    # voice: natural speech (Gemini TTS) and transcription for browsers without speech recognition
    tts_enabled: bool = True
    tts_model: str = "gemini-3.8-flash-tts"
    tts_voices: tuple[str, ...] = ("Kore", "Puck")
    tts_voice_labels: tuple[tuple[str, str], ...] = (("Female", "Kore"), ("Male", "Puck"))
    tts_voice_en: str = "Kore"
    tts_voice_ko: str = "Kore"
    tts_style: str = ""
    tts_max_chars: int = 700
    tts_timeout_s: float = 20
    transcribe_enabled: bool = True
    transcribe_model: str = ""       # "" = same as gemini_model
    transcribe_max_seconds: int = 20
    # live conversation (Talk mode): Gemini Live speech-to-speech, relayed by this server
    live_enabled: bool = True
    live_model: str = "gemini-3.8-live"
    live_max_minutes: int = 10          # one conversation at most this long
    live_idle_seconds: int = 60         # ends after this long with nobody speaking
    live_max_sessions: int = 4          # conversations at the same time on this server (cost guard)
    reply_enabled: bool = True       # Talk mode: Gemini words the spoken reply like a person (voice.reply_text)
    reply_model: str = ""            # "" = same as gemini_model
    reply_timeout_s: float = 8


def parse_same_items(raw: dict) -> dict[str, str]:
    """config.yaml same_items: {"face mask": ["mask", "facial mask", ...]} -> {"mask": "face mask", ...}.
    Each name is stored as typed, singular, and without spaces ("facemask")."""
    from .appearance import name_forms
    out: dict[str, str] = {}
    for main, others in raw.items():
        main = " ".join(str(main).lower().split())
        for name in [main, *(others or [])]:
            for form in name_forms(str(name)):
                out.setdefault(form, main)
    return out


DEFAULT_CONFIG = "config/config.yaml"
OLD_CONFIG = "config.yaml"           # the location before the src/ layout; still read if it is the only one


def config_path(path: str | os.PathLike | None = None) -> Path:
    """WIIA_CONFIG or the given path; else config/config.yaml, or ./config.yaml in an older folder."""
    chosen = path or os.environ.get("WIIA_CONFIG")
    if chosen:
        return Path(chosen)
    if not Path(DEFAULT_CONFIG).exists() and Path(OLD_CONFIG).is_file():
        return Path(OLD_CONFIG)
    return Path(DEFAULT_CONFIG)


def load_settings(path: str | os.PathLike | None = None) -> Settings:
    path = config_path(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    server = raw.get("server", {}) or {}
    det = raw.get("detection", {}) or {}
    gem = raw.get("gemini", {}) or {}
    rag = raw.get("rag", {}) or {}
    search = raw.get("search", {}) or {}
    loc = raw.get("location", {}) or {}
    devices = raw.get("devices", {}) or {}
    voice = raw.get("voice", {}) or {}

    objects = {}
    for key, o in (raw.get("objects") or {}).items():
        display = o.get("display", key)
        objects[key] = ObjectClass(
            key=key,
            display=display,
            plural=bool(o.get("plural", False)),
            hint=str(o.get("hint", display)),
            aliases=list(o.get("aliases", [key])),
        )

    s = Settings(
        db_path=os.environ.get("WIIA_DB_PATH", server.get("db_path", "data/whereisit.db")),
        api_key=os.environ.get("WIIA_API_KEY", server.get("api_key", "")),
        timezone=server.get("timezone", "Asia/Seoul"),
        save_frames=bool(server.get("save_frames", False)),
        retention_days=int(server.get("retention_days", 30)),
        trace_enabled=os.environ.get("WIIA_TRACE_ENABLED", str(server.get("trace_enabled", True))).strip().lower()
        not in ("false", "0", "no", "off"),
        trace_path=os.environ.get("WIIA_TRACE_PATH", server.get("trace_path", "logs/trace.jsonl")),
        trace_rooms=tuple(r.strip() for r in (
            os.environ["WIIA_TRACE_ROOMS"].split(",") if "WIIA_TRACE_ROOMS" in os.environ
            else (server.get("trace_rooms") or [])) if str(r).strip()),
        model_type=os.environ.get("WIIA_MODEL_TYPE", det.get("model_type", "gemini")),
        store_threshold=float(det.get("store_threshold", 0.15)),
        confirm_threshold=float(det.get("confirm_threshold", 0.75)),
        detect_all_objects=bool(det.get("detect_all_objects", True)),
        current_window_seconds=int(search.get("current_window_seconds", 120)),
        objects=objects,
        ambiguous_terms={k.lower(): list(v) for k, v in (raw.get("ambiguous_terms") or {}).items()},
        same_items=parse_same_items(raw.get("same_items") or {}),
        location_mode=str(loc.get("mode", "auto")),
        zones=parse_zones(raw.get("zones") or []),
        fallback_location=raw.get("fallback_location", "in the room, outside the marked areas"),
        gemini_model=os.environ.get("WIIA_GEMINI_MODEL", gem.get("model", "gemini-3.8-flash")),
        gemini_thinking_level=str(gem.get("thinking_level", "low")),
        gemini_media_resolution=str(gem.get("media_resolution", "high")),
        gemini_max_image_side=int(gem.get("max_image_side", 1600)),
        gemini_tiles=max(1, min(3, int(gem.get("tiles", 2)))),
        gemini_max_distance_m=float(gem.get("max_distance_m", 3.0)),
        gemini_timeout_s=float(gem.get("timeout_seconds", 30)),
        gemini_name_hints=tuple(str(h).strip() for h in (gem.get("name_hints") or []) if str(h).strip()),
        rag_enabled=os.environ.get("WIIA_RAG_ENABLED", str(rag.get("enabled", True))).strip().lower()
        not in ("0", "false", "no", "off"),
        rag_model=str(rag.get("model") or ""),
        rag_lookback_days=int(rag.get("lookback_days", 7)),
        rag_max_records=int(rag.get("max_records", 40)),
        rag_max_items=int(rag.get("max_items", 60)),
        rag_timeout_s=float(rag.get("timeout_seconds", 15)),
        rag_thinking_level=str(rag.get("thinking_level", "minimal")),
        rag_max_output_tokens=int(rag.get("max_output_tokens", 400)),
        gemini_max_objects=int(gem.get("max_objects", 40)),
        invite_code=os.environ.get("WIIA_INVITE_CODE", str(devices.get("invite_code", ""))),
        max_devices=int(devices.get("max_devices", 20)),
        places={str(k).lower(): [str(w).lower() for w in (v or [])] for k, v in (raw.get("places") or {}).items()},
        confusable_places=[[str(p).lower() for p in grp] for grp in (raw.get("confusable_places") or [])],
        tts_enabled=_flag(os.environ.get("WIIA_TTS_ENABLED", voice.get("tts_enabled", True))),
        tts_model=str(voice.get("tts_model") or "gemini-3.8-flash-tts"),
        tts_voices=tuple(name for _, name in _voice_choices(voice.get("voices"))),
        tts_voice_labels=_voice_choices(voice.get("voices")),
        tts_voice_en=str(voice.get("voice_en") or "Kore"),
        tts_voice_ko=str(voice.get("voice_ko") or "Kore"),
        tts_style=str(voice.get("style") or "").strip(),
        tts_max_chars=int(voice.get("max_chars", 700)),
        tts_timeout_s=float(voice.get("timeout_seconds", 20)),
        transcribe_enabled=_flag(voice.get("transcribe_enabled", True)),
        transcribe_model=str(voice.get("transcribe_model") or ""),
        transcribe_max_seconds=int(voice.get("transcribe_max_seconds", 20)),
        live_enabled=_flag(os.environ.get("WIIA_LIVE_ENABLED", voice.get("live_enabled", True))),
        live_model=str(voice.get("live_model") or "gemini-3.8-live"),
        live_max_minutes=int(voice.get("live_max_minutes", 10)),
        live_idle_seconds=int(voice.get("live_idle_seconds", 60)),
        live_max_sessions=int(voice.get("live_max_sessions", 4)),
        reply_enabled=_flag(os.environ.get("WIIA_REPLY_ENABLED", voice.get("reply_enabled", True))),
        reply_model=str(voice.get("reply_model") or ""),
        reply_timeout_s=float(voice.get("reply_timeout_seconds", 8)),
    )
    if s.model_type not in ("gemini", "none"):
        raise ValueError("detection.model_type must be 'gemini' or 'none'")
    if s.location_mode not in ("auto", "zones"):
        raise ValueError("location.mode must be 'auto' or 'zones'")
    for grp in s.confusable_places:
        for p in grp:
            if p not in s.places:
                raise ValueError(f"confusable_places: {p!r} is not listed under places")
    if s.store_threshold > s.confirm_threshold:
        raise ValueError("store_threshold must be <= confirm_threshold")
    return s


def _voice_choices(raw) -> tuple[tuple[str, str], ...]:
    """config.yaml voices: {Female: Kore, Male: Puck} -> (("Female", "Kore"), ...); a plain list keeps the names."""
    if isinstance(raw, dict) and raw:
        return tuple((str(label), str(name)) for label, name in raw.items())
    if isinstance(raw, list) and raw:
        return tuple((str(n), str(n)) for n in raw)
    return (("Female", "Kore"), ("Male", "Puck"))


def _flag(value) -> bool:
    return str(value).strip().lower() not in ("0", "false", "no", "off", "")


def parse_zones(items: list) -> list[Zone]:
    zones = []
    for z in items:
        name = str(z["name"]).strip()
        if not re.fullmatch(r"[a-z0-9_]{1,40}", name):
            raise ValueError(f"bad zone name: {name!r}")
        poly = [(float(x), float(y)) for x, y in z["polygon"]]
        if len(poly) < 3 or not all(0 <= v <= 1 for p in poly for v in p):
            raise ValueError(f"zone {name}: needs 3+ points inside the image")
        label = str(z.get("label") or f"on the {name.replace('_', ' ')}").strip()[:60]
        zones.append(Zone(name=name, label=label, polygon=poly))
    return zones
