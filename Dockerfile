# syntax=docker/dockerfile:1
# Offloads the browser/OS dependency build time
FROM mcr.microsoft.com/playwright/python:v1.44.0-jammy

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Use BuildKit cache mounts for pip and combine with Chrome fetch
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt && \
    yes | plotly_get_chrome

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
