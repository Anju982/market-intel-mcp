# Use a slim Python image for minimal overhead
FROM python:3.10-slim

# Set working directory
WORKDIR /app

# Install system dependencies for Chromium and headless rendering
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libnss3 \
    libatk-bridge2.0-0 \
    libcups2 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libxkbcommon0 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    libpangocairo-1.0-0 \
    libxshmfence1 \
    libx11-xcb1 \
    xvfb \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download and install a compatible Chrome binary for Kaleido
RUN yes | plotly_get_chrome

# Copy the application code
COPY . .

# Create data directory for persistence
RUN mkdir -p /app/data && chmod 777 /app/data

# Ensure the start script is executable
RUN chmod +x start.sh

# Expose FastAPI port
EXPOSE 8000

# Set environment variables
ENV PYTHONUNBUFFERED=1

# Run the start script
CMD ["./start.sh"]
