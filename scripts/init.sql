-- MySQL 초기화 스크립트
-- 데이터베이스 및 사용자 생성

-- 데이터베이스가 없으면 생성
CREATE DATABASE IF NOT EXISTS trading CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- 사용자 권한 설정
GRANT ALL PRIVILEGES ON trading.* TO 'upbit'@'%';
FLUSH PRIVILEGES;

-- 기본 설정
SET GLOBAL time_zone = '+09:00';
SET GLOBAL max_connections = 200;

-- 로그 설정
SET GLOBAL slow_query_log = 1;
SET GLOBAL long_query_time = 2;

SELECT 'MySQL initialization completed!' AS Status;

