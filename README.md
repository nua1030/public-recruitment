# 공공채용 안내 · 시범 서비스

공공기관 채용공고, 지원조건, 정정 이력을 원문 근거와 연결하려는 시범 웹앱입니다. **현재 목록 3건은 기존 시연 데이터이며 실시간 수집 데이터가 아닙니다.** 검수된 가산점 규칙과 과거 공고 통계는 아직 연결되지 않아 계산·통계를 표시하지 않습니다.

## 화면 구조

- `templates/index.html` — 밝은 공공채용 안내 표지, 공고 목록/검색, 지원조건 구분 안내, 지난 공고·정정 이력·가산점 검수 상태
- `app.py` — FastAPI 웹/API 및 기존 시연 DB 연결
- `schema.sql` — SQLite 초기 테이블 (추가 정규화 필요)
- `crawler.py` — 크롤러 골격 (운영 수집 파이프라인 미완성)
- `rule_engine.py` / `test_engine.py` — 독립 규칙 엔진과 단위 테스트 (공고별 검수 규칙 미연결)

## 로컬 실행

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install fastapi uvicorn -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 58765
python3 test_engine.py
```

DB(`recruitment.db`)와 Python 캐시는 Git에서 제외합니다. 서버 배포는 `public-recruitment.service`, Caddy는 `job.nua.me.kr.caddyfile`을 참고하세요. 서비스 파일의 Python 경로는 서버 환경에 맞게 변경해야 합니다.

## 남은 구현

1. 기관 게시판 1곳에서 목록·상세·첨부 원본 수집 및 재수집 이력 구축
2. 공고 → 모집 분야 → 전형 → 응시조건/가산점 규칙 → 근거의 정규화와 검수 화면
3. 검수 완료된 규칙만 계산기에 연결, 정정 원문 재검수 후 비교 공개
4. 수집된 지난 공고의 기간·표본 수·조건별 집계 구현

