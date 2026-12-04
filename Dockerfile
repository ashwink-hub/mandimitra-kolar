FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY mandimitra ./mandimitra
RUN useradd -m app && mkdir /data && chown app /data
USER app
ENV MM_ENV=prod MM_DB=/data/mandimitra.db
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request as u;u.urlopen('http://localhost:8000/healthz')"
CMD ["sh","-c","uvicorn mandimitra.api:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips \"${MM_FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
