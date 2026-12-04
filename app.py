import sqlite3
import json
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from typing import List, Optional
from rule_engine import BonusRuleEngine

app = FastAPI(title="공공기관 채용공고·가산점 서비스 (모하지 스타일)")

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
    <title>모하지? - 공공기관 채용 & 가산점 시뮬레이터</title>
    <script src="https://cdn.jsdelivr.net/npm/alpinejs@3.x.x/dist/cdn.min.js" defer></script>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');
        body { font-family: 'Pretendard', sans-serif; }
    </style>
</head>
<body class="bg-gradient-to-br from-rose-50/50 via-white to-orange-50/30 text-gray-900 h-full antialiased" x-data="appData()">
    <!-- Top Navigation (Mohaji Style: Vibrant Red Primary) -->
    <header class="border-b border-rose-100 bg-white/80 backdrop-blur-md sticky top-0 z-50 shadow-sm">
        <div class="max-w-7xl mx-auto px-6 h-20 flex items-center justify-between">
            <div class="flex items-center space-x-3">
                <div class="bg-rose-600 p-2.5 rounded-2xl text-white font-black text-lg flex items-center justify-center w-11 h-11 shadow-lg shadow-rose-600/30">
                    모
                </div>
                <div>
                    <h1 class="text-lg font-black tracking-tight text-gray-900 flex items-center gap-2">
                        모하지? <span class="text-xs font-semibold px-2 py-0.5 bg-rose-100 text-rose-700 rounded-full">공공채용 에디션</span>
                    </h1>
                    <p class="text-xs text-gray-500 font-medium">2030 구직자를 위한 스마트 공고 탐색 & 가산점 계산기</p>
                </div>
            </div>
            <div class="flex items-center space-x-3">
                <span class="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-bold bg-rose-50 text-rose-600 border border-rose-200">
                    <span class="w-2 h-2 rounded-full bg-rose-600 mr-1.5 animate-ping"></span> 고용정보원 연합 실시간
                </span>
            </div>
        </div>
    </header>

    <!-- Main Content Layout -->
    <main class="max-w-7xl mx-auto px-6 py-10 grid grid-cols-1 lg:grid-cols-3 gap-8">
        
        <!-- Left 2 Cols: Jobs Search & List -->
        <div class="lg:col-span-2 space-y-6">
            <!-- Search Filter Card -->
            <div class="bg-white border border-rose-100 rounded-3xl p-7 shadow-xl shadow-rose-900/5">
                <div class="flex items-center justify-between mb-4">
                    <h2 class="text-base font-black text-gray-900 flex items-center">
                        <i class="fa-solid fa-compass mr-2 text-rose-600"></i> 어떤 공고를 찾고 있나요?
                    </h2>
                    <span class="text-xs text-gray-400 font-bold" x-text="jobs.length + '개의 채용공고 대기중'"></span>
                </div>
                <div class="flex gap-3">
                    <div class="relative flex-1">
                        <span class="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none text-gray-400">
                            <i class="fa-solid fa-search"></i>
                        </span>
                        <input type="text" x-model="keyword" @input.debounce.300ms="fetchJobs" placeholder="기관명, 직무 또는 키워드 입력 (예: 고용정보원, 한국전력)" 
                            class="w-full bg-gray-50 border border-gray-200 rounded-2xl pl-11 pr-4 py-3.5 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-rose-600 focus:bg-white transition font-medium">
                    </div>
                </div>
            </div>

            <!-- Jobs List Cards (Mohaji Vibe) -->
            <div class="space-y-4">
                <div class="font-black text-sm text-gray-800 px-1">실시간 주요 공고 및 정정 비교</div>
                <template x-for="job in jobs" :key="job.notice_id">
                    <div class="bg-white border border-gray-100 rounded-3xl p-6 shadow-md hover:shadow-xl hover:border-rose-200 transition duration-300 flex items-center justify-between group">
                        <div class="space-y-2">
                            <div class="flex items-center space-x-2">
                                <span class="px-3 py-1 rounded-xl text-xs font-bold bg-rose-50 text-rose-700 border border-rose-100" x-text="job.institution"></span>
                                <span class="text-xs font-bold text-gray-400" x-text="job.region"></span>
                                <span x-show="job.notice_id === 'JOB-003'" class="px-2.5 py-1 rounded-xl text-xs font-black bg-amber-100 text-amber-800 border border-amber-200 animate-pulse">⚡ 정정공고 발생</span>
                            </div>
                            <h3 class="text-base font-bold text-gray-900 group-hover:text-rose-600 transition cursor-pointer" x-text="job.title"></h3>
                            <p class="text-xs font-medium text-gray-500">접수 마감일: <span class="text-rose-600 font-bold" x-text="job.deadline"></span></p>
                        </div>
                        <div>
                            <a :href="job.original_url" target="_blank" class="inline-flex items-center px-4 py-2.5 rounded-2xl text-xs font-bold bg-gray-900 hover:bg-rose-600 text-white transition shadow-md">
                                원문 보기 <i class="fa-solid fa-arrow-right ml-1.5 text-[10px]"></i>
                            </a>
                        </div>
                    </div>
                </template>
            </div>
        </div>

        <!-- Right Col: Interactive Bonus Calculator -->
        <div class="space-y-6">
            <div class="bg-white border border-rose-100 rounded-3xl p-7 shadow-xl shadow-rose-900/5 sticky top-28">
                <div class="flex items-center justify-between mb-5 pb-3 border-b border-gray-100">
                    <h2 class="text-base font-black text-gray-900 flex items-center">
                        <i class="fa-solid fa-calculator mr-2 text-rose-600"></i> 가산점 계산기
                    </h2>
                    <span class="text-[11px] text-rose-700 bg-rose-50 border border-rose-200 px-3 py-1 rounded-full font-black">규칙 엔진</span>
                </div>

                <div class="space-y-5 text-sm">
                    <div>
                        <label class="block text-xs font-bold text-gray-700 mb-1.5">적용 규칙 유형</label>
                        <select x-model="calcType" class="w-full bg-gray-50 border border-gray-200 rounded-2xl px-4 py-3 text-sm text-gray-900 focus:outline-none focus:border-rose-600 font-medium">
                            <option value="MAX_CAP">최대 개수 상한 (예: 자격증 최대 2개)</option>
                            <option value="HIGHEST">그룹 내 최고 1개만 적용</option>
                            <option value="SUM">전체 합산</option>
                        </select>
                    </div>

                    <div>
                        <label class="block text-xs font-bold text-gray-700 mb-1.5">영역별 상한 점수</label>
                        <input type="number" x-model.number="maxScore" class="w-full bg-gray-50 border border-gray-200 rounded-2xl px-4 py-3 text-sm text-gray-900 focus:outline-none focus:border-rose-600 font-medium">
                    </div>

                    <div class="pt-2">
                        <label class="block text-xs font-bold text-gray-700 mb-2">보유 자격 / 우대 항목 추가</label>
                        <div class="flex gap-2 mb-3">
                            <input type="text" x-model="newItemName" placeholder="자격증명" class="w-full bg-gray-50 border border-gray-200 rounded-2xl px-3.5 py-2.5 text-xs text-gray-900 placeholder-gray-400 focus:outline-none font-medium">
                            <input type="number" x-model.number="newItemScore" placeholder="점수" class="w-20 bg-gray-50 border border-gray-200 rounded-2xl px-3 py-2.5 text-xs text-gray-900 focus:outline-none font-medium">
                            <button @click="addItem" class="bg-rose-600 hover:bg-rose-700 text-white px-4 py-2.5 rounded-2xl text-xs font-black transition shadow-md shadow-rose-600/30">추가</button>
                        </div>

                        <div class="space-y-2 max-h-48 overflow-y-auto pr-1">
                            <template x-for="(item, idx) in items" :key="idx">
                                <div class="flex items-center justify-between bg-gray-50 border border-gray-100 px-4 py-2.5 rounded-2xl text-xs">
                                    <span class="text-gray-800 font-bold" x-text="item.name + ' (' + item.score + '점)'"></span>
                                    <button @click="removeItem(idx)" class="text-gray-400 hover:text-rose-600 transition"><i class="fa-solid fa-xmark text-sm"></i></button>
                                </div>
                            </template>
                        </div>
                    </div>

                    <button @click="evaluate" class="w-full mt-2 bg-rose-600 hover:bg-rose-700 text-white font-black py-3.5 rounded-2xl text-xs shadow-xl shadow-rose-600/30 transition">
                        가산점 시뮬레이션 실행하기 🚀
                    </button>

                    <!-- Result Box -->
                    <div class="mt-4 p-5 bg-rose-50/50 border border-rose-100 rounded-3xl text-xs space-y-3" x-show="result" x-transition>
                        <div class="flex items-center justify-between border-b border-rose-200/60 pb-2.5">
                            <span class="text-gray-600 font-bold">예상 최종 가산점</span>
                            <span class="text-base font-black text-rose-600" x-text="(result?.total_score || 0) + '점'"></span>
                        </div>
                        <div x-show="result?.applied?.length">
                            <p class="text-emerald-700 font-black mb-1"><i class="fa-solid fa-circle-check mr-1"></i> 적용 항목:</p>
                            <ul class="space-y-1 pl-4 text-gray-700 list-disc font-semibold">
                                <template x-for="item in result.applied">
                                    <li x-text="item.name + ' (' + item.score + '점)'"></li>
                                </template>
                            </ul>
                        </div>
                        <div x-show="result?.excluded?.length">
                            <p class="text-rose-700 font-black mb-1"><i class="fa-solid fa-circle-xmark mr-1"></i> 제외 항목 (상한/중복):</p>
                            <ul class="space-y-1 pl-4 text-gray-400 list-disc font-medium">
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
    <footer class="max-w-7xl mx-auto px-6 py-10 mt-16 border-t border-gray-200 text-center text-xs text-gray-400 font-medium">
        &copy; 2026 모하지? 공공채용 에디션 · GDWEB 벤치마킹 모던 웹 디자인 · 고용정보원 연합 협력 프로젝트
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
