# Dockerfile for Upbit Trading Bot
FROM python:3.11-slim

# 작업 디렉토리 설정
WORKDIR /app

# 환경변수 설정 (로컬과 동일하게)
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# 시스템 의존성 설치
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    default-libmysqlclient-dev \
    pkg-config \
    curl \
    && rm -rf /var/lib/apt/lists/*

# pip 업그레이드
RUN pip install --upgrade pip setuptools wheel

# requirements.txt 복사 및 설치
COPY requirements.txt ./
RUN pip install --no-cache-dir --timeout=300 -r requirements.txt

# 프로젝트 파일 복사
COPY src/ ./src/
COPY main.py ./
COPY config/ ./config/

# 로그 및 데이터 디렉토리 생성
RUN mkdir -p /app/logs /app/data /app/killswitch

# 디렉토리 구조 확인
RUN echo "=== Checking directory structure ===" && \
    ls -la /app/ && \
    echo "=== src/ contents ===" && \
    ls -la /app/src/ && \
    echo "=== src/data/ contents ===" && \
    ls -la /app/src/data/ && \
    echo "=== Testing imports ===" && \
    python -c "import sys; print('Python path:', sys.path)" && \
    python -c "import src; print('✅ src found')" && \
    python -c "from src.data import candle_fetcher; print('✅ src.data.candle_fetcher imported')" && \
    python -c "from src.data.realtime_system import RealtimeTradingSystem; print('✅ RealtimeTradingSystem imported')" && \
    echo "=== All imports successful! ==="

# 헬스체크
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8080/health', timeout=5)" || exit 1

# 포트 노출
EXPOSE 8000 8080

# 실행
CMD ["python", "main.py", "init"]
