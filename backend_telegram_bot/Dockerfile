FROM python:3.11-slim

# Base dependencies for Chrome/Xvfb and utilities
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    gnupg \
    unzip \
    curl \
    ca-certificates \
    xvfb \
    x11vnc \
    fluxbox \
    fonts-dejavu-core \
    fonts-dejavu-extra \
    fontconfig \
    libglib2.0-0 \
    libnss3 \
    libfontconfig1 \
    libasound2 \
    libxtst6 \
    libgtk-3-0 \
    libx11-xcb1 \
    libxcomposite1 \
    libxcursor1 \
    libxdamage1 \
    libxi6 \
    libxrandr2 \
    libxcb-dri3-0 \
    libdrm2 \
    libgbm1 \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Install Google Chrome with signed-by keyring (no apt-key)
RUN mkdir -p /usr/share/keyrings \
    && curl -fsSL https://dl.google.com/linux/linux_signing_key.pub | gpg --dearmor -o /usr/share/keyrings/google-linux.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-linux.gpg] http://dl.google.com/linux/chrome/deb/ stable main" > /etc/apt/sources.list.d/google-chrome.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends google-chrome-stable \
    && rm -rf /var/lib/apt/lists/*

# Workdir
WORKDIR /app

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code
COPY . .

# Create needed dirs
RUN mkdir -p /app/wb_sessions /app/chrome_cache /app/users

# Создаем VNC пароль (можно поменять "MyStrongPassword123")
RUN mkdir -p /root/.vnc \
    && x11vnc -storepasswd "MyStrongPassword123" /root/.vnc/passwd

# Start script
RUN echo '#!/bin/bash\n\
# Запускаем Xvfb\n\
Xvfb :99 -screen 0 1024x768x24 &\n\
export DISPLAY=:99\n\
sleep 2\n\
# Запускаем fluxbox\n\
fluxbox &\n\
# Запускаем x11vnc с паролем\n\
x11vnc -display :99 -rfbauth /root/.vnc/passwd -forever -shared -rfbport 5900 &\n\
# Запускаем приложение\n\
python main.py' > /app/start.sh

RUN chmod +x /app/start.sh

# Headless defaults (DISPLAY is set by start.sh)
ENV CHROME_BIN=/usr/bin/google-chrome
ENV CHROME_PATH=/usr/bin/google-chrome
ENV CHROME_OPTIONS="--no-sandbox --disable-dev-shm-usage --disable-gpu --disable-web-security --disable-features=VizDisplayCompositor"

# DB env defaults
ENV DB_HOST=postgres
ENV DB_PORT=5432
ENV DB_NAME=bot_db
ENV DB_USER=bot_user
ENV DB_PASSWORD=bot_password

# Открываем VNC порт
EXPOSE 5900
EXPOSE 8000

CMD ["/app/start.sh"]
