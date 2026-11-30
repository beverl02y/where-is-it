# Camera bridge: runs camera_client.py next to your CCTV / home cameras (mini-PC, Raspberry Pi 4/5, NAS)
# and sends photos to the Where-Is-It AI server. Build and run with:  docker compose --profile cameras up -d
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN pip install "opencv-python-headless>=4.9" "requests>=2.31" "pyyaml>=6.0"
WORKDIR /bridge
COPY camera_client.py .
CMD ["python", "camera_client.py", "--cameras", "/bridge/cameras.yaml"]
