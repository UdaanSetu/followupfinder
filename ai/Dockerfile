FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FOLLOWUPFINDER_DEVICE=cpu \
    FOLLOWUPFINDER_BASE_MODEL_PATH=/models/Qwen3-0.6B \
    FOLLOWUPFINDER_ADAPTER_PATH=/models/lora-round3

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --shell /sbin/nologin --create-home appuser

WORKDIR /app

COPY requirements.txt /app/ai/requirements.txt
COPY service-requirements.txt /app/ai/service-requirements.txt

RUN pip install --no-cache-dir --default-timeout=1000 --extra-index-url https://download.pytorch.org/whl/cpu \
    -r /app/ai/requirements.txt \
    -r /app/ai/service-requirements.txt

COPY --chown=10001:10001 inference /app/ai/inference
COPY --chown=10001:10001 service.py /app/ai/service.py

USER 10001

EXPOSE 8000

CMD ["uvicorn", "ai.service:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
