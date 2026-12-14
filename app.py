import json
from urllib.parse import urlunparse
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import db_manager as db

st.set_page_config(page_title="808 종목발굴", layout="wide")

def check_pw():
    if st.session_state.get("auth", False): return True
    st.title("🔒 808 종목발굴 로그인")
    with st.form("lf"):
        u = st.selectbox("접속자", ("대형", "양애", "황산"))
        p = st.text_input("비밀번호", type="password")
        if st.form_submit_button("접속", type="primary"):
            if p == st.secrets.get("TEAM_PASSWORD", "1234"):
                st.session_state["auth"], st.session_state["user"] = True, u; st.rerun()
            else: st.error("비밀번호 불일치")
    return False

if not check_pw(): st.stop()

@st.cache_data(ttl=600)
def load_res():
    with open('data/scan_result.json', 'r', encoding='utf-8') as f: return json.load(f)

def mk_renko(cdf, bs):
    cs, dts = cdf['Close'].tolist(), cdf['Date'].tolist()
    if not cs or bs <= 0: return pd.DataFrame()
    base, bks = cs[0], list()
    for c, dt in zip(cs[1:], dts[1:]):
        dv = c - base
        if abs(dv) >= bs:
            dr = 1 if dv > 0 else -1
            for _ in range(int(abs(dv) // bs)):
                nxt = base + dr * bs
                bks.append({'Date': dt, 'Open': base, 'Close': nxt, 'High': max(base, nxt), 'Low': min(base, nxt)})
                base = nxt
    return pd.DataFrame(bks)

@st.dialog("📊 종목 차트 (지지·저항 · 추세선 · 렌코)", width="large")
def show_modal(si, st_ti):
    st.subheader(f"[{st_ti}] {si['종목명']} ({si['종목코드']}) | {si['종가']:,}원")
    cdf = pd.DataFrame(si.get('chart_data', list()))
    if cdf.empty: st.warning("데이터 없음"); return
    t1, t2 = st.tabs(("📈 일봉차트 (지지·저항·추세선)", "🧱 렌코(Renko) 차트"))
    dcfg = {'modeBarButtonsToAdd': ['drawline', 'drawopenpath', 'drawrect', 'eraseshape'], 'displaylogo': False}
    with t1:
        ssr = st.checkbox("자동 지지·저항선 (60일 고점 / 20일·60일 저점)", value=True, key=f"sr_{si['종목코드']}")
        st.caption("💡 우측 상단 툴바의 직선(`/`)·사각형(`□`) 아이콘으로 마우스 추세선을 그릴 수 있습니다.")
        fg = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=(0.75, 0.25))
        fg.add_trace(go.Candlestick(x=cdf['Date'], open=cdf['Open'], high=cdf['High'], low=cdf['Low'], close=cdf['Close'], increasing_line_color='#EF553B', decreasing_line_color='#3B82F6', name='일봉'), row=1, col=1)
        for col, lb, clr in (('MA5', '5일선', '#10B981'), ('MA20', '20일선', '#F59E0B'), ('MA60', '60일선', '#8B5CF6'), ('MA120', '120일선', '#6B7280')):
            fg.add_trace(go.Scatter(x=cdf['Date'], y=cdf[col], mode='lines', name=lb, line=dict(color=clr, width=1.5)), row=1, col=1)
        if ssr:
            r60, s20, s60 = int(cdf['High'].tail(60).max()), int(cdf['Low'].tail(20).min()), int(cdf['Low'].tail(60).min())
            fg.add_hline(y=r60, line_dash="dash", line_color="#EF553B", annotation_text=f"저항: {r60:,}", row=1, col=1)
            fg.add_hline(y=s20, line_dash="dot", line_color="#3B82F6", annotation_text=f"단기지지: {s20:,}", row=1, col=1)
            fg.add_hline(y=s60, line_dash="dash", line_color="#10B981", annotation_text=f"중기지지: {s60:,}", row=1, col=1)
        lr = cdf.iloc[-1]
        fg.add_trace(go.Scatter(x=(lr['Date'],), y=(lr['Low']*0.98,), mode='markers+text', name='타점', marker=dict(symbol='triangle-up', size=14, color='#EF553B'), text=('타점',), textposition='bottom center'), row=1, col=1)
        vc = ['#EF553B' if c >= o else '#3B82F6' for c, o in zip(cdf['Close'], cdf['Open'])]
        fg.add_trace(go.Bar(x=cdf['Date'], y=cdf['Volume'], name='거래량', marker_color=vc), row=2, col=1)
        fg.update_layout(height=470, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=20, b=10), dragmode='drawline', newshape=dict(line=dict(color='#F59E0B', width=2)))
        st.plotly_chart(fg, use_container_width=True, config=dcfg)
    with t2:
        pct = st.slider("벽돌 크기 (%)", 1.0, 5.0, 2.0, 0.5, key=f"rk_{si['종목코드']}")
        bs = max(1, round(si['종가'] * (pct / 100)))
        st.caption(f"벽돌 1칸: **{bs:,}원** (주가가 {bs:,}원 움직일 때마다 벽돌 생성)")
        rdf = mk_renko(cdf, bs)
        if rdf.empty: st.info("변동폭이 작아 벽돌이 없습니다.")
        else:
            xi = [f"#{i+1}({d[5:]})" for i, d in enumerate(rdf['Date'])]
            rf = go.Figure(data=[go.Candlestick(x=xi, open=rdf['Open'], high=rdf['High'], low=rdf['Low'], close=rdf['Close'], increasing_line_color='#EF553B', increasing_fillcolor='#EF553B', decreasing_line_color='#3B82F6', decreasing_fillcolor='#3B82F6')])
            rf.update_layout(height=430, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=20, b=10), dragmode='drawline', newshape=dict(line=dict(color='#F59E0B', width=2)))
            st.plotly_chart(rf, use_container_width=True, config=dcfg)
            try: data = load_res()
                
try: data = load_res()
except FileNotFoundError: st.warning("결과 파일 없음"); st.stop()

with st.sidebar:
    st.header("🚀 808 종목발굴")
    st.success(f"👤 접속자: **{st.session_state['user']}**")
    if st.button("🔄 데이터 새로고침", type="primary", use_container_width=True): st.cache_data.clear(); st.rerun()
    if st.button("로그아웃", use_container_width=True): st.session_state["auth"] = False; st.rerun()
    st.divider()
    st.caption(f"📅 기준일: **{data.get('기준일', '-')}** | 대상: **{data.get('대상종목수', 0):,}종목**")
    st.caption("⏰ 매일 19:17(KST) 자동 갱신")

st.title("📈 808 종목발굴")
sd = data.get('strategies', dict())
vk = [k for k in ('golden_cross', 'pullback', 'breakout') if k in sd]
tabs = st.tabs([f"🔥 {sd[k]['title']} ({len(sd[k]['signals'])}종목)" for k in vk])

for idx, key in enumerate(vk):
    with tabs[idx]:
        si = sd[key]; sm, sigs, eq = si['summary'], si['signals'], si['equity_curve']
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("오늘 발굴", f"{len(sigs)} 개"); c2.metric("승률", f"{sm['평균승률(%)']}%"); c3.metric("건당수익", f"{sm['건당평균수익률(%)']}%"); c4.metric("MDD", f"{sm['포트폴리오_MDD(%)']}%"); c5.metric("누적자산", f"{sm['최종누적자산']}")
        st.divider()
        lc, rc = st.columns((1.3, 1.1)); sst = f"s_{key}"
        if sst not in st.session_state or st.session_state[sst] >= len(sigs): st.session_state[sst] = 0
        with lc:
            st.subheader("🎯 추천종목 (85점 이상)")
            if sigs:
                for i, it in enumerate(sigs):
                    isel = (i == st.session_state[sst])
                    lbl = f"{'▶ ' if isel else ''}{it['종목명']} ({it['종목코드']}) | {it['종가']:,}원 | 시총 {it['시가총액(억)']:,}억 | {it['점수']}점"
                    if st.button(lbl, key=f"rb_{key}_{i}", type="primary" if isel else "secondary", use_container_width=True): st.session_state[sst] = i; st.rerun()
            else: st.info("조건 충족 종목 없음")
        with rc:
            st.subheader("🔍 분석 & 차트 / 매매일지")
            if sigs:
                ci = st.session_state[sst]; tg = sigs[ci]
                st.info(f"**{tg['종목명']} ({tg['종목코드']})** | 현재가: **{tg['종가']:,}원** | 점수: **{tg['점수']}점**")
                b1, b2, b3 = st.columns(3); nh = "finance." + "naver.com"
                with b1:
                    if st.button("📈 일봉챠트", key=f"bt_{key}_{ci}", type="primary", use_container_width=True): show_modal(tg, si['title'])
                with b2: st.link_button("📊 네이버챠트", urlunparse(('https', nh, '/item/fchart.naver', '', f"code={tg['종목코드']}", '')), use_container_width=True)
                with b3: st.link_button("🌐 네이버금융", urlunparse(('https', nh, '/item/main.naver', '', f"code={tg['종목코드']}", '')), use_container_width=True)
                for r in tg['발굴사유'].split(" || " if " || " in tg['발굴사유'] else " + "):
                    if " : " in r: ht, dt = r.split(" : ", 1); st.markdown(f"- **{ht}** : {dt}")
                    else: st.markdown(f"- **{r}**")
                with st.form(f"fm_{key}_{ci}", clear_on_submit=True):
                    fc1, fc2, fc3 = st.columns(3)
                    stv = fc1.selectbox("상태", ("매수진입", "관심보류", "매수거절", "익절청산", "손절청산"))
                    prv = fc2.number_input("단가", min_value=0, value=int(tg['종가']), step=100)
                    ylv = fc3.number_input("수익(%)", value=0.0, step=0.5)
                    mmv = st.text_input("메모", placeholder=f"[{tg['종목명']}] 메모")
                    if st.form_submit_button("GitHub DB 영구 저장"):
                        db.save_record(st.session_state['user'], tg['종목코드'], tg['종목명'], f"[{si['title']}] {stv}", prv, ylv, mmv); st.success("저장 완료"); st.rerun()
        if eq:
            with st.expander(f"📊 [{si['title']}] 백테스트 누적 수익 곡선 및 낙폭(MDD) 차트 펼쳐보기"):
                edf = pd.DataFrame(eq); fg = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=(0.7, 0.3))
                fg.add_trace(go.Scatter(x=edf.index, y=edf['누적자산'], mode='lines', line=dict(color='#00CC96', width=2)), row=1, col=1)
                fg.add_trace(go.Scatter(x=edf.index, y=edf['Drawdown(%)'], mode='lines', fill='tozeroy', line=dict(color='#EF553B', width=1.5)), row=2, col=1)
                fg.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10), showlegend=False); st.plotly_chart(fg, use_container_width=True)

st.divider()
st.subheader("🗂️ 팀 전체 매수·매도·메모 공유 내역")
jdf = db.load_records()
if not jdf.empty:
    f1, f2, f3 = st.columns((1.5, 1, 1))
    ss = f1.text_input("🔍 종목 검색"); fa = f2.selectbox("👤 작성자", ["전체"] + sorted(jdf['author'].dropna().unique().tolist())); fs = f3.selectbox("📌 상태", ["전체"] + sorted(jdf['status'].dropna().unique().tolist()))
    fj = jdf.copy()
    if ss: fj = fj[fj['name'].str.contains(ss, case=False, na=False) | fj['ticker'].str.contains(ss, case=False, na=False)]
    if fa != "전체": fj = fj[fj['author'] == fa]
    if fs != "전체": fj = fj[fj['status'] == fs]
    st.dataframe(fj[['id', 'created_at', 'author', 'name', 'ticker', 'status', 'entry_price', 'yield_pct', 'memo']], use_container_width=True, hide_index=True)
    with st.expander("✏️ 매매일지 수정/삭제"):
        opts = {f"[#{r['id']}] {r['author']} - {r['name']} ({r['status']})": r for _, r in fj.iterrows()}
        if opts:
            rec = opts[st.selectbox("기록 선택:", list(opts.keys()))]
            with st.form("ef"):
                ec1, ec2, ec3 = st.columns(3)
                ns = ec1.text_input("상태", value=str(rec['status']))
                npv = ec2.number_input("단가", 0, value=int(rec['entry_price']), step=100)
                ny = ec3.number_input("수익(%)", value=float(rec['yield_pct']), step=0.5)
                nm = st.text_input("메모", value=str(rec['memo']) if pd.notna(rec['memo']) else "")
                eb1, eb2 = st.columns(2)
                if eb1.form_submit_button("💾 수정", type="primary", use_container_width=True): db.update_record(int(rec['id']), ns, npv, ny, nm); st.rerun()
                if eb2.form_submit_button("🗑️ 삭제", use_container_width=True): db.delete_record(int(rec['id'])); st.rerun()
else:
    st.info("등록된 매매일지가 없습니다.")

