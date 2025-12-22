# Dockerfile for Upbit Trading Bot
# 로컬 .venv 환경과 동일하게 구성

FROM python:3.11-slim

# 작업 디렉토리 설정
WORKDIR /app

# 환경변수 설정
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONPATH=/app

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

# 1단계: 의존성 파일만 먼저 복사 (캐시 최적화)
COPY pyproject.toml requirements.txt ./

# 2단계: Python 패키지 설치
RUN pip install --no-cache-dir --timeout=300 -r requirements.txt

# 3단계: 전체 소스 코드 복사 (명시적으로)
# .dockerignore가 제외하는 것: .venv, __pycache__, .env, logs/, data/ (루트만)
COPY src/ ./src/
COPY main.py ./
COPY dashboard_server.py ./
COPY config/ ./config/
COPY README.md ./

# 4단계: 패키지 설치 (editable 모드, 로컬과 동일)
RUN pip install -e .

# 5단계: 디렉토리 구조 검증
RUN echo "=== Root directory ===" && \
    ls -la /app/ | head -20 && \
    echo "=== src/ directory ===" && \
    ls -la /app/src/ && \
    echo "=== src/data/ directory ===" && \
    ls -la /app/src/data/ && \
    echo "=== Python path ===" && \
    python -c "import sys; [print(p) for p in sys.path]" && \
    echo "=== Testing imports ===" && \
    python -c "import src; print('✅ src imported')" && \
    python -c "from src.data import realtime_system; print('✅ src.data.realtime_system imported')" && \
    python -c "from src.data.realtime_system import RealtimeTradingSystem; print('✅ RealtimeTradingSystem imported')" && \
    echo "=== All imports successful! ==="

# 6단계: 필요한 디렉토리 생성
RUN mkdir -p /app/logs /app/data /app/killswitch

# 헬스체크
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8080/health', timeout=5)" || exit 1

# 포트 노출
EXPOSE 8000 8080

# 실행
CMD ["python", "main.py", "init"]
