# Use Python 3.11 slim image as base
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies required for Playwright and Chrome
RUN apt-get update && apt-get install -y \
    wget \
    gnupg \
    ca-certificates \
    fonts-liberation \
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libatspi2.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgbm1 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libwayland-client0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxkbcommon0 \
    libxrandr2 \
    xdg-utils \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better layer caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Marketwake: install only Chromium, and install it BEFORE copying the code.
# LibreCrawl's JavaScript rendering uses Chromium (the jsBrowser setting defaults to it).
# Firefox and WebKit added about 600 MB of browsers plus their system packages.
# Because the browser install used to come after "COPY . .", every code change
# reinstalled all three browsers, so each redeploy left about 2 GB of build cache
# and a new ~1.3 GB layer on the shared server. Now those layers are reused from
# cache and a code-only deploy rebuilds only the small layers below.
RUN playwright install-deps chromium

# Create a non-root user to run the application
RUN groupadd -r librecrawl && useradd -r -g librecrawl -u 1000 librecrawl \
    && mkdir -p /home/librecrawl && chown -R librecrawl:librecrawl /home/librecrawl

# Install Chromium as the non-root user (installs to /home/librecrawl/.cache/ms-playwright)
USER librecrawl
RUN playwright install chromium
USER root

# Copy application code
COPY --chown=librecrawl:librecrawl . .

# Create directory for user database if it doesn't exist
RUN mkdir -p /app/data && chown -R librecrawl:librecrawl /app/data

# Change ownership of the entire app directory
RUN chown -R librecrawl:librecrawl /app

# Switch to non-root user
USER librecrawl

# Expose Flask port
EXPOSE 5000

# Set environment variables
ENV FLASK_APP=main.py
ENV PYTHONUNBUFFERED=1

# Run the application
# The command is handled by docker-compose.yml
CMD ["python", "main.py"]
