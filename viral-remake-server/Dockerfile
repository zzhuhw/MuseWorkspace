# Viral Remake render server. Railway builds this and sets PORT.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOST=0.0.0.0

# ffmpeg: render/mux. fonts-noto-cjk: installs NotoSansCJK-*.ttc and
# NotoSerifCJK-*.ttc under /usr/share/fonts/opentype/noto/, the exact
# paths pipeline/viral_remake.py hardcodes.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-noto-cjk ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY pipeline/ pipeline/
COPY ui/ ui/
COPY data/ data/
COPY server.py .

RUN mkdir -p output && useradd --create-home app && chown -R app:app /app
USER app

# Railway injects PORT and routes to it; EXPOSE is documentation only.
EXPOSE 8765
CMD ["python", "server.py"]
