"""Camera client for CCTV / home IP cameras: addresses, hidden passwords, change detection, cameras.yaml."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "capture"))
import camera_client as cc


def test_brand_addresses():
    assert cc.brand_url("tapo", "192.168.0.31", "u", "p") == "rtsp://u:p@192.168.0.31:554/stream1"
    assert cc.brand_url("hikvision", "10.0.0.2", "admin", "x", channel=3, stream="sub") == \
        "rtsp://admin:x@10.0.0.2:554/Streaming/Channels/302"
    assert cc.brand_url("imou", "10.0.0.3", "admin", "x") == \
        "rtsp://admin:x@10.0.0.3:554/cam/realmonitor?channel=1&subtype=0"
    # special characters in a password are encoded; snapshot addresses carry no password
    assert "p%40ss%3Aw%2Frd@" in cc.brand_url("hikvision", "h", "admin", "p@ss:w/rd")
    assert "@" not in cc.brand_url("dahua", "h", "admin", "secret", kind="snapshot")


def test_passwords_never_printed():
    assert cc.safe_name("rtsp://admin:secret@192.168.0.20:554/stream1") == "rtsp://***@192.168.0.20:554/stream1"
    assert "secret" not in cc.safe_name("http://cam/snap.cgi?user=a&password=secret")
    assert "secret" not in cc.source_from({"brand": "tapo", "host": "1.2.3.4", "user": "u", "password": "secret"}).name


def test_send_only_on_change():
    gate = cc.ChangeGate(threshold=6, max_interval=3600)
    still = np.zeros((360, 640, 3), np.uint8)
    assert gate.should_send(still)[0] is True                     # first photo
    assert gate.should_send(still)[0] is False                    # nothing changed
    moved = still.copy()
    moved[100:250, 200:400] = 220                                 # something was put down
    assert gate.should_send(moved)[0] is True
    gate.last_sent -= 4000                                        # an hour passed
    assert gate.should_send(moved)[0] is True


def test_cameras_file(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPO_PASSWORD", "from-env")
    f = tmp_path / "cameras.yaml"
    f.write_text("server: https://x.example\ncameras:\n  - name: Bedroom\n    camera_token: cam_1\n"
                 "    brand: tapo\n    host: 192.168.0.31\n    user: u\n    password: ${TAPO_PASSWORD}\n")
    server, cams = cc.load_cameras(str(f))
    assert server == "https://x.example" and cams[0]["password"] == "from-env"
    assert cc.source_from(cams[0]).device == "rtsp://u:from-env@192.168.0.31:554/stream1"


def test_guess_brand_from_onvif_name():
    assert cc.guess_brand({"name": "Tapo C210", "model": "C210"}) == "tapo"
    assert cc.guess_brand({"name": "", "model": "DS-2CD2143G2"}) == "hikvision"
