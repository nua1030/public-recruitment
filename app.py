import sqlite3
import json
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional
from rule_engine import BonusRuleEngine

app = FastAPI(title="공공기관 채용공고·가산점 서비스")

DB_PATH = "recruitment.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    with open("schema.sql", "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()

def get_db():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# 초기 샘플 데이터 시딩
def init_sample_data():
    init_db()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM notices")
    if cursor.fetchone()[0] == 0:
        sample_notices = [
            ("JOB-001", "JOBALIO", "한국고용정보원", "2026년 하반기 직원 채용 (정보화 일반)", "정규직", "서울", "2026-10-01", "2026-10-15", "https://job.alio.go.kr/recruitview.do?idx=304653"),
            ("JOB-002", "DIRECT", "한국전력기술", "신입사원 채용 서류전형 가산점 공고", "정규직", "경북", "2026-10-05", "2026-10-20", "https://kepco-enc.com"),
            ("JOB-003", "DIRECT", "대전교통공사", "직원 채용 정정공고 (경영학개론->회계학개론)", "정규직", "대전", "2026-10-10", "2026-10-25", "https://djtc.kr")
        ]
        cursor.executemany("""
            INSERT OR IGNORE INTO notices (notice_id, source_type, institution, title, employment_type, region, posted_date, deadline, original_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_notices)
        
        # 정정공고 샘플
        cursor.execute("""
            INSERT INTO revisions (notice_id, revision_date, target_field, old_value, new_value, verified)
            VALUES ('JOB-003', '2026-10-12', '필기시험과목', '경영학개론', '회계학개론', 1)
        """)
        conn.commit()
    conn.close()

init_sample_data()

@app.get("/api/jobs")
def api_get_jobs(keyword: Optional[str] = None, region: Optional[str] = None):
    conn = get_db()
    query = "SELECT * FROM notices WHERE 1=1"
    params = []
    if keyword:
        query += " AND (title LIKE ? OR institution LIKE ?)"
        params.extend([f"%{keyword}%", f"%{keyword}%"])
    if region:
        query += " AND region = ?"
        params.append(region)
    cursor = conn.cursor()
    rows = cursor.execute(query, params).fetchall()
    conn.close()
    return [dict(row) for row in rows]

class CalcRequest(BaseModel):
    group_name: str
    calculation_type: str
    max_score: float
    max_count: int
    items: List[dict]

@app.post("/api/calculator/evaluate")
def api_evaluate(req: CalcRequest):
    config = {
        "group_name": req.group_name,
        "calculation_type": req.calculation_type,
        "max_score": req.max_score,
        "max_count": req.max_count
    }
    result = BonusRuleEngine.evaluate(config, req.items)
    return result

@app.get("/", response_class=HTMLResponse)
def index():
    return """
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <title>공공기관 채용공고 및 가산점 계산기</title>
    <script src="https://cdn.jsdelivr.net/npm/alpinejs@3.x.x/dist/cdn.min.js" defer></script>
    <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-gray-50 text-gray-900 font-sans">
    <div class="max-w-4xl mx-auto p-6" x-data="appData()">
        <header class="mb-8 border-b pb-4">
            <h1 class="text-2xl font-bold text-blue-600">공공기관 채용공고 · 가산점 서비스</h1>
            <p class="text-sm text-gray-600">공고 검색부터 지원 조건 확인, 가산점 계산, 정정공고 비교까지 한 번에.</p>
        </header>

        <!-- 검색 필터 -->
        <div class="bg-white p-4 rounded-lg shadow mb-6 flex gap-4">
            <input type="text" x-model="keyword" placeholder="기관명 또는 공고명 검색" class="border p-2 rounded flex-1">
            <button @click="fetchJobs" class="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">검색</button>
        </div>

        <!-- 공고 목록 -->
        <div class="bg-white rounded-lg shadow overflow-hidden mb-8">
            <table class="w-full text-left border-collapse">
                <thead>
                    <tr class="bg-gray-100 border-b text-sm text-gray-700">
                        <th class="p-3">기관명</th>
                        <th class="p-3">공고명</th>
                        <th class="p-3">지역</th>
                        <th class="p-3">마감일</th>
                        <th class="p-3">원문/정정</th>
                    </tr>
                </thead>
                <tbody>
                    <template x-for="job in jobs" :key="job.notice_id">
                        <tr class="border-b hover:bg-gray-50 text-sm">
                            <td class="p-3 font-semibold" x-text="job.institution"></td>
                            <td class="p-3 text-blue-600 cursor-pointer" @click="selectJob(job)" x-text="job.title"></td>
                            <td class="p-3" x-text="job.region"></td>
                            <td class="p-3 text-red-500" x-text="job.deadline"></td>
                            <td class="p-3">
                                <a :href="job.original_url" target="_blank" class="text-xs bg-gray-200 px-2 py-1 rounded">원문</a>
                            </td>
                        </tr>
                    </template>
                </tbody>
            </table>
        </div>

        <!-- 가산점 계산기 시뮬레이터 -->
        <div class="bg-white p-6 rounded-lg shadow">
            <h2 class="text-lg font-bold mb-4">가산점 계산기 시뮬레이터 (규칙 엔진 연동)</h2>
            <div class="grid grid-cols-2 gap-4 mb-4">
                <div>
                    <label class="block text-xs text-gray-500 mb-1">적용 규칙 유형</label>
                    <select x-model="calcType" class="border p-2 rounded w-full text-sm">
                        <option value="MAX_CAP">최대 개수 상한 (예: 자격증 최대 2개)</option>
                        <option value="HIGHEST">그룹 내 최고 1개 적용</option>
                        <option value="SUM">전체 합산</option>
                    </select>
                </div>
                <div>
                    <label class="block text-xs text-gray-500 mb-1">상한 점수</label>
                    <input type="number" x-model.number="maxScore" class="border p-2 rounded w-full text-sm">
                </div>
            </div>

            <div class="mb-4">
                <h3 class="text-sm font-semibold mb-2">보유 항목 선택</h3>
                <div class="flex gap-2 mb-2">
                    <input type="text" x-model="newItemName" placeholder="항목명 (예: 정보처리기사)" class="border p-1.5 rounded flex-1 text-sm">
                    <input type="number" x-model.number="newItemScore" placeholder="점수" class="border p-1.5 rounded w-24 text-sm">
                    <button @click="addItem" class="bg-green-600 text-white px-3 py-1.5 rounded text-sm">추가</button>
                </div>
                <ul class="text-sm space-y-1">
                    <template x-for="(item, idx) in items" :key="idx">
                        <li class="flex justify-between bg-gray-50 p-2 rounded border">
                            <span x-text="item.name + ' (' + item.score + '점)'"></span>
                            <button @click="removeItem(idx)" class="text-red-500 text-xs">삭제</button>
                        </li>
                    </template>
                </ul>
            </div>

            <button @click="evaluate" class="bg-indigo-600 text-white px-4 py-2 rounded text-sm w-full hover:bg-indigo-700">가산점 계산 실행</button>

            <!-- 결과 출력 -->
            <div class="mt-4 p-4 bg-gray-100 rounded text-sm" x-show="result">
                <p class="font-bold">예상 최종 가산점: <span class="text-blue-600" x-text="result?.total_score"></span>점</p>
                <div class="mt-2" x-show="result?.applied?.length">
                    <p class="text-xs font-semibold text-green-700">적용된 항목:</p>
                    <ul class="list-disc pl-5 text-xs">
                        <template x-for="item in result.applied">
                            <li x-text="item.name + ' (' + item.score + '점)'"></li>
                        </template>
                    </ul>
                </div>
                <div class="mt-2" x-show="result?.excluded?.length">
                    <p class="text-xs font-semibold text-red-700">제외된 항목 (상한/중복):</p>
                    <ul class="list-disc pl-5 text-xs">
                        <template x-for="item in result.excluded">
                            <li x-text="item.name + ' - ' + item.reason"></li>
                        </template>
                    </ul>
                </div>
            </div>
        </div>
    </div>

    <script>
        function appData() {
            return {
                keyword: '',
                jobs: [],
                calcType: 'MAX_CAP',
                maxScore: 20,
                maxCount: 2,
                newItemName: '',
                newItemScore: 10,
                items: [
                    { name: '자격증1', score: 10 },
                    { name: '자격증2', score: 10 },
                    { name: '자격증3', score: 10 }
                ],
                result: null,
                async fetchJobs() {
                    let res = await fetch(`/api/jobs?keyword=${encodeURIComponent(this.keyword)}`);
                    this.jobs = await res.json();
                },
                addItem() {
                    if(!this.newItemName) return;
                    this.items.push({ name: this.newItemName, score: this.newItemScore });
                    this.newItemName = '';
                },
                removeItem(idx) {
                    this.items.splice(idx, 1);
                },
                async evaluate() {
                    let res = await fetch('/api/calculator/evaluate', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            group_name: 'TEST_GROUP',
                            calculation_type: this.calcType,
                            max_score: this.maxScore,
                            max_count: this.maxCount,
                            items: this.items
                        })
                    });
                    this.result = await res.json();
                },
                init() {
                    this.fetchJobs();
                }
            }
        }
    </script>
</body>
</html>
    """
