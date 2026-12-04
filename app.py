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
<html lang="ko" class="h-full">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>공공기관 채용공고 및 가산점 서비스</title>
    <script src="https://cdn.jsdelivr.net/npm/alpinejs@3.x.x/dist/cdn.min.js" defer></script>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');
        body { font-family: 'Pretendard', sans-serif; }
    </style>
</head>
<body class="bg-[#f8fafc] text-slate-900 h-full antialiased selection:bg-blue-600 selection:text-white" x-data="appData()">
    <!-- Top Navigation -->
    <header class="border-b border-slate-200 bg-white sticky top-0 z-50 shadow-sm">
        <div class="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
            <div class="flex items-center space-x-3">
                <div class="bg-blue-600 p-2 rounded-xl text-white font-bold flex items-center justify-center w-9 h-9 shadow-md shadow-blue-600/20">
                    <i class="fa-solid fa-graduation-cap"></i>
                </div>
                <div>
                    <h1 class="text-base font-bold tracking-tight text-slate-900">공공기관 채용·가산점 플랫폼</h1>
                    <p class="text-xs text-slate-500">고용정보원 연합 공고 검색 및 맞춤 가산점 시뮬레이터</p>
                </div>
            </div>
            <div class="flex items-center space-x-3">
                <span class="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-blue-50 text-blue-700 border border-blue-200">
                    <span class="w-2 h-2 rounded-full bg-blue-600 mr-1.5 animate-pulse"></span> 실시간 데이터 연동
                </span>
            </div>
        </div>
    </header>

    <!-- Main Content Layout -->
    <main class="max-w-7xl mx-auto px-6 py-8 grid grid-cols-1 lg:grid-cols-3 gap-8">
        
        <!-- Left 2 Cols: Jobs Search & List -->
        <div class="lg:col-span-2 space-y-6">
            <!-- Search Filter Card -->
            <div class="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm">
                <div class="flex items-center justify-between mb-4">
                    <h2 class="text-sm font-bold text-slate-800 flex items-center">
                        <i class="fa-solid fa-magnifying-glass mr-2 text-blue-600"></i> 채용공고 통합 검색
                    </h2>
                    <span class="text-xs text-slate-500 font-medium" x-text="jobs.length + '개 공고 확인됨'"></span>
                </div>
                <div class="flex gap-3">
                    <div class="relative flex-1">
                        <span class="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                            <i class="fa-solid fa-search"></i>
                        </span>
                        <input type="text" x-model="keyword" @input.debounce.300ms="fetchJobs" placeholder="기관명 또는 공고명 입력 (예: 고용정보원, 한국전력기술)" 
                            class="w-full bg-slate-50 border border-slate-300 rounded-xl pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:border-blue-600 focus:bg-white transition">
                    </div>
                </div>
            </div>

            <!-- Jobs List Table / Cards -->
            <div class="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
                <div class="px-6 py-4 border-b border-slate-200 font-bold text-sm text-slate-800 bg-slate-50/50">
                    모집 공고 및 정정 이력 목록
                </div>
                <div class="divide-y divide-slate-100">
                    <template x-for="job in jobs" :key="job.notice_id">
                        <div class="p-5 hover:bg-slate-50/80 transition flex items-center justify-between group">
                            <div class="space-y-1.5">
                                <div class="flex items-center space-x-2">
                                    <span class="px-2.5 py-0.5 rounded text-xs font-bold bg-slate-100 text-slate-700 border border-slate-200" x-text="job.institution"></span>
                                    <span class="text-xs text-slate-500 font-medium" x-text="job.region"></span>
                                    <span x-show="job.notice_id === 'JOB-003'" class="px-2 py-0.5 rounded text-[11px] font-bold bg-amber-50 text-amber-700 border border-amber-200">정정공고 비교</span>
                                </div>
                                <h3 class="text-sm font-semibold text-slate-900 group-hover:text-blue-600 transition cursor-pointer" x-text="job.title"></h3>
                                <p class="text-xs text-slate-500">접수 마감: <span class="text-rose-600 font-semibold" x-text="job.deadline"></span></p>
                            </div>
                            <div>
                                <a :href="job.original_url" target="_blank" class="inline-flex items-center px-3.5 py-2 rounded-xl text-xs font-semibold bg-slate-100 hover:bg-blue-600 hover:text-white text-slate-700 border border-slate-200 transition shadow-sm">
                                    공고 원문 <i class="fa-solid fa-arrow-up-right-from-square ml-1.5 text-[10px]"></i>
                                </a>
                            </div>
                        </div>
                    </template>
                </div>
            </div>
        </div>

        <!-- Right Col: Interactive Bonus Calculator -->
        <div class="space-y-6">
            <div class="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm sticky top-24">
                <div class="flex items-center justify-between mb-4 pb-3 border-b border-slate-100">
                    <h2 class="text-sm font-bold text-slate-800 flex items-center">
                        <i class="fa-solid fa-calculator mr-2 text-blue-600"></i> 가산점 동적 계산기
                    </h2>
                    <span class="text-[11px] text-blue-700 bg-blue-50 border border-blue-200 px-2.5 py-0.5 rounded font-semibold">규칙 엔진 검증</span>
                </div>

                <div class="space-y-4 text-sm">
                    <div>
                        <label class="block text-xs font-bold text-slate-700 mb-1">상한 적용 방식</label>
                        <select x-model="calcType" class="w-full bg-slate-50 border border-slate-300 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:border-blue-600">
                            <option value="MAX_CAP">최대 개수 상한 (예: 자격증 최대 2개)</option>
                            <option value="HIGHEST">그룹 내 최고 1개만 적용</option>
                            <option value="SUM">전체 합산</option>
                        </select>
                    </div>

                    <div>
                        <label class="block text-xs font-bold text-slate-700 mb-1">영역별 상한 점수</label>
                        <input type="number" x-model.number="maxScore" class="w-full bg-slate-50 border border-slate-300 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:border-blue-600">
                    </div>

                    <div class="pt-2">
                        <label class="block text-xs font-bold text-slate-700 mb-2">보유 자격 / 우대 항목 추가</label>
                        <div class="flex gap-2 mb-2">
                            <input type="text" x-model="newItemName" placeholder="항목명" class="w-full bg-slate-50 border border-slate-300 rounded-xl px-3 py-2 text-xs text-slate-900 placeholder-slate-400 focus:outline-none">
                            <input type="number" x-model.number="newItemScore" placeholder="점수" class="w-20 bg-slate-50 border border-slate-300 rounded-xl px-3 py-2 text-xs text-slate-900 focus:outline-none">
                            <button @click="addItem" class="bg-blue-600 hover:bg-blue-700 text-white px-3 py-2 rounded-xl text-xs font-bold transition shadow-md shadow-blue-600/20">추가</button>
                        </div>

                        <div class="space-y-1.5 max-h-40 overflow-y-auto pr-1">
                            <template x-for="(item, idx) in items" :key="idx">
                                <div class="flex items-center justify-between bg-slate-50 border border-slate-200 px-3 py-2 rounded-xl text-xs">
                                    <span class="text-slate-800 font-semibold" x-text="item.name + ' (' + item.score + '점)'"></span>
                                    <button @click="removeItem(idx)" class="text-slate-400 hover:text-rose-600 transition"><i class="fa-solid fa-trash-can"></i></button>
                                </div>
                            </template>
                        </div>
                    </div>

                    <button @click="evaluate" class="w-full mt-4 bg-blue-600 hover:bg-blue-700 text-white font-bold py-3 rounded-xl text-xs shadow-lg shadow-blue-600/25 transition">
                        가산점 계산 및 예외 규칙 검증
                    </button>

                    <!-- Result Box -->
                    <div class="mt-4 p-4 bg-slate-50 border border-slate-200 rounded-2xl text-xs space-y-3" x-show="result" x-transition>
                        <div class="flex items-center justify-between border-b border-slate-200 pb-2">
                            <span class="text-slate-600 font-bold">예상 최종 가산점</span>
                            <span class="text-base font-extrabold text-blue-600" x-text="(result?.total_score || 0) + '점'"></span>
                        </div>
                        <div x-show="result?.applied?.length">
                            <p class="text-emerald-700 font-bold mb-1"><i class="fa-solid fa-check mr-1"></i> 적용 항목:</p>
                            <ul class="space-y-1 pl-4 text-slate-700 list-disc font-medium">
                                <template x-for="item in result.applied">
                                    <li x-text="item.name + ' (' + item.score + '점)'"></li>
                                </template>
                            </ul>
                        </div>
                        <div x-show="result?.excluded?.length">
                            <p class="text-rose-700 font-bold mb-1"><i class="fa-solid fa-xmark mr-1"></i> 제외 항목 (상한/중복):</p>
                            <ul class="space-y-1 pl-4 text-slate-500 list-disc">
                                <template x-for="item in result.excluded">
                                    <li x-text="item.name + ' — ' + item.reason"></li>
                                </template>
                            </ul>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </main>

    <!-- Footer -->
    <footer class="max-w-7xl mx-auto px-6 py-8 mt-12 border-t border-slate-200 text-center text-xs text-slate-500 font-medium">
        &copy; 2026 공공기관 채용공고·가산점 서비스 프로젝트 · 고용정보원 연합 협력 산출물
    </footer>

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
                    { name: '정보처리기사', score: 10 },
                    { name: '한국사능력검정 1급', score: 10 },
                    { name: '컴퓨터활용능력 1급', score: 5 }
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
                            group_name: 'TECH_GROUP',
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
