FROM python:3.12-slim
# ffmpeg: voice notes. tesseract: masks ID numbers on document photos here, before any AI sees them
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-ben tesseract-ocr-ara && rm -rf /var/lib/apt/lists/*
# One OCR thread: the free server has little memory and a fraction of a CPU
ENV OMP_THREAD_LIMIT=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# For speech-to-text in the container, also: RUN pip install --no-cache-dir -r requirements-asr.txt
COPY . .
ENV PORT=8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --no-server-header"]
