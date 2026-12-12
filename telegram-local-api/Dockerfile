# Build Telegram's official Local Bot API server from source.
# The same container runs a small private file gateway that can read the
# absolute file paths returned by getFile in --local mode.
FROM python:3.12-slim AS telegram-api-build

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git cmake make g++ gperf libssl-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --recursive --depth 1 https://github.com/tdlib/telegram-bot-api.git /src/telegram-bot-api \
    && cmake -S /src/telegram-bot-api -B /src/telegram-bot-api/build \
       -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr/local \
    && cmake --build /src/telegram-bot-api/build --target install -j2

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    BOT_API_DATA_DIR=/var/lib/telegram-bot-api \
    BOT_API_HTTP_PORT=8081 \
    PORT=10000

RUN apt-get update && apt-get install -y --no-install-recommends \
    bash ca-certificates libssl3 zlib1g libstdc++6 libgcc-s1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=telegram-api-build /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api
RUN pip install --no-cache-dir requests==2.32.5

COPY gateway.py /app/gateway.py
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh && mkdir -p /var/lib/telegram-bot-api
WORKDIR /app
EXPOSE 8081 10000
ENTRYPOINT ["/app/start.sh"]
