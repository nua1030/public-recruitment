# 공공기관 채용공고·가산점 서비스 프로토타입

고용정보원 연합 및 공공기관 채용 지원을 위한 아카이브, 크롤러 스켈레톤 및 동적 가산점 규칙 엔진.

## 구조
- `schema.sqlite.sql` / `schema.sql`: 공고, 원문 아카이브, 동적 규칙, 정정 이력 스키마
- `crawler.py`: 원문 HTML 아카이브 및 파싱 기본기
- `rule_engine.py`: 하드코딩 제거된 동적 규칙 엔진 (`HIGHEST`, `MAX_CAP`, `SUM`)
- `test_engine.py`: 단위 테스트 (한국전력기술, 대전교통공사 등 규칙 검증)

## 실행 방법
```bash
pip install -r requirements.txt
python3 test_engine.py
```
