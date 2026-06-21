# Use python-slim for a smaller, secure container footprint
FROM python:3.11-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080

WORKDIR /app

# Install system dependencies if any are needed (none for our simple SQLite setup)
# Install python packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend and frontend codebase
COPY backend/ ./backend/
COPY frontend/ ./frontend/

# Expose port 8080 (Cloud Run default)
EXPOSE 8080

# Start FastAPI application using uvicorn
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8080"]
