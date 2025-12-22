#!/bin/bash
# Docker 배포 스크립트

set -e

echo "======================================"
echo "Upbit Trading Bot - Docker Deployment"
echo "======================================"
echo ""

# 환경 확인
check_env() {
    if [ ! -f .env ]; then
        echo "❌ .env 파일이 없습니다."
        echo "   .env.example을 복사하여 .env를 생성하고 API 키를 설정하세요."
        exit 1
    fi
    echo "✅ .env 파일 확인"
}

# 디렉토리 생성
create_dirs() {
    mkdir -p logs data config killswitch monitoring
    echo "✅ 필요한 디렉토리 생성"
}

# Docker 이미지 빌드
build_image() {
    echo ""
    echo "🔨 Docker 이미지 빌드 중..."
    docker-compose build
    echo "✅ 이미지 빌드 완료"
}

# 컨테이너 시작
start_containers() {
    echo ""
    echo "🚀 컨테이너 시작 중..."
    docker-compose up -d
    echo "✅ 컨테이너 시작 완료"
}

# 상태 확인
check_status() {
    echo ""
    echo "📊 컨테이너 상태:"
    docker-compose ps
    
    echo ""
    echo "🏥 헬스체크 (10초 대기)..."
    sleep 10
    
    if curl -s http://localhost:8080/health > /dev/null 2>&1; then
        echo "✅ 헬스체크 성공"
        curl -s http://localhost:8080/status | python -m json.tool
    else
        echo "⚠️  헬스체크 실패 - 로그를 확인하세요"
        docker-compose logs --tail=20 trading-bot
    fi
}

# 로그 표시
show_logs() {
    echo ""
    echo "📝 실시간 로그 (Ctrl+C로 종료):"
    docker-compose logs -f trading-bot
}

# 메인 실행
main() {
    check_env
    create_dirs
    build_image
    start_containers
    check_status
    
    echo ""
    echo "======================================"
    echo "✅ 배포 완료!"
    echo "======================================"
    echo ""
    echo "다음 명령어로 사용 가능합니다:"
    echo "  - 로그 확인: docker-compose logs -f trading-bot"
    echo "  - 상태 확인: curl http://localhost:8080/status"
    echo "  - 중지: docker-compose down"
    echo "  - 재시작: docker-compose restart trading-bot"
    echo ""
    
    read -p "실시간 로그를 보시겠습니까? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        show_logs
    fi
}

main

