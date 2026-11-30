"""Camera client: grabs a photo from a camera every N seconds and sends it to the Where-Is-It AI server.

Runs on a computer at home that can reach the camera (laptop, mini-PC, Raspberry Pi, NAS). Works with
  * a webcam / USB camera / HDMI capture card          --device 0
  * a CCTV, NVR channel or home IP camera (RTSP/HTTP)  --cctv "rtsp://user:pass@192.168.0.20:554/stream1"
  * a home camera by brand, no URL hunting             --brand tapo --host 192.168.0.31 --user u --password p
  * a camera's JPEG snapshot address                   --snapshot "http://192.168.0.20/ISAPI/Streaming/channels/101/picture"
  * several cameras at once, one room each             --cameras cameras.yaml

  # first time: set this camera up (prints its camera token and room link)
  python capture/camera_client.py --server https://… --register "Living room" --invite CODE --pin 2580
  # find ONVIF cameras on the home network, and test one without sending anything
  python capture/camera_client.py --discover
  python capture/camera_client.py --test --brand hikvision --host 192.168.0.20 --user admin --password …
  # run
  python capture/camera_client.py --server https://… --camera-token cam_… --interval 900 --brand tapo …
  python capture/camera_client.py --cameras cameras.yaml          # see capture/cameras.example.yaml
  # pan/tilt camera (Tapo C200 …): check it can turn, then sweep left - centre - right
  python capture/camera_client.py --ptz-test --brand tapo --host 192.168.0.31 --user u --password p
  python capture/camera_client.py --server https://… --camera-token cam_… --brand tapo --host … --user u \
      --password p --patrol --interval 60          # photo, 10 s later turn; the camera turns every 70 s

Camera passwords are never printed and never sent to the Where-Is-It server: only photos are.
"""
from __future__ import annotations

import argparse
import atexit
import os
import re
import socket
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

# CCTV streams: use TCP for RTSP (UDP drops packets on Wi-Fi and gives grey/torn frames) and give up
# on a dead stream after 10 s instead of hanging. Must be set before OpenCV opens the first stream.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;10000000")
# OpenCV's own warnings print the full camera address, password included ("Couldn't read video stream from
# file rtsp://user:PASSWORD@…"). Keep them quiet; this program prints its own messages with the password hidden.
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

def _hide_passwords_in_library_messages() -> None:
    """OpenCV and FFmpeg print the camera address with its password ("rtsp://user:PASSWORD@...") in their own
    messages (to both outputs), and some versions ignore OPENCV_LOG_LEVEL. Everything they write to the terminal
    goes through a filter that replaces the user:password part with ***. This program's own messages bypass it."""
    if os.name == "nt":                                   # Windows: rely on OPENCV_LOG_LEVEL above
        return
    secret = re.compile(rb"://[^/@\s\"']+:[^/@\s\"']*@")

    def pump(read_end: int, terminal: int) -> None:
        with os.fdopen(read_end, "rb", buffering=0) as pipe:
            pending = b""
            while chunk := pipe.read(4096):
                pending += chunk
                *lines, pending = pending.split(b"\n")
                for line in lines:
                    os.write(terminal, secret.sub(b"://***@", line) + b"\n")
            if pending:
                os.write(terminal, secret.sub(b"://***@", pending))

    pumps = []
    for fd, name in ((1, "stdout"), (2, "stderr")):
        try:
            terminal = os.dup(fd)                         # the real terminal
            read_end, write_end = os.pipe()
            os.dup2(write_end, fd)                        # library messages now go into the pipe
            os.close(write_end)
        except OSError:
            continue
        # Python's own messages (print, errors) go straight to the terminal, in order and without delay
        setattr(sys, name, open(terminal, "w", buffering=1, encoding="utf-8", errors="replace", closefd=False))
        t = threading.Thread(target=pump, args=(read_end, terminal), daemon=True, name=f"hide-passwords-{name}")
        t.start()
        pumps.append((fd, terminal, t))

    def finish() -> None:
        """At exit: close the pipes so the filter writes out the last messages, then wait for it."""
        for fd, terminal, _ in pumps:
            try:
                os.dup2(terminal, fd)                     # closes the pipe's last write end -> filter sees the end
            except OSError:
                pass
        for _, _, t in pumps:
            t.join(timeout=2)

    atexit.register(finish)


_hide_passwords_in_library_messages()

import cv2  # noqa: E402
import requests  # noqa: E402

# ---------------------------------------------------------------- camera brands
# RTSP addresses of common home cameras and CCTV/NVRs. {auth} = "user:password@", {ch} = channel (1, 2 …).
# Cloud-only cameras (Ring, Nest, Arlo, Blink, most Xiaomi) have no local stream: use a phone instead.
BRANDS: dict[str, dict] = {
    "tapo":      {"main": "rtsp://{auth}{host}:554/stream1", "sub": "rtsp://{auth}{host}:554/stream2",
                  "note": "TP-Link Tapo: in the Tapo app, Camera settings → Advanced → Camera account (that user/password)."},
    "hikvision": {"main": "rtsp://{auth}{host}:554/Streaming/Channels/{ch}01",
                  "sub": "rtsp://{auth}{host}:554/Streaming/Channels/{ch}02",
                  "snapshot": "http://{host}/ISAPI/Streaming/channels/{ch}01/picture",
                  "note": "Hikvision / HiLook / Annke cameras and NVRs (channel = NVR camera number)."},
    "ezviz":     {"main": "rtsp://{auth}{host}:554/h264/ch1/main/av_stream",
                  "sub": "rtsp://{auth}{host}:554/h264/ch1/sub/av_stream",
                  "note": "EZVIZ: user 'admin', password = the 6-letter verification code on the camera label; "
                          "turn on 'LAN live view' / RTSP in the app."},
    "dahua":     {"main": "rtsp://{auth}{host}:554/cam/realmonitor?channel={ch}&subtype=0",
                  "sub": "rtsp://{auth}{host}:554/cam/realmonitor?channel={ch}&subtype=1",
                  "snapshot": "http://{host}/cgi-bin/snapshot.cgi?channel={ch}",
                  "note": "Dahua / Imou / Amcrest / Lorex cameras and NVRs."},
    "axis":      {"main": "rtsp://{auth}{host}/axis-media/media.amp",
                  "snapshot": "http://{host}/axis-cgi/jpg/image.cgi", "note": "Axis cameras."},
    "foscam":    {"main": "rtsp://{auth}{host}:88/videoMain", "sub": "rtsp://{auth}{host}:88/videoSub",
                  "note": "Foscam (port 88)."},
    "unifi":     {"main": "rtsps://{host}:7441/{path}",
                  "note": "UniFi Protect: copy the RTSPS link from Protect → camera → Settings → Advanced, "
                          "or give its last part with --path."},
}
BRANDS["amcrest"] = BRANDS["imou"] = BRANDS["lorex"] = BRANDS["dahua"]
BRANDS["hilook"] = BRANDS["annke"] = BRANDS["hikvision"]


def brand_url(brand: str, host: str, user: str = "", password: str = "", channel: int = 1,
              stream: str = "main", path: str = "", kind: str = "rtsp") -> str:
    """The stream (or snapshot) address of a camera brand. User and password are URL-encoded."""
    b = BRANDS.get(brand.lower())
    if b is None:
        raise SystemExit(f"Unknown brand '{brand}'. Known: {', '.join(sorted(BRANDS))}. "
                         "For others use --cctv with the RTSP address from the camera's manual.")
    tpl = b.get("snapshot") if kind == "snapshot" else (b.get(stream) or b["main"])
    if not tpl:
        raise SystemExit(f"{brand} has no snapshot address here; use the stream instead.")
    auth = f"{quote(user, safe='')}:{quote(password, safe='')}@" if user and kind != "snapshot" else ""
    return tpl.format(auth=auth, host=host, ch=channel, path=path)


# ---------------------------------------------------------------- sources
def is_stream(device: str) -> bool:
    return "://" in device


def safe_name(device: str) -> str:
    """The device for messages: hides user:password of a camera URL (never print camera passwords)."""
    if "@" in device and "://" in device:
        scheme, rest = device.split("://", 1)
        return f"{scheme}://***@{rest.rsplit('@', 1)[1]}"
    return re.sub(r"(password|pwd|pass)=[^&]*", r"\1=***", device, flags=re.IGNORECASE)


class Source:
    """One camera: a webcam index, an RTSP/HTTP video stream, or an HTTP JPEG snapshot address."""

    def __init__(self, device: str, snapshot: bool = False, user: str = "", password: str = ""):
        self.device, self.snapshot = device, snapshot
        self.user, self.password = user, password
        self.cap = None
        self.auth = None

    @property
    def name(self) -> str:
        return safe_name(self.device)

    def open(self) -> bool:
        if self.snapshot:
            return self.read() is not None
        stream = is_stream(self.device)
        cap = cv2.VideoCapture(self.device if stream else int(self.device))
        if not cap.isOpened():
            cap.release()
            return False
        if stream:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)          # keep only the newest frame
        else:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        for _ in range(5):                               # let auto-exposure settle
            cap.read()
        self.cap = cap
        return True

    def read(self):
        if self.snapshot:
            return self._snapshot()
        if self.cap is None:
            return None
        # A stream keeps sending while we sleep, so many frames are queued: skip them to get "now".
        for _ in range(30 if is_stream(self.device) else 3):
            self.cap.grab()
        ok, frame = self.cap.read()
        return frame if ok else None

    def _snapshot(self):
        import numpy as np
        from requests.auth import HTTPBasicAuth, HTTPDigestAuth
        url, auths = self.device, []
        if self.auth is not None:
            auths = [self.auth]
        elif self.user:
            auths = [HTTPDigestAuth(self.user, self.password), HTTPBasicAuth(self.user, self.password)]
        else:
            auths = [None]
        for auth in auths:
            try:
                r = requests.get(url, auth=auth, timeout=15)
            except requests.RequestException:
                return None
            if r.status_code == 401:
                continue
            if not r.ok:
                return None
            img = cv2.imdecode(np.frombuffer(r.content, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                self.auth = auth                         # remember what worked
            return img
        return None

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None


def source_from(cfg: dict) -> Source:
    """A Source from command-line options or one entry of cameras.yaml."""
    user, password = cfg.get("user") or "", cfg.get("password") or ""
    if cfg.get("snapshot"):
        return Source(str(cfg["snapshot"]), snapshot=True, user=user, password=password)
    if cfg.get("brand"):
        if not cfg.get("host"):
            raise SystemExit(f"--brand {cfg['brand']} needs --host (the camera's IP address).")
        kind = "snapshot" if cfg.get("use_snapshot") else "rtsp"
        url = brand_url(cfg["brand"], cfg["host"], user, password, int(cfg.get("channel") or 1),
                        "sub" if cfg.get("substream") else "main", cfg.get("path") or "", kind)
        return Source(url, snapshot=kind == "snapshot", user=user, password=password)
    dev = str(cfg.get("source") or cfg.get("cctv") or cfg.get("device") or "0")
    return Source(dev)


# ---------------------------------------------------------------- sending
class ChangeGate:
    """--on-change: send only when the picture changed (something was moved), or at least every
    `max_interval` seconds. Saves Gemini cost for a CCTV camera that runs all day."""

    def __init__(self, threshold: float, max_interval: float):
        self.threshold, self.max_interval = threshold, max_interval
        self.last = None
        self.last_sent = 0.0

    def should_send(self, frame) -> tuple[bool, float]:
        small = cv2.cvtColor(cv2.resize(frame, (96, 54), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        small = cv2.GaussianBlur(small, (5, 5), 0)
        diff = 255.0 if self.last is None else float(cv2.absdiff(small, self.last).mean())
        due = time.time() - self.last_sent >= self.max_interval
        if diff >= self.threshold or due:
            self.last, self.last_sent = small, time.time()
            return True, diff
        return False, diff


def send(frame, server: str, token: str, interval_s: float, label: str = "") -> None:
    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        print("JPEG encoding failed", file=sys.stderr)
        return
    t0 = time.perf_counter()
    r = requests.post(
        f"{server.rstrip('/')}/api/frames",
        headers={"X-Camera-Token": token},
        files={"file": ("frame.jpg", jpg.tobytes(), "image/jpeg")},
        data={"captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "interval_s": str(int(interval_s))},
        timeout=60,
    )
    if r.status_code == 503:
        print(f"[{datetime.now(timezone.utc).astimezone():%H:%M:%S}] {label}server AI detection unavailable ({r.json().get('detail', '')}); "
              "photo not saved, will try again", file=sys.stderr)
        return
    r.raise_for_status()
    res = r.json()
    found = ", ".join(
        f"{d.get('appearance') or d['object']} {d['location']} {round(d['confidence'] * 100)}%"
        f"{'' if d['confirmed'] else ' (unconfirmed)'}" for d in res["detections"]) or "nothing"
    print(f"[{datetime.now(timezone.utc).astimezone():%H:%M:%S}] {label}frame {res['frame_id']}: {found} "
          f"(server {res['processing_ms']} ms, round-trip {round((time.perf_counter() - t0) * 1000)} ms)")


def run_camera(src: Source, server: str, token: str, interval: float, once: bool = False,
               gate: ChangeGate | None = None, label: str = "", stop: threading.Event | None = None) -> None:
    """Send a photo every `interval` seconds; reconnect a dropped stream; back off when the server is down."""
    stop = stop or threading.Event()
    if not src.open():
        hint = ("Check the address, user/password, and that this computer can reach the camera "
                "(try --test)." if is_stream(src.device) or src.snapshot else "Try --device 1, or check permissions.")
        print(f"{label}Could not open camera '{src.name}'. {hint} Retrying every 10 s.", file=sys.stderr)
    # the server uses the interval to decide how old the "current view" may be; with --on-change the
    # longest gap between photos is max_interval (an unchanged picture is still the current view)
    reported = gate.max_interval if gate else interval
    print(f"{label}Sending {'when the picture changes, at least every ' + str(int(reported)) + ' s' if gate else 'a photo every ' + str(int(interval)) + ' s'} "
          f"from {src.name} to {server}.")
    backoff = interval
    try:
        while not stop.is_set():
            frame = src.read()
            if frame is None:
                print(f"{label}Camera read failed; reconnecting…", file=sys.stderr)
                src.close()
                if stop.wait(2) or (not src.open() and stop.wait(10)):
                    break
                continue
            try:
                go, diff = gate.should_send(frame) if gate else (True, 0.0)
                if go:
                    send(frame, server, token, reported, label)
                elif gate:
                    print(f"[{datetime.now(timezone.utc).astimezone():%H:%M:%S}] {label}no change (diff {diff:.1f}); not sent")
                backoff = interval
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code == 401:
                    print(f"{label}The server doesn't know this camera token (removed?). Stopping this camera.",
                          file=sys.stderr)
                    break
                backoff = min(backoff * 2, 300)
                print(f"{label}Server error ({e}); retrying in {backoff:.0f}s", file=sys.stderr)
            except requests.RequestException as e:
                backoff = min(backoff * 2, 300)
                print(f"{label}Server unreachable ({e}); retrying in {backoff:.0f}s", file=sys.stderr)
            if once:
                break
            stop.wait(backoff)
    finally:
        src.close()


# ---------------------------------------------------------------- pan / tilt (ONVIF PTZ)
# A pan/tilt camera (Tapo C200/C210/C211/C220/C225/C500 …) can be turned from this computer through ONVIF
# (Tapo: port 2020, the same Camera Account as the video). Firmware differs in which move commands it accepts,
# so RelativeMove, then AbsoluteMove, then ContinuousMove (+ Stop) are tried and the first that works is kept.
SOAP_NS = {
    "s": "http://www.w3.org/2003/05/soap-envelope",
    "tds": "http://www.onvif.org/ver10/device/wsdl",
    "trt": "http://www.onvif.org/ver10/media/wsdl",
    "tptz": "http://www.onvif.org/ver20/ptz/wsdl",
    "tt": "http://www.onvif.org/ver10/schema",
}
WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"


class PtzError(Exception):
    pass


class OnvifPtz:
    """Minimal ONVIF client: just enough to pan a camera left and right (no extra packages needed)."""

    def __init__(self, host: str, user: str, password: str, port: int = 2020, timeout: float = 8.0):
        self.device_url = f"http://{host}:{port}/onvif/device_service"
        self.user, self.password, self.timeout = user, password, timeout
        self.ptz_url = self.media_url = self.device_url
        self.profile = ""
        self.method = ""                     # the move command this camera accepts
        self.offset = 0.0                    # where we are, in steps from where we started (relative/continuous)
        self.clock_skew = timedelta(0)       # camera clock minus ours, for the login timestamp

    # -- SOAP plumbing
    def _security(self) -> str:
        import base64
        import hashlib
        from xml.sax.saxutils import escape
        nonce = os.urandom(16)
        created = (datetime.now(timezone.utc) + self.clock_skew).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        digest = base64.b64encode(hashlib.sha1(nonce + created.encode() + self.password.encode()).digest()).decode()
        return (f'<Security s:mustUnderstand="1" xmlns="{WSSE}"><UsernameToken>'
                f"<Username>{escape(self.user)}</Username>"
                f'<Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">{digest}</Password>'
                f'<Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">'
                f"{base64.b64encode(nonce).decode()}</Nonce>"
                f'<Created xmlns="{WSU}">{created}</Created></UsernameToken></Security>')

    def call(self, url: str, body: str, auth: bool = True):
        import xml.etree.ElementTree as ET
        ns = " ".join(f'xmlns:{k}="{v}"' for k, v in SOAP_NS.items())
        env = (f'<?xml version="1.0" encoding="UTF-8"?><s:Envelope {ns}><s:Header>{self._security() if auth else ""}'
               f"</s:Header><s:Body>{body}</s:Body></s:Envelope>")
        try:
            r = requests.post(url, data=env.encode(), timeout=self.timeout,
                              headers={"Content-Type": "application/soap+xml; charset=utf-8"})
        except requests.RequestException as e:
            raise PtzError(f"camera not reachable on its ONVIF port ({type(e).__name__})") from None
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError:
            raise PtzError(f"unexpected answer from the camera (HTTP {r.status_code})") from None
        fault = next((e for e in root.iter() if e.tag.endswith("}Fault")), None)
        if fault is not None or r.status_code >= 400:
            reason = " ".join(t.text.strip() for t in (fault if fault is not None else root).iter()
                              if t.tag.endswith("}Text") and t.text) or f"HTTP {r.status_code}"
            raise PtzError(reason)
        return root

    @staticmethod
    def _find(root, name: str):
        return next((e for e in root.iter() if e.tag.split("}")[-1] == name), None)

    # -- set-up
    def connect(self) -> None:
        try:                                 # camera clock (no login needed): keeps the login timestamp valid
            root = self.call(self.device_url, "<tds:GetSystemDateAndTime/>", auth=False)
            utc = self._find(root, "UTCDateTime")
            if utc is not None:
                v = {e.tag.split("}")[-1]: int(e.text) for e in utc.iter() if e.text and e.text.strip().isdigit()}
                cam = datetime(v["Year"], v["Month"], v["Day"], v["Hour"], v["Minute"], v["Second"], tzinfo=timezone.utc)
                self.clock_skew = cam - datetime.now(timezone.utc)
        except (PtzError, KeyError, ValueError):
            pass
        root = self.call(self.device_url, "<tds:GetCapabilities><tds:Category>All</tds:Category></tds:GetCapabilities>")
        for part, attr in (("PTZ", "ptz_url"), ("Media", "media_url")):
            node = self._find(root, part)
            xaddr = self._find(node, "XAddr") if node is not None else None
            if xaddr is not None and xaddr.text:
                setattr(self, attr, xaddr.text.strip())
        if self._find(root, "PTZ") is None:
            raise PtzError("this camera doesn't offer pan/tilt over ONVIF")
        root = self.call(self.media_url, "<trt:GetProfiles/>")
        prof = next((e for e in root.iter() if e.tag.endswith("}Profiles")), None)
        if prof is None or not prof.get("token"):
            raise PtzError("no media profile found")
        self.profile = prof.get("token")

    # -- moving
    def _relative(self, dx: float) -> None:
        self.call(self.ptz_url, f"<tptz:RelativeMove><tptz:ProfileToken>{self.profile}</tptz:ProfileToken>"
                                f'<tptz:Translation><tt:PanTilt x="{dx:.3f}" y="0"/></tptz:Translation></tptz:RelativeMove>')

    def _absolute(self, x: float) -> None:
        self.call(self.ptz_url, f"<tptz:AbsoluteMove><tptz:ProfileToken>{self.profile}</tptz:ProfileToken>"
                                f'<tptz:Position><tt:PanTilt x="{max(-1.0, min(1.0, x)):.3f}" y="0"/></tptz:Position></tptz:AbsoluteMove>')

    def _continuous(self, dx: float) -> None:
        speed = 0.5 if dx > 0 else -0.5
        self.call(self.ptz_url, f"<tptz:ContinuousMove><tptz:ProfileToken>{self.profile}</tptz:ProfileToken>"
                                f'<tptz:Velocity><tt:PanTilt x="{speed}" y="0"/></tptz:Velocity></tptz:ContinuousMove>')
        time.sleep(min(4.0, abs(dx) * 4))     # step 0.25 -> turn for 1 s
        self.call(self.ptz_url, f"<tptz:Stop><tptz:ProfileToken>{self.profile}</tptz:ProfileToken>"
                                "<tptz:PanTilt>true</tptz:PanTilt><tptz:Zoom>false</tptz:Zoom></tptz:Stop>")

    def pan(self, dx: float) -> str:
        """Turn by dx (ONVIF units: about -1 … 1 across the whole range). Returns the method used."""
        tries = [self.method] if self.method else ["relative", "absolute", "continuous"]
        errors = []
        for m in tries:
            try:
                if m == "relative":
                    self._relative(dx)
                elif m == "absolute":
                    self._absolute(self.offset + dx)
                else:
                    self._continuous(dx)
                self.method, self.offset = m, self.offset + dx
                return m
            except PtzError as e:
                errors.append(f"{m}: {e}")
        raise PtzError("the camera refused every move command (" + "; ".join(errors) + ")")

    def home(self) -> None:
        """Back to where it started (on stop)."""
        if self.method and abs(self.offset) > 1e-6:
            try:
                self.pan(-self.offset)
            except PtzError:
                pass


def ptz_for(args) -> OnvifPtz:
    if not (args.host and args.user):
        sys.exit("Turning the camera needs --host, --user and --password (the camera account, as for the video).")
    return OnvifPtz(args.host, args.user, args.password, port=args.onvif_port)


def run_patrol(src: Source, ptz: OnvifPtz, server: str, token: str, interval: float, step: float,
               gap: float = 10.0, gate_args: tuple | None = None, stop: threading.Event | None = None) -> None:
    """Sweep left – centre – right. At each position: wait `interval` s for the camera to settle, take a photo,
    wait `gap` s, then turn. So the camera turns every interval + gap seconds (60 -> 70 s, 3600 -> 3610 s).
    The video is opened only for each photo (no stale or broken frames from a stream left idle).
    With --on-change every position has its own "did it change?" memory."""
    stop = stop or threading.Event()
    route = [("centre", 0.0), ("left", -step), ("centre", step), ("right", step), ("centre", -step)]
    gates = {name: ChangeGate(*gate_args) for name in ("left", "centre", "right")} if gate_args else {}
    reported = gate_args[1] if gate_args else interval + gap
    print(f"Sweeping left – centre – right: a photo at each position, then {gap:.0f} s later the camera turns "
          f"(about every {interval + gap:.0f} s). From {src.name} to {server}. Ctrl+C to stop.")
    senders: list[threading.Thread] = []
    i = 0
    try:
        while not stop.is_set():
            name, move = route[i] if i < len(route) else route[1 + (i - 1) % 4]
            if i > 0:                                        # turn, then let it settle for `interval` seconds
                try:
                    how = ptz.pan(move)
                    print(f"[{datetime.now(timezone.utc).astimezone():%H:%M:%S}] turned to the {name} ({how} move)")
                except PtzError as e:
                    print(f"Could not turn the camera: {e}. Staying here; trying again next time.", file=sys.stderr)
                if stop.wait(interval):
                    break
            frame = src.read() if src.open() else None
            src.close()
            if frame is None:
                print(f"[{name}] Camera read failed; will try at the next position.", file=sys.stderr)
            else:
                go, diff = gates[name].should_send(frame) if name in gates else (True, 0.0)
                if go:                                       # send in the background so the timing stays exact
                    t = threading.Thread(target=_send_quietly, args=(frame, server, token, reported, f"[{name}] "),
                                         daemon=True)
                    t.start()
                    senders.append(t)
                else:
                    print(f"[{datetime.now(timezone.utc).astimezone():%H:%M:%S}] [{name}] no change (diff {diff:.1f}); not sent")
            i += 1
            if stop.wait(gap):
                break
    finally:
        for t in senders:
            t.join(timeout=30)
        ptz.home()
        src.close()


def _send_quietly(frame, server, token, interval_s, label) -> None:
    try:
        send(frame, server, token, interval_s, label)
    except requests.RequestException as e:
        print(f"{label}Server unreachable or error ({e}); this photo was skipped.", file=sys.stderr)


def ptz_test(ptz: OnvifPtz, step: float) -> None:
    """--ptz-test: connect, turn a little left, come back, and say which move command the camera accepts."""
    try:
        ptz.connect()
        print(f"Connected to the camera's pan/tilt (profile {ptz.profile}). Turning left a little…")
        how = ptz.pan(-step)
        time.sleep(3)
        ptz.pan(step)
        print(f"OK: the camera turned left and back using '{how}' moves. You can use --patrol "
              f"(make the turn bigger or smaller with --ptz-step, now {step}).")
    except PtzError as e:
        sys.exit(f"Pan/tilt didn't work: {e}. Check the camera account (the same as for the video), that the "
                 f"camera can turn (pan/tilt model), and that ONVIF uses port {ptz.device_url.split(':')[2].split('/')[0]}.")


# ---------------------------------------------------------------- ONVIF discovery
PROBE = """<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
 xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
<e:Header><w:MessageID>uuid:{id}</w:MessageID><w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
<w:Action e:mustUnderstand="true">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header>
<e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></e:Body></e:Envelope>"""


def discover(timeout: float = 3.0) -> list[dict]:
    """ONVIF WS-Discovery: cameras on this network that answer (most CCTV/NVRs and many home cameras)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    sock.settimeout(0.5)
    sock.sendto(PROBE.format(id=uuid.uuid4()).encode(), ("239.255.255.250", 3702))
    found: dict[str, dict] = {}
    end = time.time() + timeout
    while time.time() < end:
        try:
            data, (ip, _) = sock.recvfrom(65535)
        except TimeoutError:
            continue
        text = data.decode("utf-8", "replace")
        xaddrs = re.findall(r"XAddrs>([^<]+)<", text)
        scopes = " ".join(re.findall(r"Scopes>([^<]+)<", text))
        name = re.search(r"onvif://www\.onvif\.org/name/(\S+)", scopes)
        hw = re.search(r"onvif://www\.onvif\.org/hardware/(\S+)", scopes)
        found[ip] = {"ip": ip, "name": (name.group(1) if name else "").replace("%20", " "),
                     "model": (hw.group(1) if hw else "").replace("%20", " "),
                     "onvif": xaddrs[0].split()[0] if xaddrs else ""}
    sock.close()
    return sorted(found.values(), key=lambda c: tuple(int(x) for x in c["ip"].split(".")))


def guess_brand(cam: dict) -> str | None:
    text = f"{cam['name']} {cam['model']}".lower()
    for b in ("hikvision", "hilook", "dahua", "amcrest", "imou", "tapo", "ezviz", "axis", "foscam"):
        if b in text:
            return b
    if re.search(r"\bc\d{3}\b|tp-?link", text):
        return "tapo"
    if re.search(r"\bds-\d", text):
        return "hikvision"
    if re.search(r"\bipc-", text):
        return "dahua"
    return None


# ---------------------------------------------------------------- several cameras
def load_cameras(path: str) -> tuple[str, list[dict]]:
    import yaml
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(os.path.expandvars(f.read())) or {}      # ${TAPO_PASSWORD} from the environment
    cams = raw.get("cameras") or []
    if not cams:
        raise SystemExit(f"{path}: no cameras listed")
    for i, c in enumerate(cams):
        if not c.get("camera_token"):
            raise SystemExit(f"{path}: camera {i + 1} ({c.get('name', '?')}) has no camera_token. "
                             "Register it first with --register.")
    return raw.get("server") or os.environ.get("WIIA_SERVER", ""), cams


def main() -> None:
    p = argparse.ArgumentParser(description="Where-Is-It AI camera client (webcam, CCTV, home IP camera)")
    p.add_argument("--server", default=os.environ.get("WIIA_SERVER", "http://localhost:8000"))
    p.add_argument("--camera-token", default=os.environ.get("WIIA_CAMERA_TOKEN", ""),
                   help="this camera's secret token (from --register or the camera page)")
    p.add_argument("--register", metavar="ROOM_NAME", help="set this camera up as a new room")
    p.add_argument("--invite", default=os.environ.get("WIIA_INVITE_CODE", ""), help="invite code for --register")
    p.add_argument("--pin", default=os.environ.get("WIIA_PIN", ""), help="4-6 digit PIN for --register")
    src = p.add_argument_group("camera")
    src.add_argument("--device", default=os.environ.get("WIIA_CAMERA", "0"), help="webcam index or stream URL")
    src.add_argument("--cctv", default=os.environ.get("WIIA_CCTV", ""), metavar="URL",
                     help="CCTV / IP camera stream, e.g. rtsp://user:pass@192.168.0.20:554/stream1")
    src.add_argument("--snapshot", default="", metavar="URL", help="the camera's JPEG snapshot address (HTTP)")
    src.add_argument("--brand", default="", help=f"camera brand: {', '.join(sorted(BRANDS))}")
    src.add_argument("--host", default="", help="camera IP address, for --brand")
    src.add_argument("--user", default=os.environ.get("WIIA_CAM_USER", ""), help="camera user name")
    src.add_argument("--password", default=os.environ.get("WIIA_CAM_PASSWORD", ""),
                     help="camera password (or set WIIA_CAM_PASSWORD)")
    src.add_argument("--channel", type=int, default=1, help="NVR / DVR channel (camera number)")
    src.add_argument("--substream", action="store_true", help="use the low-resolution stream (slow networks)")
    src.add_argument("--use-snapshot", action="store_true", help="with --brand: use its JPEG snapshot address")
    src.add_argument("--path", default="", help="with --brand unifi: the last part of the RTSPS link")
    pt = p.add_argument_group("turning the camera (pan/tilt models, e.g. Tapo C200/C210)")
    pt.add_argument("--patrol", action="store_true",
                    help="sweep left - centre - right: a photo at each position, then the camera turns "
                         "--move-gap s later (it turns every --interval + --move-gap s)")
    pt.add_argument("--ptz-step", type=float, default=0.25, help="how far each turn goes (ONVIF units, default 0.25)")
    pt.add_argument("--move-gap", type=float, default=10.0, help="seconds between a photo and the next turn (default 10)")
    pt.add_argument("--onvif-port", type=int, default=2020, help="the camera's ONVIF port (Tapo: 2020)")
    pt.add_argument("--ptz-test", action="store_true", help="turn the camera a little left and back, then exit")
    p.add_argument("--cameras", metavar="YAML", help="run several cameras from a file (see cameras.example.yaml)")
    p.add_argument("--interval", type=float, default=float(os.environ.get("WIIA_INTERVAL", 10)))
    p.add_argument("--on-change", action="store_true",
                   help="send only when the picture changed (or at least every --max-interval seconds)")
    p.add_argument("--change-threshold", type=float, default=6.0, help="how much change counts (0-255, default 6)")
    p.add_argument("--max-interval", type=float, default=3600, help="with --on-change: send at least this often")
    p.add_argument("--image", help="send this image file instead of using a camera")
    p.add_argument("--once", action="store_true", help="send one frame and exit")
    p.add_argument("--test", action="store_true", help="grab one photo to test_frame.jpg; send nothing")
    p.add_argument("--discover", action="store_true", help="list ONVIF cameras on this network")
    p.add_argument("--brands", action="store_true", help="list camera brands and their notes")
    p.add_argument("--camera-id", default="cam1", help=argparse.SUPPRESS)       # old option, no longer needed
    args = p.parse_args()

    if args.brands:
        for name, b in sorted(BRANDS.items()):
            print(f"{name:10} {b['note']}")
        return

    if args.discover:
        cams = discover()
        if not cams:
            print("No ONVIF cameras answered. Check that ONVIF is on in the camera/NVR settings and that this "
                  "computer is on the same network. Many home cameras (Tapo, EZVIZ) still work with --brand.")
        for c in cams:
            b = guess_brand(c)
            print(f"{c['ip']:15} {c['name'] or '?':24} {c['model'] or '':20} "
                  + (f"→ try: --brand {b} --host {c['ip']} --user … --password … --test" if b else
                     f"→ try: --cctv rtsp://user:pass@{c['ip']}:554/… --test"))
        return

    if args.register:
        r = requests.post(f"{args.server.rstrip('/')}/api/devices/register",
                          json={"name": args.register, "invite_code": args.invite,
                                **({"pin": args.pin} if args.pin else {})}, timeout=30)
        if not r.ok:
            sys.exit(f"Set-up failed: {r.json().get('detail', r.status_code)}")
        j = r.json()
        print(f"Camera '{j['device']['name']}' set up (ID {j['device']['id']})."
              + ("" if args.pin else " No PIN yet: add --pin 1234 to --register, or set it on the camera page."))
        print(f"  Camera token (keep secret, use with --camera-token): {j['camera_token']}")
        print(f"  Room link (open on your phone to ask questions):      {args.server.rstrip('/')}/#room={j['room_key']}")
        return

    if args.cameras:
        server, cams = load_cameras(args.cameras)
        server = server or args.server
        stop = threading.Event()
        threads = []
        for c in cams:
            gate = ChangeGate(float(c.get("change_threshold", 6.0)), float(c.get("max_interval", 3600))) \
                if c.get("on_change") else None
            t = threading.Thread(target=run_camera, daemon=True, kwargs={
                "src": source_from(c), "server": server, "token": c["camera_token"],
                "interval": float(c.get("interval", 900)), "gate": gate,
                "label": f"[{c.get('name', 'camera')}] ", "stop": stop})
            t.start()
            threads.append(t)
        print(f"{len(threads)} camera(s) running. Ctrl+C to stop.")
        try:
            while any(t.is_alive() for t in threads):
                time.sleep(1)
        except KeyboardInterrupt:
            stop.set()
        return

    cfg = {"snapshot": args.snapshot, "brand": args.brand, "host": args.host, "user": args.user,
           "password": args.password, "channel": args.channel, "substream": args.substream,
           "use_snapshot": args.use_snapshot, "path": args.path, "source": args.cctv or args.device}
    source = source_from(cfg)

    if args.ptz_test:
        ptz_test(ptz_for(args), args.ptz_step)
        return

    if args.test:
        ok = source.open()
        frame = source.read() if ok else None
        source.close()
        if frame is None:
            sys.exit(f"Could not get a photo from {source.name}. Check the address, user/password and network "
                     + (f"({BRANDS[args.brand.lower()]['note']})" if args.brand.lower() in BRANDS else ""))
        cv2.imwrite("test_frame.jpg", frame)
        h, w = frame.shape[:2]
        print(f"OK: {source.name} gave a {w}x{h} photo, saved to test_frame.jpg. Nothing was sent.")
        return

    if not args.camera_token:
        sys.exit("Give --camera-token (or set WIIA_CAMERA_TOKEN). First time? Use --register.")

    if args.image:
        frame = cv2.imread(args.image)
        if frame is None:
            sys.exit(f"Cannot read {args.image}")
        send(frame, args.server, args.camera_token, args.interval)
        return

    if args.patrol:
        ptz = ptz_for(args)
        try:
            ptz.connect()
        except PtzError as e:
            sys.exit(f"Can't turn this camera: {e}. Try --ptz-test, or run without --patrol.")
        try:
            run_patrol(source, ptz, args.server, args.camera_token, max(5.0, args.interval), args.ptz_step,
                       max(0.0, args.move_gap),
                       (args.change_threshold, args.max_interval) if args.on_change else None)
        except KeyboardInterrupt:
            print("Stopped. The camera was turned back to where it started.")
        return

    gate = ChangeGate(args.change_threshold, args.max_interval) if args.on_change else None
    try:
        run_camera(source, args.server, args.camera_token, args.interval, once=args.once, gate=gate)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
