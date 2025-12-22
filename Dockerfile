# Dockerfile for Upbit Trading Bot
FROM python:3.11-slim

# 작업 디렉토리 설정
WORKDIR /app

# 환경변수 설정 (Python 경로)
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# 시스템 의존성 설치 (MySQL 클라이언트 라이브러리 포함)
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    default-libmysqlclient-dev \
    pkg-config \
    curl \
    && rm -rf /var/lib/apt/lists/*

# pip 업그레이드
RUN pip install --upgrade pip setuptools wheel

# Python 의존성 파일 복사
COPY requirements.txt .

# Python 패키지 설치 (타임아웃 증가)
RUN pip install --no-cache-dir --timeout=300 -r requirements.txt

# 애플리케이션 코드 복사 (명시적으로)
COPY src/ /app/src/
COPY main.py /app/
COPY config/ /app/config/

# 로그 및 데이터 디렉토리 생성
RUN mkdir -p /app/logs /app/data /app/killswitch

# __init__.py 확인 (디버깅용)
RUN ls -la /app/ && ls -la /app/src/ && ls -la /app/src/data/

# 헬스체크 (초기화 시간 충분히 확보)
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8080/health', timeout=5)" || exit 1

# 포트 노출
EXPOSE 8000 8080

# 실행
CMD ["python", "main.py", "init"]
