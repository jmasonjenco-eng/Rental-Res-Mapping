FROM python:3.13-slim

WORKDIR /app

COPY . .

RUN useradd --create-home appuser && chown -R appuser:appuser /app

USER appuser

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8000

EXPOSE 8000

CMD ["python", "server.py"]