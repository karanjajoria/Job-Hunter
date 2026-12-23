# Option B deployment: LaTeX PDF compiler + browser worker on the server.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PORT=10000 PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN apt-get update && apt-get install -y --no-install-recommends \
      texlive-latex-base texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended \
      fonts-liberation ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-server.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-server.txt \
    && playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*
COPY . .
CMD gunicorn app:app --workers 1 --threads 4 --timeout 180 --bind 0.0.0.0:${PORT}
