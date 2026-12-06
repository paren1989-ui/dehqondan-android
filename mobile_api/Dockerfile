FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
COPY mobile_api/requirements.txt mobile_api/requirements.txt
RUN pip install --no-cache-dir -r mobile_api/requirements.txt
COPY *.py ./
COPY migrations ./migrations
COPY mobile_api ./mobile_api
CMD ["sh","-c","exec uvicorn mobile_api.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
