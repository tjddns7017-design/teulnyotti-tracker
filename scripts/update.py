#!/usr/bin/env python3
"""Daily updater for 여의도 주식현인 '틀뇨띠' return tracker.

Fetches latest KRX closing prices from Naver Finance and recent notice posts
from Naver Cafe '주식챠트교육' (orange1dt1z), then regenerates:
  - data/teulnyotti_returns.csv
  - data/latest.json
  - data/recent_notices.json
  - docs/index.html
  - README.md
"""

from __future__ import annotations

import ast
import csv
import datetime
import html
import json
import pathlib
import sys
import urllib.request

KST = datetime.timezone(datetime.timedelta(hours=9))
ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"

CAFE_ID = 31799356
CAFE_URL_SLUG = "orange1dt1z"
PAGES_URL = "https://tjddns7017-design.github.io/teulnyotti-tracker/"

HEADERS_FINANCE = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}
HEADERS_CAFE = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"
}

NOTICE_KEYWORDS = (
    "매수",
    "추천",
    "목표",
    "손절",
    "베팅",
    "신호",
    "바닥",
    "매도",
    "분할",
    "분활",
)


def fetch_krx_history(code: str, start_yyyymmdd: str, end_yyyymmdd: str) -> dict[str, dict[str, int]]:
    """Fetch daily OHLCV from Naver Finance siseJson API."""
    url = (
        f"https://api.finance.naver.com/siseJson.naver"
        f"?symbol={code}&requestType=1&startTime={start_yyyymmdd}&endTime={end_yyyymmdd}&timeframe=day"
    )
    req = urllib.request.Request(url, headers=HEADERS_FINANCE)
    with urllib.request.urlopen(req, timeout=15) as resp:
        text = resp.read().decode("utf-8").strip()
    parsed = ast.literal_eval(text)
    rows: dict[str, dict[str, int]] = {}
    for row in parsed[1:]:
        if len(row) >= 5 and row[0]:
            date_str = str(row[0]).strip()
            rows[date_str] = {
                "open": int(row[1]),
                "high": int(row[2]),
                "low": int(row[3]),
                "close": int(row[4]),
            }
    return rows


def fetch_recent_notices(max_pages: int = 2) -> list[dict]:
    """Fetch recent notice articles from Naver Cafe orange1dt1z."""
    notices: list[dict] = []
    seen_ids: set[int] = set()
    for page in range(1, max_pages + 1):
        url = (
            f"https://apis.naver.com/cafe-web/cafe2/ArticleListV3dot1.json"
            f"?search.clubid={CAFE_ID}&search.queryType=lastArticle&search.page={page}&search.perPage=50"
        )
        req = urllib.request.Request(url, headers=HEADERS_CAFE)
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        articles = payload.get("message", {}).get("result", {}).get("articleList", [])
        for a in articles:
            aid = a.get("articleId")
            if not aid or aid in seen_ids:
                continue
            if not a.get("noticeType") or a.get("writerNickname") != "cc8":
                continue
            subject = (a.get("subject") or "").strip()
            if not any(k in subject for k in NOTICE_KEYWORDS):
                continue
            seen_ids.add(aid)
            ts = (a.get("writeDateTimestamp") or 0) / 1000
            dt_str = (
                datetime.datetime.fromtimestamp(ts, KST).strftime("%Y-%m-%d %H:%M")
                if ts
                else ""
            )
            notices.append(
                {
                    "articleId": aid,
                    "date": dt_str,
                    "subject": subject,
                    "readCount": a.get("readCount", 0),
                    "commentCount": a.get("commentCount", 0),
                    "url": f"https://m.cafe.naver.com/ca-fe/web/cafes/{CAFE_ID}/articles/{aid}",
                }
            )
    notices.sort(key=lambda x: x["articleId"], reverse=True)
    return notices[:35]


def find_trading_date(history: dict[str, dict[str, int]], yyyymmdd: str) -> str | None:
    """Return exact trading date or next available trading date >= yyyymmdd."""
    if yyyymmdd in history:
        return yyyymmdd
    dates = sorted(history.keys())
    for d in dates:
        if d >= yyyymmdd:
            return d
    return dates[-1] if dates else None


def fmt_date(yyyymmdd: str) -> str:
    if len(yyyymmdd) == 8 and yyyymmdd.isdigit():
        return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:8]}"
    return yyyymmdd


def fmt_num(n: int | float | None) -> str:
    if n is None:
        return "-"
    return f"{int(round(n)):,}"


def fmt_pct(p: float | None) -> str:
    if p is None:
        return "미체결"
    sign = "+" if p > 0 else ""
    return f"{sign}{p:.2f}%"


def generate_html(payload: dict) -> str:
    """Generate self-contained interactive HTML dashboard for GitHub Pages."""
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>틀뇨띠 수익률 조사표 · 매일 21시 자동 업데이트</title>
  <style>
    :root {{
      --bg: #0b0f17;
      --card: #111827;
      --card-hover: #1a2234;
      --border: #1f2937;
      --fg: #f3f4f6;
      --muted: #9ca3af;
      --primary: #3b82f6;
      --primary-fg: #ffffff;
      --secondary: #1e293b;
      --secondary-fg: #cbd5e1;
      --success: #22c55e;
      --error: #ef4444;
      --badge-bg: #1e3a5f;
      --badge-fg: #93c5fd;
    }}
    :root.light {{
      --bg: #f8fafc;
      --card: #ffffff;
      --card-hover: #f1f5f9;
      --border: #e2e8f0;
      --fg: #0f172a;
      --muted: #64748b;
      --primary: #2563eb;
      --primary-fg: #ffffff;
      --secondary: #e2e8f0;
      --secondary-fg: #334155;
      --success: #16a34a;
      --error: #dc2626;
      --badge-bg: #dbeafe;
      --badge-fg: #1d4ed8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 20px 16px 40px;
      background: var(--bg);
      color: var(--fg);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans KR", sans-serif;
      font-size: 14px;
      line-height: 1.5;
    }}
    .container {{ max-width: 1240px; margin: 0 auto; display: flex; flex-direction: column; gap: 20px; }}
    header {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 14px;
      padding-bottom: 16px; border-bottom: 1px solid var(--border);
    }}
    .badges {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 6px; }}
    .badge {{
      display: inline-flex; align-items: center; padding: 2px 8px; border-radius: 6px;
      font-size: 12px; font-weight: 600; background: var(--badge-bg); color: var(--badge-fg);
    }}
    .muted {{ color: var(--muted); font-size: 12px; }}
    h1 {{ margin: 0; font-size: 24px; letter-spacing: -0.02em; }}
    .subtitle {{ margin: 4px 0 0; color: var(--muted); font-size: 13px; }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    button, select, input {{
      font-family: inherit; font-size: 12px; color: var(--fg);
    }}
    .btn {{
      padding: 7px 12px; border-radius: 7px; border: 1px solid var(--border);
      background: var(--card); color: var(--fg); font-weight: 500; cursor: pointer;
    }}
    .btn:hover {{ background: var(--card-hover); }}
    .btn-primary {{ background: var(--primary); color: var(--primary-fg); border-color: var(--primary); }}
    .btn-primary:hover {{ opacity: 0.9; background: var(--primary); }}

    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; }}
    .card {{
      background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px;
    }}
    .kpi-label {{ font-size: 12px; color: var(--muted); }}
    .kpi-val {{ font-size: 22px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
    .kpi-sub {{ font-size: 12px; color: var(--muted); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}

    .tabs {{ display: flex; gap: 8px; border-bottom: 1px solid var(--border); padding-bottom: 10px; }}
    .tab-btn {{
      padding: 6px 14px; border-radius: 7px; border: 1px solid transparent;
      background: transparent; color: var(--muted); font-weight: 600; font-size: 13px; cursor: pointer;
    }}
    .tab-btn.active {{ background: var(--primary); color: var(--primary-fg); }}
    .tab-btn:not(.active):hover {{ background: var(--card); color: var(--fg); }}

    .table-card {{
      background: var(--card); border: 1px solid var(--border); border-radius: 10px; overflow: hidden;
    }}
    .toolbar {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px;
      padding: 12px 16px; border-bottom: 1px solid var(--border);
    }}
    .filter-group {{ display: flex; gap: 6px; }}
    .filter-btn {{
      padding: 5px 10px; border-radius: 6px; border: none; background: transparent;
      color: var(--muted); font-weight: 600; cursor: pointer;
    }}
    .filter-btn.active {{ background: var(--primary); color: var(--primary-fg); }}
    .filter-btn:not(.active):hover {{ background: var(--secondary); color: var(--fg); }}
    .controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    .input-ctrl {{
      padding: 6px 10px; border-radius: 6px; border: 1px solid var(--border); background: var(--bg);
    }}
    .table-wrap {{ width: 100%; overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; min-width: 880px; }}
    th {{
      text-align: left; font-size: 12px; font-weight: 600; color: var(--muted);
      padding: 10px 12px; background: var(--bg); border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }}
    th.num, td.num {{ text-align: right; }}
    td {{
      padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top;
      font-variant-numeric: tabular-nums;
    }}
    tbody tr:hover {{ background: var(--card-hover); }}
    .stock-name {{ font-weight: 600; }}
    .stock-meta {{ display: flex; align-items: center; gap: 6px; margin-top: 3px; }}
    .pill {{
      font-size: 11px; padding: 1px 6px; border-radius: 4px;
      background: var(--secondary); color: var(--secondary-fg);
    }}
    .pill-pending {{ background: transparent; border: 1px solid var(--border); color: var(--muted); }}
    .code {{ font-family: ui-monospace, SFMono-Regular, monospace; font-size: 11px; color: var(--muted); }}
    .cell-edit {{
      background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 3px 6px;
      color: var(--fg); font-variant-numeric: tabular-nums;
    }}
    .cell-edit:hover, .cell-edit:focus {{ background: var(--bg); border-color: var(--border); outline: none; }}
    .cell-num {{ width: 108px; text-align: right; font-family: ui-monospace, SFMono-Regular, monospace; font-size: 13px; }}
    .cell-date {{ width: 98px; }}
    .cell-note {{ width: 100%; min-width: 220px; color: var(--muted); }}
    .cell-note:focus {{ color: var(--fg); }}
    .pos {{ color: var(--success); font-weight: 700; }}
    .neg {{ color: var(--error); font-weight: 700; }}
    .flat {{ color: var(--fg); font-weight: 600; }}

    .notice-list {{ display: flex; flex-direction: column; }}
    .notice-item {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px;
      padding: 12px 16px; border-bottom: 1px solid var(--border); text-decoration: none; color: var(--fg);
    }}
    .notice-item:hover {{ background: var(--card-hover); }}
    .notice-title {{ font-weight: 500; }}
    .notice-meta {{ font-size: 12px; color: var(--muted); white-space: nowrap; }}

    .hidden {{ display: none !important; }}
    .add-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }}
    .field {{ display: flex; flex-direction: column; gap: 4px; }}
    .field label {{ font-size: 12px; color: var(--muted); }}
    footer {{ font-size: 12px; color: var(--muted); }}
    footer ul {{ margin: 6px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 4px; }}
    footer a {{ color: var(--primary); text-decoration: none; }}
    footer a:hover {{ text-decoration: underline; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <div class="badges">
          <span id="badgeMarketDate" class="badge">기준일 로딩중</span>
          <span id="badgeUpdatedAt" class="muted"></span>
        </div>
        <h1>여의도 주식현인 '틀뇨띠' 수익률 조사표</h1>
        <p class="subtitle">
          네이버 카페 '주식챠트교육' (orange1dt1z) 공지글 기준 · 매일 21:00 KST GitHub Actions 자동 업데이트
        </p>
      </div>
      <div class="actions">
        <button id="btnAddToggle" class="btn btn-primary">+ 시뮬레이션 픽 추가</button>
        <button id="btnExportCsv" class="btn">CSV 다운로드</button>
        <button id="btnTheme" class="btn">테마 전환</button>
        <button id="btnReset" class="btn">원본 복원</button>
      </div>
    </header>

    <section class="kpis">
      <div class="card">
        <div class="kpi-label">추적 항목</div>
        <div id="kpiCount" class="kpi-val">-</div>
        <div id="kpiSubCount" class="kpi-sub">-</div>
      </div>
      <div class="card">
        <div class="kpi-label">체결 종목 평균 수익률</div>
        <div id="kpiAvgReturn" class="kpi-val">-</div>
        <div id="kpiWinRate" class="kpi-sub">-</div>
      </div>
      <div class="card">
        <div class="kpi-label">최고 수익 종목</div>
        <div id="kpiBest" class="kpi-val">-</div>
        <div id="kpiBestLabel" class="kpi-sub">-</div>
      </div>
      <div class="card">
        <div class="kpi-label">최저 수익 종목</div>
        <div id="kpiWorst" class="kpi-val">-</div>
        <div id="kpiWorstLabel" class="kpi-sub">-</div>
      </div>
    </section>

    <section id="addFormPanel" class="card hidden">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
        <strong>시뮬레이션 픽 추가 (로컬 브라우저 저장)</strong>
        <button id="btnCloseForm" class="btn">닫기</button>
      </div>
      <form id="addPickForm" class="add-grid">
        <div class="field"><label>종목명 *</label><input id="inName" class="input-ctrl" required placeholder="예: 현대차" /></div>
        <div class="field"><label>상태</label>
          <select id="inStatus" class="input-ctrl">
            <option value="filled">매수 체결</option>
            <option value="pending">목표가 대기</option>
          </select>
        </div>
        <div class="field"><label>매수일</label><input id="inDate" type="date" class="input-ctrl" /></div>
        <div class="field"><label>매수가 (원) *</label><input id="inBuyPrice" type="number" min="1" step="10" required class="input-ctrl" /></div>
        <div class="field"><label>현재가 (원) *</label><input id="inCurrPrice" type="number" min="1" step="10" required class="input-ctrl" /></div>
        <div class="field"><label>예상 매도가 (원)</label><input id="inTargetSell" type="number" min="1" step="10" class="input-ctrl" /></div>
        <div class="field" style="grid-column: 1 / -1;"><label>비고 (출처·근거)</label><input id="inNote" class="input-ctrl" placeholder="공지 번호 및 근거 입력" /></div>
        <div style="grid-column: 1 / -1; display:flex; justify-content:flex-end;">
          <button type="submit" class="btn btn-primary">표에 추가</button>
        </div>
      </form>
    </section>

    <div class="tabs">
      <button id="tabReturns" class="tab-btn active">수익률 조사표</button>
      <button id="tabNotices" class="tab-btn">최근 카페 주요 공지 피드</button>
    </div>

    <section id="panelReturns" class="table-card">
      <div class="toolbar">
        <div class="filter-group">
          <button data-filter="all" class="filter-btn active">전체</button>
          <button data-filter="filled" class="filter-btn">매수 체결</button>
          <button data-filter="pending" class="filter-btn">가격 대기 (미체결)</button>
        </div>
        <div class="controls">
          <input id="searchInput" class="input-ctrl" placeholder="종목명·비고 검색..." />
          <select id="sortSelect" class="input-ctrl">
            <option value="return_desc">수익률 높은순</option>
            <option value="return_asc">수익률 낮은순</option>
            <option value="date_desc">최신 매수일순</option>
            <option value="date_asc">오래된 매수일순</option>
          </select>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>종목명</th>
              <th>매수일</th>
              <th class="num">매수가 / 목표가</th>
              <th class="num">현재가</th>
              <th class="num">수익률 / 괴리율</th>
              <th class="num">예상 매도가</th>
              <th>비고 (출처·근거)</th>
            </tr>
          </thead>
          <tbody id="tableBody"></tbody>
        </table>
      </div>
    </section>

    <section id="panelNotices" class="table-card hidden">
      <div class="toolbar">
        <strong>최근 카페장(cc8) 매수·추천·목표·손절 관련 공지</strong>
        <a href="https://m.cafe.naver.com/ca-fe/{CAFE_URL_SLUG}" target="_blank" rel="noopener" style="color:var(--primary);font-size:12px;text-decoration:none;">
          네이버 카페 바로가기 ↗
        </a>
      </div>
      <div id="noticeList" class="notice-list"></div>
    </section>

    <footer class="card">
      <strong style="color:var(--fg);">조사 기준 및 자동화 안내</strong>
      <ul>
        <li>매일 <strong>21:00 KST (12:00 UTC)</strong>에 GitHub Actions가 네이버 금융 일별 종가와 <a href="https://m.cafe.naver.com/ca-fe/{CAFE_URL_SLUG}" target="_blank" rel="noopener">주식챠트교육 카페</a> 최신 공지를 자동 수집하여 본 페이지와 <a href="https://github.com/tjddns7017-design/teulnyotti-tracker/blob/main/data/teulnyotti_returns.csv" target="_blank" rel="noopener">CSV 파일</a>을 갱신합니다.</li>
        <li><strong>매수일·매수가</strong>: 공지글 최초 매수추천일(휴장일은 직후 거래일) 또는 지정 매수가 최초 도달일 종가 기준입니다.</li>
        <li><strong>가격 대기(미체결) 자동 체결</strong>: 일정 가격 이하 하락 시 매수를 추천한 대기 종목이 공지일 이후 장중 저가 기준으로 목표 매수가 이하에 도달하면 자동으로 체결 상태로 전환됩니다.</li>
        <li>본 자료는 공개 게시글 기반의 기록용 조사표이며 투자 권유가 아닙니다.</li>
      </ul>
    </footer>
  </div>

  <script>
    const PAYLOAD = {data_json};
    const STORAGE_KEY = 'teulnyotti_pages_override_' + PAYLOAD.marketDate;

    let rows = loadRows();
    let currentFilter = 'all';
    let currentSort = 'return_desc';
    let searchQuery = '';

    document.getElementById('badgeMarketDate').textContent = PAYLOAD.marketDate + ' 종가 기준';
    document.getElementById('badgeUpdatedAt').textContent = '마지막 업데이트: ' + PAYLOAD.updatedAtKst;
    document.getElementById('inDate').value = PAYLOAD.marketDate;

    function loadRows() {{
      try {{
        const saved = localStorage.getItem(STORAGE_KEY);
        if (saved) {{
          const parsed = JSON.parse(saved);
          if (Array.isArray(parsed) && parsed.length > 0) return parsed;
        }}
      }} catch (e) {{}}
      return JSON.parse(JSON.stringify(PAYLOAD.rows));
    }}

    function saveRows() {{
      try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(rows)); }} catch (e) {{}}
    }}

    function calcReturn(buy, curr) {{
      if (!buy || buy <= 0 || !curr) return null;
      return ((curr - buy) / buy) * 100;
    }}

    function fmtPct(p) {{
      if (p === null || p === undefined || isNaN(p)) return '-';
      return (p > 0 ? '+' : '') + p.toFixed(2) + '%';
    }}

    function esc(s) {{
      return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
    }}

    function renderKPIs() {{
      const filled = rows.filter(r => r.status === 'filled');
      const pending = rows.filter(r => r.status === 'pending');
      document.getElementById('kpiCount').textContent = rows.length + '건';
      document.getElementById('kpiSubCount').textContent = `체결 ${{filled.length}}건 · 대기 ${{pending.length}}건`;

      const rets = filled.map(r => ({{ name: r.name, ret: calcReturn(r.buyPrice, r.currPrice) }})).filter(x => x.ret !== null);
      const avgEl = document.getElementById('kpiAvgReturn');
      const winEl = document.getElementById('kpiWinRate');
      if (rets.length) {{
        const avg = rets.reduce((a, b) => a + b.ret, 0) / rets.length;
        const wins = rets.filter(x => x.ret > 0).length;
        const losses = rets.filter(x => x.ret < 0).length;
        const flat = rets.length - wins - losses;
        avgEl.textContent = fmtPct(avg);
        avgEl.className = 'kpi-val ' + (avg > 0 ? 'pos' : avg < 0 ? 'neg' : 'flat');
        winEl.textContent = `상승 ${{wins}} · 보합 ${{flat}} · 하락 ${{losses}}`;

        const sorted = [...rets].sort((a, b) => b.ret - a.ret);
        const best = sorted[0], worst = sorted[sorted.length - 1];
        const bEl = document.getElementById('kpiBest');
        bEl.textContent = fmtPct(best.ret);
        bEl.className = 'kpi-val ' + (best.ret > 0 ? 'pos' : best.ret < 0 ? 'neg' : 'flat');
        document.getElementById('kpiBestLabel').textContent = best.name;

        const wEl = document.getElementById('kpiWorst');
        wEl.textContent = fmtPct(worst.ret);
        wEl.className = 'kpi-val ' + (worst.ret > 0 ? 'pos' : worst.ret < 0 ? 'neg' : 'flat');
        document.getElementById('kpiWorstLabel').textContent = worst.name;
      }}
    }}

    function renderTable() {{
      let list = rows.filter(r => {{
        if (currentFilter !== 'all' && r.status !== currentFilter) return false;
        if (searchQuery) {{
          const q = searchQuery.toLowerCase();
          return r.name.toLowerCase().includes(q) || (r.code || '').toLowerCase().includes(q) || (r.note || '').toLowerCase().includes(q);
        }}
        return true;
      }});

      list.sort((a, b) => {{
        if (currentSort === 'return_desc' || currentSort === 'return_asc') {{
          if (a.status !== b.status) return a.status === 'filled' ? -1 : 1;
          if (a.status === 'pending') {{
            const ga = calcReturn(a.currPrice, a.buyPrice) ?? -9999;
            const gb = calcReturn(b.currPrice, b.buyPrice) ?? -9999;
            return gb - ga;
          }}
          const ra = calcReturn(a.buyPrice, a.currPrice) ?? -9999;
          const rb = calcReturn(b.buyPrice, b.currPrice) ?? -9999;
          return currentSort === 'return_desc' ? rb - ra : ra - rb;
        }}
        if (currentSort === 'date_desc') return String(b.buyDate).localeCompare(String(a.buyDate));
        return String(a.buyDate).localeCompare(String(b.buyDate));
      }});

      const tbody = document.getElementById('tableBody');
      tbody.innerHTML = '';
      if (!list.length) {{
        tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;padding:28px;color:var(--muted);">표시할 종목이 없습니다.</td></tr>';
        return;
      }}

      list.forEach(r => {{
        const tr = document.createElement('tr');
        const ret = r.status === 'filled' ? calcReturn(r.buyPrice, r.currPrice) : null;
        const exp = r.targetSell ? calcReturn(r.buyPrice, r.targetSell) : null;
        const gap = r.status === 'pending' ? calcReturn(r.currPrice, r.buyPrice) : null;

        let retHtml = '';
        if (r.status === 'filled') {{
          const cls = ret > 0 ? 'pos' : ret < 0 ? 'neg' : 'flat';
          retHtml = `<span class="${{cls}}">${{fmtPct(ret)}}</span>`;
        }} else {{
          retHtml = `<div class="muted">미체결</div><div class="muted">${{fmtPct(gap)}} 하락 시</div>`;
        }}

        const pill = r.status === 'filled'
          ? '<span class="pill">체결</span>'
          : '<span class="pill pill-pending">대기</span>';
        const link = r.articleId
          ? `<a href="https://m.cafe.naver.com/ca-fe/web/cafes/{CAFE_ID}/articles/${{r.articleId}}" target="_blank" rel="noopener" class="code" style="color:var(--primary);text-decoration:none;">#${{r.articleId}}</a>`
          : '';

        tr.innerHTML = `
          <td>
            <div class="stock-name">${{esc(r.name)}}</div>
            <div class="stock-meta">${{pill}} ${{r.code ? `<span class="code">${{esc(r.code)}}</span>` : ''}} ${{link}}</div>
          </td>
          <td><input class="cell-edit cell-date" data-id="${{r.id}}" data-field="buyDate" value="${{esc(r.buyDate)}}" /></td>
          <td class="num"><input type="number" step="10" class="cell-edit cell-num" data-id="${{r.id}}" data-field="buyPrice" value="${{r.buyPrice ?? ''}}" /></td>
          <td class="num"><input type="number" step="10" class="cell-edit cell-num" data-id="${{r.id}}" data-field="currPrice" value="${{r.currPrice ?? ''}}" /></td>
          <td class="num">${{retHtml}}</td>
          <td class="num">
            <input type="number" step="100" class="cell-edit cell-num" data-id="${{r.id}}" data-field="targetSell" value="${{r.targetSell ?? ''}}" placeholder="미제시" />
            ${{exp !== null ? `<div class="muted" style="padding-right:6px;">목표 ${{fmtPct(exp)}}</div>` : ''}}
          </td>
          <td><input class="cell-edit cell-note" data-id="${{r.id}}" data-field="note" value="${{esc(r.note)}}" /></td>
        `;
        tbody.appendChild(tr);
      }});

      tbody.querySelectorAll('.cell-edit').forEach(inp => {{
        inp.addEventListener('change', e => {{
          const row = rows.find(x => x.id === e.target.dataset.id);
          if (!row) return;
          const f = e.target.dataset.field;
          if (f === 'buyPrice' || f === 'currPrice' || f === 'targetSell') {{
            const v = parseFloat(e.target.value);
            row[f] = isNaN(v) ? null : v;
          }} else {{
            row[f] = e.target.value.trim();
            if (f === 'buyDate') row.status = (row.buyDate === '' || row.buyDate === '미체결') ? 'pending' : 'filled';
          }}
          saveRows();
          renderKPIs();
          renderTable();
        }});
      }});
    }}

    function renderNotices() {{
      const el = document.getElementById('noticeList');
      const items = PAYLOAD.recentNotices || [];
      if (!items.length) {{
        el.innerHTML = '<div style="padding:24px;text-align:center;color:var(--muted);">수집된 최근 공지가 없습니다.</div>';
        return;
      }}
      el.innerHTML = items.map(n => `
        <a class="notice-item" href="${{esc(n.url)}}" target="_blank" rel="noopener">
          <div>
            <span class="code" style="margin-right:6px;">#${{n.articleId}}</span>
            <span class="notice-title">${{esc(n.subject)}}</span>
          </div>
          <div class="notice-meta">${{esc(n.date)}} · 조회 ${{n.readCount}} · 댓글 ${{n.commentCount}}</div>
        </a>
      `).join('');
    }}

    document.querySelectorAll('.filter-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        currentFilter = btn.dataset.filter;
        document.querySelectorAll('.filter-btn').forEach(b => b.classList.toggle('active', b === btn));
        renderTable();
      }});
    }});

    document.getElementById('sortSelect').addEventListener('change', e => {{ currentSort = e.target.value; renderTable(); }});
    document.getElementById('searchInput').addEventListener('input', e => {{ searchQuery = e.target.value.trim(); renderTable(); }});

    document.getElementById('tabReturns').addEventListener('click', () => {{
      document.getElementById('tabReturns').classList.add('active');
      document.getElementById('tabNotices').classList.remove('active');
      document.getElementById('panelReturns').classList.remove('hidden');
      document.getElementById('panelNotices').classList.add('hidden');
    }});
    document.getElementById('tabNotices').addEventListener('click', () => {{
      document.getElementById('tabNotices').classList.add('active');
      document.getElementById('tabReturns').classList.remove('active');
      document.getElementById('panelNotices').classList.remove('hidden');
      document.getElementById('panelReturns').classList.add('hidden');
    }});

    const addPanel = document.getElementById('addFormPanel');
    document.getElementById('btnAddToggle').addEventListener('click', () => addPanel.classList.toggle('hidden'));
    document.getElementById('btnCloseForm').addEventListener('click', () => addPanel.classList.add('hidden'));
    document.getElementById('addPickForm').addEventListener('submit', e => {{
      e.preventDefault();
      const status = document.getElementById('inStatus').value;
      const targetVal = document.getElementById('inTargetSell').value;
      rows.push({{
        id: 'custom-' + Date.now(),
        name: document.getElementById('inName').value.trim(),
        code: '',
        status,
        buyDate: status === 'pending' ? '미체결' : (document.getElementById('inDate').value || PAYLOAD.marketDate),
        buyPrice: parseFloat(document.getElementById('inBuyPrice').value),
        currPrice: parseFloat(document.getElementById('inCurrPrice').value),
        targetSell: targetVal ? parseFloat(targetVal) : null,
        articleId: null,
        note: document.getElementById('inNote').value.trim()
      }});
      saveRows();
      renderKPIs();
      renderTable();
      e.target.reset();
      addPanel.classList.add('hidden');
    }});

    document.getElementById('btnTheme').addEventListener('click', () => {{
      document.documentElement.classList.toggle('light');
    }});

    document.getElementById('btnReset').addEventListener('click', () => {{
      localStorage.removeItem(STORAGE_KEY);
      rows = JSON.parse(JSON.stringify(PAYLOAD.rows));
      renderKPIs();
      renderTable();
    }});

    document.getElementById('btnExportCsv').addEventListener('click', () => {{
      const headers = ['종목명', '종목코드', '매수일', '매수가(원)', '현재가(원)', '수익률(%)', '예상 매도가(원)', '비고(출처·근거)'];
      const lines = [headers.join(',')];
      rows.forEach(r => {{
        const ret = r.status === 'filled' ? calcReturn(r.buyPrice, r.currPrice) : null;
        const cols = [
          r.name, r.code || '', r.buyDate, r.buyPrice ?? '', r.currPrice ?? '',
          ret !== null ? ret.toFixed(2) + '%' : '미체결', r.targetSell ?? '', r.note ?? ''
        ].map(v => '"' + String(v).replace(/"/g, '""') + '"');
        lines.push(cols.join(','));
      }});
      const blob = new Blob(['\\uFEFF' + lines.join('\\n')], {{ type: 'text/csv;charset=utf-8;' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `틀뇨띠_수익률_조사표_${{PAYLOAD.marketDate.replace(/-/g, '')}}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    }});

    renderKPIs();
    renderTable();
    renderNotices();
  </script>
</body>
</html>
"""


def generate_readme(payload: dict) -> str:
    """Generate auto-updated README.md with separate filled and pending tables."""
    rows = payload["rows"]
    filled = [r for r in rows if r["status"] == "filled" and r["returnPct"] is not None]
    pending = [r for r in rows if r["status"] == "pending"]
    avg_ret = sum(r["returnPct"] for r in filled) / len(filled) if filled else 0.0
    wins = sum(1 for r in filled if r["returnPct"] > 0)
    losses = sum(1 for r in filled if r["returnPct"] < 0)
    flat = len(filled) - wins - losses

    lines = [
        "# 여의도 주식현인 '틀뇨띠' 수익률 자동 추적기",
        "",
        f"> **마지막 업데이트**: `{payload['updatedAtKst']}` | **주가 기준일**: `{payload['marketDate']}` 종가",
        f"> **웹 대시보드**: {PAGES_URL}",
        f"> **CSV 다운로드**: [`data/teulnyotti_returns.csv`](data/teulnyotti_returns.csv) | **원본 카페**: [주식챠트교육 (`orange1dt1z`)](https://m.cafe.naver.com/ca-fe/{CAFE_URL_SLUG})",
        "",
        "매일 **저녁 9시 (21:00 KST / 12:00 UTC)** GitHub Actions가 네이버 금융 일별 종가와 카페 최신 공지를 자동 수집해 CSV·HTML 대시보드·README를 갱신합니다.",
        "",
        "## 요약 지표",
        "",
        f"- **추적 항목**: 총 {len(rows)}건 (체결 {len(filled)}건 / 가격 대기 {len(pending)}건)",
        f"- **체결 종목 단순 평균 수익률**: **`{fmt_pct(avg_ret)}`** (상승 {wins} · 보합 {flat} · 하락 {losses})",
        "",
        "## 1. 매수 체결 종목 수익률 조사표",
        "",
        "| 종목명 | 매수일 | 매수가(원) | 현재가(원) | 수익률 | 예상 매도가(원) | 비고 |",
        "| --- | :---: | ---: | ---: | ---: | ---: | --- |",
    ]

    for r in sorted(filled, key=lambda x: -(x["returnPct"] if x["returnPct"] is not None else -999999)):
        ret_str = f"**{fmt_pct(r['returnPct'])}**"
        target_str = fmt_num(r["targetSell"]) if r["targetSell"] else "-"
        note_clean = (r.get("note") or "").replace("|", "/")
        lines.append(
            f"| {r['name']} (`{r['code']}`) | {r['buyDate']} | {fmt_num(r['buyPrice'])} | {fmt_num(r['currPrice'])} | {ret_str} | {target_str} | {note_clean} |"
        )

    if pending:
        lines.extend(
            [
                "",
                "## 2. 지정가 이하 하락 시 매수 대기 종목 (미체결)",
                "",
                "> 공지일 이후 장중 저가가 목표 매수가 이하에 도달하면 자동으로 체결 종목으로 전환됩니다.",
                "",
                "| 종목명 | 목표 매수가(원) | 현재가(원) | 도달까지 괴리율 | 예상 매도가(원) | 비고 |",
                "| --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        pending_sorted = sorted(
            pending,
            key=lambda x: -(((x["buyPrice"] - x["currPrice"]) / x["currPrice"] * 100) if x["buyPrice"] and x["currPrice"] else -9999),
        )
        for r in pending_sorted:
            gap = ((r["buyPrice"] - r["currPrice"]) / r["currPrice"] * 100) if r["buyPrice"] and r["currPrice"] else None
            gap_str = f"{gap:+.2f}%" if gap is not None else "-"
            target_str = fmt_num(r["targetSell"]) if r["targetSell"] else "-"
            note_clean = (r.get("note") or "").replace("|", "/")
            lines.append(
                f"| {r['name']} (`{r['code']}`) | {fmt_num(r['buyPrice'])} | {fmt_num(r['currPrice'])} | {gap_str} | {target_str} | {note_clean} |"
            )

    notices = payload.get("recentNotices", [])[:15]
    if notices:
        lines.extend(
            [
                "",
                "## 3. 최근 카페 주요 공지 (매수·추천·목표·손절 키워드)",
                "",
                "| 글번호 | 작성일시 (KST) | 제목 | 조회 |",
                "| :---: | :---: | --- | ---: |",
            ]
        )
        for n in notices:
            subj = n["subject"].replace("|", "/")
            lines.append(
                f"| [#{n['articleId']}]({n['url']}) | {n['date']} | {subj} | {n['readCount']} |"
            )

    lines.extend(
        [
            "",
            "## 새 종목 추가 방법",
            "",
            "[`data/picks.json`](data/picks.json)에 종목명·종목코드(`6자리`)·매수일(`YYYY-MM-DD`, 대기 종목은 `미체결` + `targetBuyPrice`)을 추가하면 다음 21시 자동 실행(또는 Actions 탭 `Run workflow` 수동 실행) 시 즉시 반영됩니다.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    now_kst = datetime.datetime.now(KST)
    start_str = "20261001"
    end_str = (now_kst + datetime.timedelta(days=2)).strftime("%Y%m%d")

    picks_path = DATA_DIR / "picks.json"
    picks = json.loads(picks_path.read_text(encoding="utf-8"))

    # 1. Fetch KRX price history per unique code
    codes = sorted({p["code"] for p in picks if p.get("code")})
    histories: dict[str, dict[str, dict[str, int]]] = {}
    for code in codes:
        try:
            histories[code] = fetch_krx_history(code, start_str, end_str)
            print(f"[OK] {code}: {len(histories[code])} trading days")
        except Exception as exc:
            print(f"[WARN] Failed to fetch {code}: {exc}", file=sys.stderr)
            histories[code] = {}

    # 2. Evaluate picks and auto-trigger pending picks if intraday low <= targetBuyPrice on/after noticeDate
    picks_modified = False
    enriched_rows: list[dict] = []
    latest_dates: list[str] = []

    for p in picks:
        code = p["code"]
        hist = histories.get(code, {})
        if not hist:
            continue
        latest_yyyymmdd = max(hist.keys())
        latest_dates.append(latest_yyyymmdd)
        curr_price = hist[latest_yyyymmdd]["close"]

        status = p["status"]
        buy_date = p["buyDate"]
        target_buy = p.get("targetBuyPrice")
        notice_key = (p.get("noticeDate") or "2026-11-01").replace("-", "")

        if status == "pending" and target_buy:
            for d in sorted(hist.keys()):
                if d >= notice_key and hist[d]["low"] <= target_buy:
                    status = "filled"
                    buy_date = fmt_date(d)
                    p["status"] = "filled"
                    p["buyDate"] = buy_date
                    p["note"] = f"{p.get('note', '')} (자동 체결 감지: {buy_date} 저가 {hist[d]['low']:,}원)".strip()
                    picks_modified = True
                    print(f"[AUTO-FILL] {p['name']} triggered on {buy_date}")
                    break

        if status == "filled":
            buy_key = find_trading_date(hist, buy_date.replace("-", ""))
            buy_price = hist[buy_key]["close"] if buy_key else target_buy
            buy_date_display = fmt_date(buy_key) if buy_key else buy_date
            ret_pct = ((curr_price - buy_price) / buy_price * 100) if buy_price else None
        else:
            buy_price = target_buy
            buy_date_display = "미체결"
            ret_pct = None

        enriched_rows.append(
            {
                "id": p["id"],
                "name": p["name"],
                "code": code,
                "status": status,
                "buyDate": buy_date_display,
                "buyPrice": buy_price,
                "currPrice": curr_price,
                "returnPct": round(ret_pct, 2) if ret_pct is not None else None,
                "targetSell": p.get("targetSell"),
                "articleId": p.get("articleId"),
                "note": p.get("note", ""),
            }
        )

    if picks_modified:
        picks_path.write_text(json.dumps(picks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. Fetch recent Naver Cafe notices (fallback to cached file on transient error)
    notices_path = DATA_DIR / "recent_notices.json"
    try:
        recent_notices = fetch_recent_notices(max_pages=2)
        notices_path.write_text(json.dumps(recent_notices, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] Fetched {len(recent_notices)} recent keyword notices from cafe")
    except Exception as exc:
        print(f"[WARN] Failed to fetch cafe notices: {exc}", file=sys.stderr)
        recent_notices = (
            json.loads(notices_path.read_text(encoding="utf-8"))
            if notices_path.exists()
            else []
        )

    market_date = fmt_date(max(latest_dates)) if latest_dates else now_kst.strftime("%Y-%m-%d")
    payload = {
        "marketDate": market_date,
        "updatedAtKst": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        "rows": enriched_rows,
        "recentNotices": recent_notices,
    }

    # 4. Write CSV
    csv_path = DATA_DIR / "teulnyotti_returns.csv"
    def csv_sort_key(r: dict):
        if r["status"] == "filled":
            return (0, -(r["returnPct"] if r["returnPct"] is not None else -999999))
        gap = ((r["buyPrice"] - r["currPrice"]) / r["currPrice"] * 100) if r["buyPrice"] and r["currPrice"] else -999999
        return (1, -gap)

    sorted_for_csv = sorted(enriched_rows, key=csv_sort_key)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["종목명", "종목코드", "상태", "매수일", "매수가/목표가(원)", "현재가(원)", "수익률/괴리율", "예상 매도가(원)", "비고(출처·근거)"])
        for r in sorted_for_csv:
            if r["status"] == "filled":
                status_ko = "체결"
                pct_str = fmt_pct(r["returnPct"])
            else:
                status_ko = "대기"
                gap = ((r["buyPrice"] - r["currPrice"]) / r["currPrice"] * 100) if r["buyPrice"] and r["currPrice"] else None
                pct_str = f"미체결 ({gap:+.2f}% 하락 시)" if gap is not None else "미체결"
            writer.writerow(
                [
                    r["name"],
                    r["code"],
                    status_ko,
                    r["buyDate"],
                    r["buyPrice"] if r["buyPrice"] is not None else "",
                    r["currPrice"] if r["currPrice"] is not None else "",
                    pct_str,
                    r["targetSell"] if r["targetSell"] is not None else "",
                    r["note"],
                ]
            )

    # 5. Write latest.json, docs/index.html, README.md
    (DATA_DIR / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / "index.html").write_text(generate_html(payload), encoding="utf-8")
    (ROOT / "README.md").write_text(generate_readme(payload), encoding="utf-8")

    filled = [r for r in enriched_rows if r["status"] == "filled" and r["returnPct"] is not None]
    avg = sum(r["returnPct"] for r in filled) / len(filled) if filled else 0.0
    print(f"[DONE] marketDate={market_date}, filled={len(filled)}, avg={avg:+.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
