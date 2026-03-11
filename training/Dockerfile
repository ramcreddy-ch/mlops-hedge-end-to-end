# CPU Training Image
FROM python:3.10-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.10-slim

RUN groupadd -r mlops && useradd -r -g mlops -d /app mlops

COPY --from=builder /usr/local/lib/python3.10/site-packages /usr/local/lib/python3.10/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

USER mlops
WORKDIR /app

COPY --chown=mlops:mlops src/ /app/src/
COPY --chown=mlops:mlops configs/ /app/configs/

ENTRYPOINT ["python"]
CMD ["src/train_pytorch.py", "--config", "configs/hyperparams.yaml"]
