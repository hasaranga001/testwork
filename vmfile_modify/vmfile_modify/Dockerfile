FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
# Make sure the app file is readable whatever its permissions were on the host
RUN chmod 644 /app/app.py

# Run as a non-root user
RUN useradd --create-home appuser
USER appuser

EXPOSE 5000

# One worker on purpose: uploaded CSVs are held in memory, so all requests
# must reach the same process. Threads handle concurrent requests.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "app:app"]
