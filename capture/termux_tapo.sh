#!/data/data/com.termux/files/usr/bin/bash
# Where-Is-It AI: an old Android phone reads a Tapo (or any RTSP) camera at home and sends a photo
# to the server every few minutes. Runs in Termux (F-Droid). Setup: see the deploy guide, Step 9.
#
#   pkg install ffmpeg curl
#   bash termux_tapo.sh
#
# Fill in the five lines below. The camera password stays on this phone; only photos are sent.

SERVER="https://34-64-1-2.sslip.io"        # your server's HTTPS address (no / at the end)
TOKEN="cam_PASTE_THE_CAMERA_TOKEN_HERE"     # the Tapo room's camera token (from --register)
CAMERA="rtsp://CAM_USER:CAM_PASSWORD@192.168.0.31:554/stream1"   # Tapo camera account + its home IP
INTERVAL=300                                # seconds between photos (300 = every 5 minutes)
PHOTO="$HOME/wiia_snap.jpg"

command -v ffmpeg >/dev/null && command -v curl >/dev/null || { echo "Run first: pkg install ffmpeg curl"; exit 1; }
case "$TOKEN" in cam_PASTE*) echo "Edit this file first: put in SERVER, TOKEN and CAMERA."; exit 1;; esac
command -v termux-wake-lock >/dev/null && termux-wake-lock    # keep running with the screen off

safe_camera() { echo "$CAMERA" | sed -E 's#//[^@/]*@#//***@#'; }   # never print the camera password
echo "Sending a photo every ${INTERVAL}s from $(safe_camera) to $SERVER. Ctrl+C to stop."

wait_s=$INTERVAL
while true; do
  rm -f "$PHOTO"
  if timeout 40 ffmpeg -nostdin -loglevel error -rtsp_transport tcp -i "$CAMERA" \
       -frames:v 1 -q:v 3 -y "$PHOTO" && [ -s "$PHOTO" ]; then
    reply=$(curl -s -m 90 -w ' HTTP %{http_code}' -H "X-Camera-Token: $TOKEN" \
              -F "file=@$PHOTO;type=image/jpeg" -F "interval_s=$INTERVAL" "$SERVER/api/frames")
    code=${reply##* }
    case "$code" in
      200) found=$(echo "$reply" | grep -o '"object":"[^"]*"' | cut -d'"' -f4 | sort -u | tr '\n' ' ')
           echo "[$(date +%H:%M:%S)] sent: ${found:-nothing found}"
           wait_s=$INTERVAL ;;
      401) echo "[$(date +%H:%M:%S)] the server doesn't know this camera token (room removed?). Stopping."; exit 1 ;;
      503) echo "[$(date +%H:%M:%S)] server AI is busy or unavailable; photo not saved, trying again next time"
           wait_s=$INTERVAL ;;
      *)   wait_s=$(( wait_s * 2 > 1800 ? 1800 : wait_s * 2 ))
           echo "[$(date +%H:%M:%S)] can't reach the server (HTTP $code); retrying in ${wait_s}s" ;;
    esac
  else
    echo "[$(date +%H:%M:%S)] can't read the camera ($(safe_camera)). Same Wi-Fi? Camera account right? Retrying in 30s"
    sleep 30
    continue
  fi
  rm -f "$PHOTO"                              # photos are not kept on the phone
  sleep "$wait_s"
done
