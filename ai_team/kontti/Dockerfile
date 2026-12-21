# Disposable test environment for AI-written code. Built once with network access;
# containers then run with --network none, a read-only root and an unprivileged user.
FROM python:3.13-slim
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt
COPY sitecustomize.py /usr/local/lib/python3.13/site-packages/sitecustomize.py
USER 65534:65534
WORKDIR /tmp
