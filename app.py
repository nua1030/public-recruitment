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

@app.get("/api/revisions")
def api_get_revisions():
    conn = get_db()
    cursor = conn.cursor()
    rows = cursor.execute("SELECT r.*, n.institution, n.title FROM revisions r JOIN notices n ON r.notice_id = n.notice_id").fetchall()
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
    <title>공공기관 채용공고 · 가산점 및 정정공고 포털</title>
    <script src="https://cdn.jsdelivr.net/npm/alpinejs@3.x.x/dist/cdn.min.js" defer></script>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');
        body { font-family: 'Pretendard', sans-serif; }
    </style>
</head>
<body class="bg-slate-100 text-slate-800 h-full antialiased" x-data="portalApp()">
    <!-- Top Government/Agency Header -->
    <div class="bg-slate-900 text-slate-300 text-xs py-2 px-6">
        <div class="max-w-7xl mx-auto flex justify-between items-center">
            <span>대한민국 공공기관 채용정보 및 맞춤 가산점 포털 (고용정보원 연합)</span>
            <div class="flex gap-4">
                <span>고객센터: 1588-0000</span>
                <span>이용문의: support@nua.me.kr</span>
            </div>
        </div>
    </div>

    <!-- Main Navigation Bar -->
    <header class="bg-white border-b border-slate-200 sticky top-0 z-50 shadow-sm">
        <div class="max-w-7xl mx-auto px-6 h-20 flex items-center justify-between">
            <div class="flex items-center space-x-4">
                <div class="bg-red-600 text-white font-black text-xl px-3.5 py-2 rounded-lg shadow">
                    모하지
                </div>
                <div>
                    <h1 class="text-lg font-bold text-slate-900">공공기관 채용·가산점 통합 플랫폼</h1>
                    <p class="text-xs text-slate-500">채용검색 · 가산점 계산기 · 정정공고 비교</p>
                </div>
            </div>
            <nav class="hidden md:flex space-x-1 font-semibold text-sm">
                <button @click="currentTab = 'jobs'" :class="currentTab === 'jobs' ? 'bg-red-50 text-red-600 border-b-2 border-red-600' : 'text-slate-600 hover:text-slate-900'" class="px-4 py-3 transition">채용공고 검색</button>
                <button @click="currentTab = 'calculator'" :class="currentTab === 'calculator' ? 'bg-red-50 text-red-600 border-b-2 border-red-600' : 'text-slate-600 hover:text-slate-900'" class="px-4 py-3 transition">가산점 계산기</button>
                <button @click="currentTab = 'revisions'" :class="currentTab === 'revisions' ? 'bg-red-50 text-red-600 border-b-2 border-red-600' : 'text-slate-600 hover:text-slate-900'" class="px-4 py-3 transition">정정공고 비교</button>
            </nav>
        </div>
    </header>

    <!-- Main Body Container -->
    <main class="max-w-7xl mx-auto px-6 py-8">
        
        <!-- Tab 1: Jobs Search -->
        <div x-show="currentTab === 'jobs'" class="space-y-6">
            <!-- Search Hero Box -->
            <div class="bg-white border border-slate-200 rounded-xl p-8 shadow-sm">
                <h2 class="text-xl font-bold text-slate-900 mb-2">공공기관 채용공고 통합조회</h2>
                <p class="text-sm text-slate-600 mb-6">원하는 기관명, 직무, 키워드로 공고를 검색하고 마감일 및 정정 여부를 확인하세요.</p>
                <div class="flex gap-3">
                    <div class="relative flex-1">
                        <span class="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none text-slate-400">
                            <i class="fa-solid fa-search"></i>
                        </span>
                        <input type="text" x-model="keyword" @input.debounce.300ms="fetchJobs" placeholder="검색어를 입력하세요 (예: 한국고용정보원, 한국전력기술)" 
                            class="w-full bg-slate-50 border border-slate-300 rounded-lg pl-11 pr-4 py-3 text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:border-red-600 focus:bg-white transition">
                    </div>
                </div>
            </div>

            <!-- Professional Public Portal Table -->
            <div class="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                <div class="px-6 py-4 border-b border-slate-200 bg-slate-50 flex justify-between items-center">
                    <span class="font-bold text-sm text-slate-800">채용공고 목록</span>
                    <span class="text-xs text-slate-500 font-semibold" x-text="'총 ' + jobs.length + '건'"></span>
                </div>
                <div class="overflow-x-auto">
                    <table class="w-full text-left border-collapse">
                        <thead>
                            <tr class="bg-slate-100 text-xs font-bold text-slate-700 border-b border-slate-200">
                                <th class="py-3.5 px-6">출처/기관</th>
                                <th class="py-3.5 px-6">공고명</th>
                                <th class="py-3.5 px-6">근무지역</th>
                                <th class="py-3.5 px-6">접수마감일</th>
                                <th class="py-3.5 px-6 text-center">원문링크</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-200 text-sm">
                            <template x-for="job in jobs" :key="job.notice_id">
                                <tr class="hover:bg-slate-50 transition">
                                    <td class="py-4 px-6 font-bold text-slate-700 flex items-center gap-2">
                                        <span class="px-2 py-0.5 bg-slate-100 text-slate-700 rounded text-xs border" x-text="job.institution"></span>
                                    </td>
                                    <td class="py-4 px-6 font-semibold text-slate-900">
                                        <div class="flex items-center gap-2">
                                            <span x-text="job.title"></span>
                                            <span x-show="job.notice_id === 'JOB-003'" class="px-2 py-0.5 bg-red-100 text-red-700 font-bold rounded text-[11px]">정정</span>
                                        </div>
                                    </td>
                                    <td class="py-4 px-6 text-slate-600 text-xs font-semibold" x-text="job.region"></td>
                                    <td class="py-4 px-6 text-rose-600 font-bold text-xs" x-text="job.deadline"></td>
                                    <td class="py-4 px-6 text-center">
                                        <a :href="job.original_url" target="_blank" class="px-3 py-1.5 bg-slate-800 hover:bg-red-600 text-white rounded text-xs font-semibold transition shadow-sm">
                                            공고문 <i class="fa-solid fa-external-link ml-1"></i>
                                        </a>
                                    </td>
                                </tr>
                            </template>
                        </tbody>
                    </table>
                </div>
            </div>
        </div>

        <!-- Tab 2: Calculator -->
        <div x-show="currentTab === 'calculator'" class="space-y-6">
            <div class="bg-white border border-slate-200 rounded-xl p-8 shadow-sm">
                <h2 class="text-xl font-bold text-slate-900 mb-2">가산점 동적 계산기 (규칙 엔진 검증)</h2>
                <p class="text-sm text-slate-600 mb-6">보유하신 자격증과 우대사항을 입력하면 기관별 규칙(최고 1개 적용, 상한 제한 등)에 맞춰 자동으로 계산됩니다.</p>
                
                <div class="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
                    <div>
                        <label class="block text-xs font-bold text-slate-700 mb-2">적용 규칙 방식</label>
                        <select x-model="calcType" class="w-full bg-slate-50 border border-slate-300 rounded-lg px-4 py-3 text-sm text-slate-900 focus:outline-none focus:border-red-600">
                            <option value="MAX_CAP">최대 개수 상한 (예: 자격증 최대 2개)</option>
                            <option value="HIGHEST">그룹 내 최고 1개만 적용</option>
                            <option value="SUM">전체 합산</option>
                        </select>
                    </div>
                    <div>
                        <label class="block text-xs font-bold text-slate-700 mb-2">영역별 상한 점수</label>
                        <input type="number" x-model.number="maxScore" class="w-full bg-slate-50 border border-slate-300 rounded-lg px-4 py-3 text-sm text-slate-900 focus:outline-none focus:border-red-600">
                    </div>
                </div>

                <div class="border-t border-slate-200 pt-6 mb-6">
                    <h3 class="font-bold text-sm text-slate-800 mb-3">보유 자격 및 우대사항</h3>
                    <div class="flex gap-3 mb-4">
                        <input type="text" x-model="newItemName" placeholder="항목명 (예: 정보처리기사)" class="flex-1 bg-slate-50 border border-slate-300 rounded-lg px-4 py-2.5 text-sm">
                        <input type="number" x-model.number="newItemScore" placeholder="점수" class="w-32 bg-slate-50 border border-slate-300 rounded-lg px-4 py-2.5 text-sm">
                        <button @click="addItem" class="bg-slate-800 hover:bg-slate-900 text-white px-5 py-2.5 rounded-lg text-sm font-bold transition">항목 추가</button>
                    </div>

                    <div class="space-y-2">
                        <template x-for="(item, idx) in items" :key="idx">
                            <div class="flex items-center justify-between bg-slate-50 border border-slate-200 px-4 py-3 rounded-lg text-sm">
                                <span class="font-semibold text-slate-800" x-text="item.name + ' (' + item.score + '점)'"></span>
                                <button @click="removeItem(idx)" class="text-slate-400 hover:text-red-600"><i class="fa-solid fa-trash"></i></button>
                            </div>
                        </template>
                    </div>
                </div>

                <button @click="evaluate" class="w-full bg-red-600 hover:bg-red-700 text-white font-bold py-3.5 rounded-xl text-sm transition shadow-md shadow-red-600/20">
                    가산점 계산 및 예외 규칙 검증 실행
                </button>

                <!-- Result Box -->
                <div class="mt-6 p-6 bg-slate-50 border border-slate-200 rounded-xl space-y-4" x-show="result" x-transition>
                    <div class="flex items-center justify-between border-b border-slate-200 pb-3">
                        <span class="font-bold text-slate-700">예상 최종 가산점 결과</span>
                        <span class="text-xl font-black text-red-600" x-text="(result?.total_score || 0) + '점'"></span>
                    </div>
                    <div x-show="result?.applied?.length">
                        <p class="text-xs font-bold text-emerald-700 mb-1">적용된 항목:</p>
                        <ul class="list-disc pl-5 text-xs text-slate-700 space-y-1">
                            <template x-for="item in result.applied">
                                <li x-text="item.name + ' (' + item.score + '점)'"></li>
                            </template>
                        </ul>
                    </div>
                    <div x-show="result?.excluded?.length">
                        <p class="text-xs font-bold text-rose-700 mb-1">제외된 항목 (상한 및 중복 규칙):</p>
                        <ul class="list-disc pl-5 text-xs text-slate-500 space-y-1">
                            <template x-for="item in result.excluded">
                                <li x-text="item.name + ' — ' + item.reason"></li>
                            </template>
                        </ul>
                    </div>
                </div>
            </div>
        </div>

        <!-- Tab 3: Revisions -->
        <div x-show="currentTab === 'revisions'" class="space-y-6">
            <div class="bg-white border border-slate-200 rounded-xl p-8 shadow-sm">
                <h2 class="text-xl font-bold text-slate-900 mb-2">정정공고 전후 비교</h2>
                <p class="text-sm text-slate-600 mb-6">마감일, 시험과목 등이 변경된 공고의 정정 전후 이력을 정확하게 비교합니다.</p>
                
                <div class="space-y-4">
                    <template x-for="rev in revisions" :key="rev.revision_id">
                        <div class="border border-red-200 bg-red-50/40 rounded-xl p-6 space-y-3">
                            <div class="flex items-center justify-between">
                                <span class="px-2.5 py-1 bg-red-600 text-white rounded text-xs font-bold" x-text="rev.institution"></span>
                                <span class="text-xs text-slate-500 font-semibold" x-text="'정정일시: ' + rev.revision_date"></span>
                            </div>
                            <h3 class="font-bold text-slate-900" x-text="rev.title"></h3>
                            <div class="grid grid-cols-1 md:grid-cols-2 gap-4 bg-white p-4 rounded-lg border border-red-100 text-sm">
                                <div>
                                    <span class="text-xs font-bold text-slate-400 block mb-1">변경 전 (<span x-text="rev.target_field"></span>)</span>
                                    <span class="text-rose-600 font-bold line-through" x-text="rev.old_value"></span>
                                </div>
                                <div>
                                    <span class="text-xs font-bold text-slate-400 block mb-1">변경 후 (<span x-text="rev.target_field"></span>)</span>
                                    <span class="text-emerald-600 font-bold" x-text="rev.new_value"></span>
                                </div>
                            </div>
                        </div>
                    </template>
                </div>
            </div>
        </div>

    </main>

    <!-- Footer -->
    <footer class="bg-white border-t border-slate-200 py-8 mt-16 text-center text-xs text-slate-500">
        <p class="font-semibold text-slate-700 mb-1">공공기관 채용공고·가산점 플랫폼 (모하지 스타일 벤치마킹)</p>
        <p>&copy; 2026 고용정보원 연합 협력 산출물 · All rights reserved.</p>
    </footer>

    <script>
        function portalApp() {
            return {
                currentTab: 'jobs',
                keyword: '',
                jobs: [],
                revisions: [],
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
                async fetchRevisions() {
                    let res = await fetch('/api/revisions');
                    this.revisions = await res.json();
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
                    this.fetchRevisions();
                }
            }
        }
    </script>
</body>
</html>
    """
