FROM python:3.12-slim

WORKDIR /app

ENV HOST=0.0.0.0 \
    PORT=8765 \
    COMPANY_BRAIN_SKILLS_DIR=/app/exported-skills \
    PYTHONUNBUFFERED=1

COPY backend ./backend
COPY company_brain ./company_brain
COPY frontend ./frontend
COPY inbox ./inbox

RUN mkdir -p /app/data /app/exported-skills /app/inbox/processed

EXPOSE 8765

CMD ["python", "backend/server.py"]

