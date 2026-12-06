# 공공채용 안내

공공기관 채용공고, 지원조건, 정정 이력을 원문 근거와 연결하는 웹앱입니다.

- **공고 목록**: 크롤러가 수집해 `recruitment.db`에 저장한 공식 원문 기준(KEIS 게시판 3페이지 + 한국전력기술 공고 1건).
- **수집 주기**: `public-recruitment-crawl.timer`가 6시간마다 실행합니다.
- **미구현**: 검수 완료 전 가산점 계산, 정정 이력 공개, 과거 공고 통계는 표시하지 않습니다.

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

## 운영

```bash
sudo systemctl status public-recruitment-crawl.timer
sudo systemctl start public-recruitment-crawl.service   # 수동 1회 수집
curl http://127.0.0.1:58765/api/status                  # 수집 건수·마지막 수집 시각
```

## 남은 구현

1. 기관 게시판 1곳에서 목록·상세·첨부 원본 수집 및 재수집 이력 구축
2. 공고 → 모집 분야 → 전형 → 응시조건/가산점 규칙 → 근거의 정규화와 검수 화면
3. 검수 완료된 규칙만 계산기에 연결, 정정 원문 재검수 후 비교 공개
4. 수집된 지난 공고의 기간·표본 수·조건별 집계 구현

