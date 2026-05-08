FROM ghcr.io/m00grin/ph-intercept:latest
WORKDIR /app
COPY core/ core/
COPY app.py .
COPY templates/ templates/
