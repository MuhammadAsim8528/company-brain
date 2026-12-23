FROM python:3.12-slim

WORKDIR /app

ENV HOST=0.0.0.0 \
    PORT=7860 \
    HERMES_SKILLS_DIR=/app/exported-skills \
    PYTHONUNBUFFERED=1

COPY backend ./backend
COPY frontend ./frontend
COPY inbox ./inbox

RUN mkdir -p /app/data /app/exported-skills /app/inbox/processed

EXPOSE 7860

CMD ["python", "backend/server.py"]
