import sqlite3
import json
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from typing import List, Optional
from rule_engine import BonusRuleEngine

app = FastAPI(title="대한민국 공공기관 채용정보 및 가산점 포털")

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
<html lang="ko" class="h-full scroll-smooth">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>대한민국 공공기관 채용정보 · 가산점 및 정정공고 포털</title>
    <script src="https://cdn.jsdelivr.net/npm/alpinejs@3.x.x/dist/cdn.min.js" defer></script>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');
        body { font-family: 'Pretendard', sans-serif; }
        .section-flow { min-height: 100vh; display: flex; flex-direction: column; justify-content: center; position: relative; }
        html { scroll-behavior: smooth; }
        .fade-in-up {
            animation: fadeInUp 0.8s cubic-bezier(0.16, 1, 0.3, 1) forwards;
        }
        @keyframes fadeInUp {
            from { opacity: 0; transform: translateY(30px); }
            to { opacity: 1; transform: translateY(0); }
        }
    </style>
</head>
<body class="bg-slate-50 text-slate-900 antialiased selection:bg-blue-600 selection:text-white" x-data="portalApp()">
    
    <!-- Top Fixed Navigation with Smooth Blur -->
    <header class="bg-white/80 backdrop-blur-xl border-b border-slate-200/80 fixed top-0 left-0 right-0 z-50 transition-all duration-300">
        <div class="max-w-7xl mx-auto px-6 h-20 flex items-center justify-between">
            <div class="flex items-center space-x-4">
                <div class="bg-gradient-to-br from-blue-700 to-indigo-900 text-white font-extrabold text-base px-3.5 py-2 rounded-2xl shadow-lg shadow-blue-600/20 flex items-center gap-2 transform hover:scale-105 transition duration-300">
                    <i class="fa-solid fa-landmark text-blue-300"></i> 공공인재포털
                </div>
                <div>
                    <h1 class="text-sm font-bold text-slate-900">공공기관 채용정보 · 가산점 검증 플랫폼</h1>
                    <p class="text-[11px] text-slate-500 font-medium">고용정보원 연합 공식 아카이브</p>
                </div>
            </div>
            <nav class="hidden md:flex space-x-2 font-semibold text-sm">
                <a href="#hero" class="px-4 py-2 rounded-xl text-slate-600 hover:text-blue-600 hover:bg-blue-50/50 transition duration-300">홈 소개</a>
                <a href="#jobs" class="px-4 py-2 rounded-xl text-slate-600 hover:text-blue-600 hover:bg-blue-50/50 transition duration-300">채용공고 검색</a>
                <a href="#calculator" class="px-4 py-2 rounded-xl text-slate-600 hover:text-blue-600 hover:bg-blue-50/50 transition duration-300">가산점 계산기</a>
                <a href="#revisions" class="px-4 py-2 rounded-xl text-slate-600 hover:text-blue-600 hover:bg-blue-50/50 transition duration-300">정정공고 비교</a>
            </nav>
        </div>
    </header>

    <!-- Section 1: Hero Cover -->
    <section id="hero" class="section-flow relative bg-gradient-to-br from-[#0F172A] via-[#1E293B] to-[#1E3A8A] text-white pt-24 px-6 overflow-hidden">
        <div class="absolute -top-32 -right-32 w-[500px] h-[500px] rounded-full bg-blue-500/10 blur-3xl pointer-events-none animate-pulse"></div>
        <div class="absolute -bottom-32 -left-32 w-[500px] h-[500px] rounded-full bg-indigo-500/10 blur-3xl pointer-events-none"></div>

        <div class="max-w-7xl mx-auto w-full grid grid-cols-1 lg:grid-cols-12 gap-12 items-center py-16 z-10 fade-in-up">
            <div class="lg:col-span-7 space-y-6">
                <div class="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-blue-500/20 text-blue-300 border border-blue-400/30 text-xs font-semibold backdrop-blur-md shadow-lg">
                    <i class="fa-solid fa-shield-halved"></i> 투명하고 공정한 공공기관 채용 정보 솔루션
                </div>
                <h2 class="text-4xl md:text-5xl font-black tracking-tight leading-tight">
                    공고 검색부터 가산점 계산, <br><span class="text-transparent bg-clip-text bg-gradient-to-r from-blue-400 to-indigo-300">정정공고 추적까지</span> 자연스럽게.
                </h2>
                <p class="text-slate-300 text-base md:text-lg leading-relaxed max-w-2xl font-light">
                    중앙 및 지방공기업 채용 정보와 기관별 복잡한 가산점 규칙을 정확한 규칙 엔진으로 시뮬레이션하고, 원문 변경 이력을 완벽하게 비교하세요.
                </p>
                <div class="flex gap-4 pt-4">
                    <a href="#jobs" class="bg-blue-600 hover:bg-blue-500 text-white font-bold px-7 py-4 rounded-2xl text-sm transition-all duration-300 shadow-xl shadow-blue-600/30 transform hover:-translate-y-1">
                        채용공고 바로가기 <i class="fa-solid fa-arrow-down ml-2"></i>
                    </a>
                    <a href="#calculator" class="bg-white/10 hover:bg-white/20 text-white font-bold px-7 py-4 rounded-2xl text-sm transition-all duration-300 border border-white/20 backdrop-blur-md transform hover:-translate-y-1">
                        가산점 계산하기
                    </a>
                </div>
            </div>
            <div class="lg:col-span-5">
                <div class="bg-white/10 backdrop-blur-2xl border border-white/20 rounded-3xl p-8 shadow-2xl space-y-6 transform hover:scale-[1.02] transition duration-500">
                    <div class="flex items-center justify-between border-b border-white/10 pb-4">
                        <span class="text-xs font-bold text-blue-200">실시간 연동 현황 요약</span>
                        <span class="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-ping"></span>
                    </div>
                    <div class="grid grid-cols-2 gap-4 text-center">
                        <div class="bg-white/5 p-6 rounded-2xl border border-white/10">
                            <span class="block text-3xl font-black text-white" x-text="jobs.length">0</span>
                            <span class="text-xs text-slate-300 mt-1 block">활성 채용공고 수</span>
                        </div>
                        <div class="bg-white/5 p-6 rounded-2xl border border-white/10">
                            <span class="block text-3xl font-black text-amber-300">1건</span>
                            <span class="text-xs text-slate-300 mt-1 block">핵심 정정공고 추적</span>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </section>

    <!-- Section 2: Job Listings & Search -->
    <section id="jobs" class="section-flow bg-white py-20 px-6 border-b border-slate-200">
        <div class="max-w-7xl mx-auto w-full space-y-8">
            <div class="text-center space-y-2">
                <span class="text-xs font-bold text-blue-600 uppercase tracking-widest bg-blue-50 px-3.5 py-1.5 rounded-full border border-blue-200">01. Recruitment Notice</span>
                <h2 class="text-3xl font-black text-slate-900">공공기관 채용공고 통합조회</h2>
                <p class="text-sm text-slate-500">기관명, 직무, 키워드로 공고를 탐색하고 상세 접수 마감일을 확인하세요.</p>
            </div>

            <!-- Search Bar -->
            <div class="max-w-3xl mx-auto bg-slate-50 border border-slate-300 rounded-2xl p-4 shadow-sm flex gap-3 transform transition duration-300 focus-within:ring-2 focus-within:ring-blue-500 focus-within:bg-white">
                <div class="relative flex-1">
                    <span class="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none text-slate-400">
                        <i class="fa-solid fa-search"></i>
                    </span>
                    <input type="text" x-model="keyword" @input.debounce.300ms="fetchJobs" placeholder="기관명 또는 공고명을 입력하세요 (예: 한국고용정보원, 한국전력기술)" 
                        class="w-full bg-transparent pl-11 pr-4 py-3 text-sm text-slate-900 placeholder-slate-400 focus:outline-none">
                </div>
            </div>

            <!-- Table -->
            <div class="max-w-5xl mx-auto bg-white border border-slate-200 rounded-3xl shadow-xl overflow-hidden transition duration-500 hover:shadow-2xl">
                <div class="px-8 py-5 border-b border-slate-200 bg-slate-50/80 flex justify-between items-center">
                    <span class="font-bold text-sm text-slate-800">모집 공고 목록</span>
                    <span class="text-xs text-slate-500 font-semibold" x-text="'총 ' + jobs.length + '건'"></span>
                </div>
                <div class="overflow-x-auto">
                    <table class="w-full text-left border-collapse">
                        <thead>
                            <tr class="bg-slate-100/70 text-xs font-bold text-slate-600 border-b border-slate-200">
                                <th class="py-4 px-8">기관명</th>
                                <th class="py-4 px-8">공고명 및 모집 분야</th>
                                <th class="py-4 px-8">지역</th>
                                <th class="py-4 px-8">접수 마감일</th>
                                <th class="py-4 px-8 text-center">원문</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-200 text-sm font-medium">
                            <template x-for="job in jobs" :key="job.notice_id">
                                <tr class="hover:bg-blue-50/40 transition duration-300">
                                    <td class="py-5 px-8">
                                        <span class="px-3 py-1 bg-slate-100 text-slate-700 rounded-lg text-xs font-bold border" x-text="job.institution"></span>
                                    </td>
                                    <td class="py-5 px-8 text-slate-900">
                                        <div class="flex items-center gap-2">
                                            <span class="font-bold" x-text="job.title"></span>
                                            <span x-show="job.notice_id === 'JOB-003'" class="px-2 py-0.5 bg-amber-100 text-amber-800 font-bold rounded text-[10px] border border-amber-300 animate-pulse">정정</span>
                                        </div>
                                    </td>
                                    <td class="py-5 px-8 text-slate-600 text-xs font-bold" x-text="job.region"></td>
                                    <td class="py-5 px-8 text-rose-600 font-bold text-xs" x-text="job.deadline"></td>
                                    <td class="py-5 px-8 text-center">
                                        <a :href="job.original_url" target="_blank" class="px-4 py-2 bg-slate-900 hover:bg-blue-600 text-white rounded-xl text-xs font-bold transition duration-300 shadow-sm transform hover:scale-105 inline-block">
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
    </section>

    <!-- Section 3: Bonus Calculator -->
    <section id="calculator" class="section-flow bg-slate-100/70 py-20 px-6 border-b border-slate-200">
        <div class="max-w-5xl mx-auto w-full space-y-8">
            <div class="text-center space-y-2">
                <span class="text-xs font-bold text-indigo-600 uppercase tracking-widest bg-indigo-50 px-3.5 py-1.5 rounded-full border border-indigo-200">02. Bonus Points Calculator</span>
                <h2 class="text-3xl font-black text-slate-900">가산점 동적 계산기</h2>
                <p class="text-sm text-slate-500">기관별 상한선, 최고 1개 적용, 중복 제외 규칙을 적용하여 예상 점수를 검증하세요.</p>
            </div>

            <div class="bg-white border border-slate-200 rounded-3xl p-10 shadow-xl space-y-6 transition duration-500 hover:shadow-2xl">
                <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div>
                        <label class="block text-xs font-bold text-slate-700 mb-2">가산점 적용 규칙 유형</label>
                        <select x-model="calcType" class="w-full bg-slate-50 border border-slate-300 rounded-2xl px-4 py-3.5 text-sm text-slate-900 focus:outline-none focus:border-blue-600 font-semibold transition">
                            <option value="MAX_CAP">최대 개수 상한 (예: 자격증 최대 2개)</option>
                            <option value="HIGHEST">그룹 내 최고 1개만 적용</option>
                            <option value="SUM">전체 합산</option>
                        </select>
                    </div>
                    <div>
                        <label class="block text-xs font-bold text-slate-700 mb-2">영역별 상한 점수 (Max Score)</label>
                        <input type="number" x-model.number="maxScore" class="w-full bg-slate-50 border border-slate-300 rounded-2xl px-4 py-3.5 text-sm text-slate-900 focus:outline-none focus:border-blue-600 font-semibold transition">
                    </div>
                </div>

                <div class="border-t border-slate-200 pt-6">
                    <h4 class="font-bold text-sm text-slate-800 mb-3">보유 자격 및 우대사항 입력</h4>
                    <div class="flex gap-3 mb-4">
                        <input type="text" x-model="newItemName" placeholder="항목명 (예: 정보처리기사)" class="flex-1 bg-slate-50 border border-slate-300 rounded-2xl px-4 py-3 text-sm font-medium transition focus:bg-white">
                        <input type="number" x-model.number="newItemScore" placeholder="점수" class="w-32 bg-slate-50 border border-slate-300 rounded-2xl px-4 py-3 text-sm font-medium transition focus:bg-white">
                        <button @click="addItem" class="bg-blue-600 hover:bg-blue-700 text-white px-7 py-3 rounded-2xl text-sm font-bold transition duration-300 shadow-md transform hover:scale-105">추가</button>
                    </div>

                    <div class="space-y-2 max-h-48 overflow-y-auto pr-1">
                        <template x-for="(item, idx) in items" :key="idx">
                            <div class="flex items-center justify-between bg-slate-50 border border-slate-200 px-5 py-3 rounded-2xl text-sm font-semibold transition duration-300 hover:bg-slate-100">
                                <span class="text-slate-800" x-text="item.name + ' (' + item.score + '점)'"></span>
                                <button @click="removeItem(idx)" class="text-slate-400 hover:text-rose-600 transition"><i class="fa-solid fa-trash-can"></i></button>
                            </div>
                        </template>
                    </div>
                </div>

                <button @click="evaluate" class="w-full bg-slate-900 hover:bg-blue-600 text-white font-extrabold py-4 rounded-2xl text-sm transition duration-300 shadow-lg transform hover:-translate-y-0.5">
                    가산점 규칙 검증 및 최종 점수 계산 실행
                </button>

                <!-- Result Box -->
                <div class="p-6 bg-slate-50 border border-slate-200 rounded-2xl space-y-4 transition-all duration-500" x-show="result" x-transition>
                    <div class="flex items-center justify-between border-b border-slate-200 pb-3">
                        <span class="font-bold text-slate-700">예상 최종 가산점</span>
                        <span class="text-2xl font-black text-blue-600" x-text="(result?.total_score || 0) + '점'"></span>
                    </div>
                    <div x-show="result?.applied?.length">
                        <p class="text-xs font-bold text-emerald-700 mb-1"><i class="fa-solid fa-check mr-1"></i> 적용된 항목:</p>
                        <ul class="list-disc pl-5 text-xs text-slate-700 space-y-1 font-semibold">
                            <template x-for="item in result.applied">
                                <li x-text="item.name + ' (' + item.score + '점)'"></li>
                            </template>
                        </ul>
                    </div>
                    <div x-show="result?.excluded?.length">
                        <p class="text-xs font-bold text-rose-700 mb-1"><i class="fa-solid fa-xmark mr-1"></i> 제외된 항목 (상한/중복 사유):</p>
                        <ul class="list-disc pl-5 text-xs text-slate-500 space-y-1">
                            <template x-for="item in result.excluded">
                                <li x-text="item.name + ' — ' + item.reason"></li>
                            </template>
                        </ul>
                    </div>
                </div>
            </div>
        </div>
    </section>

    <!-- Section 4: Revisions Comparison -->
    <section id="revisions" class="section-flow bg-white py-20 px-6">
        <div class="max-w-5xl mx-auto w-full space-y-8">
            <div class="text-center space-y-2">
                <span class="text-xs font-bold text-amber-600 uppercase tracking-widest bg-amber-50 px-3.5 py-1.5 rounded-full border border-amber-200">03. Revision Tracking</span>
                <h2 class="text-3xl font-black text-slate-900">공고 정정 전후 비교</h2>
                <p class="text-sm text-slate-500">시험과목 및 자격 요건 변경 이력을 원문과 대조하여 투명하게 제공합니다.</p>
            </div>

            <div class="space-y-6">
                <template x-for="rev in revisions" :key="rev.revision_id">
                    <div class="border border-amber-200 bg-amber-50/40 rounded-3xl p-8 shadow-lg space-y-4 transition duration-500 hover:shadow-2xl hover:border-amber-300">
                        <div class="flex items-center justify-between">
                            <span class="px-3.5 py-1.5 bg-amber-600 text-white rounded-xl text-xs font-bold" x-text="rev.institution"></span>
                            <span class="text-xs text-slate-500 font-semibold" x-text="'정정 공고일: ' + rev.revision_date"></span>
                        </div>
                        <h4 class="font-bold text-slate-900 text-lg" x-text="rev.title"></h4>
                        <div class="grid grid-cols-1 md:grid-cols-2 gap-6 bg-white p-6 rounded-2xl border border-amber-200/60 shadow-sm text-sm">
                            <div class="p-4 bg-rose-50/50 rounded-xl border border-rose-100">
                                <span class="text-xs font-bold text-rose-600 block mb-1">변경 전 (<span x-text="rev.target_field"></span>)</span>
                                <span class="text-rose-900 font-bold line-through text-lg" x-text="rev.old_value"></span>
                            </div>
                            <div class="p-4 bg-emerald-50/50 rounded-xl border border-emerald-100">
                                <span class="text-xs font-bold text-emerald-600 block mb-1">변경 후 (<span x-text="rev.target_field"></span>)</span>
                                <span class="text-emerald-900 font-extrabold text-lg" x-text="rev.new_value"></span>
                            </div>
                        </div>
                    </div>
                </template>
            </div>
        </div>
    </section>

    <!-- Footer -->
    <footer class="bg-slate-900 text-slate-400 py-12 text-center text-xs">
        <div class="max-w-7xl mx-auto px-6 space-y-3">
            <p class="font-bold text-white text-sm">대한민국 공공기관 채용정보 및 가산점 포털시스템</p>
            <p>고용정보원 연합 협력 프로젝트 · 투명하고 공정한 채용 정보를 제공합니다.</p>
            <p class="text-slate-500">&copy; 2026 Public Recruitment Portal. All rights reserved.</p>
        </div>
    </footer>

    <script>
        function portalApp() {
            return {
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
