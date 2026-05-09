FROM ghcr.io/m00grin/ph-intercept:latest
USER root
RUN pip install --no-cache-dir fastapi
USER app
WORKDIR /app
COPY core/ core/
COPY app.py .
COPY templates/ templates/
