FROM python:3.12-slim
RUN apt-get update && apt-get install -y stockfish
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
CMD uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}
