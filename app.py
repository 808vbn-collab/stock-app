import json
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from db_manager import save_record, load_records, update_record, delete_record

st.set_page_config(page_title="Stock Discovery Pro", layout="wide")

def check_password():
    if st.session_state.get("authenticated", False):
        return True

    st.title("🔒 팀 전용 주식 발굴 대시보드 로그인")
    st.caption("허가된 팀원(3인)만 접근할 수 있습니다. 팀 공용 비밀번호를 입력해 주세요.")
    
    with st.form("login_form"):
        user_name = st.selectbox("접속자 선택", ["대형", "팀원A", "팀원B"])
        pwd = st.text_input("팀 접속 비밀번호", type="password")
        submitted = st.form_submit_button("접속하기", type="primary")
        
        if submitted:
            correct_pwd = st.secrets.get("TEAM_PASSWORD", "1234")
            if pwd == correct_pwd:
                st.session_state["authenticated"] = True
                st.session_state["current_user"] = user_name
                st.rerun()
            else:
                st.error("비밀번호가 일치하지 않습니다.")
    return False

if not check_password():
    st.stop()

@st.cache_data(ttl=600)
def load_scan_result():
    with open('data/scan_result.json', 'r', encoding='utf-8') as f:
        return json.load(f)

@st.dialog("📊 일봉 캔들 차트 및 매수 타점", width="large")
def show_candle_chart_modal(stock_info, strategy_title):
    st.subheader(f"[{strategy_title}] {stock_info['종목명']} ({stock_info['종목코드']}) | {stock_info['종가']:,}원")
    st.caption(f"발굴 사유: {stock_info['발굴사유']}")
    
    cdf = pd.DataFrame(stock_info.get('chart_data', []))
    if cdf.empty:
        st.warning("차트 데이터가 없습니다.")
        return

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=[0.75, 0.25])
    fig.add_trace(go.Candlestick(
        x=cdf['Date'], open=cdf['Open'], high=cdf['High'], low=cdf['Low'], close=cdf['Close'],
        increasing_line_color='#EF553B', decreasing_line_color='#3B82F6', name='일봉'
    ), row=1, col=1)
    
    for col, label, color in [('MA5', '5일선', '#10B981'), ('MA20', '20일선', '#F59E0B'), ('MA60', '60일선', '#8B5CF6'), ('MA120', '120일선', '#6B7280')]:
        fig.add_trace(go.Scatter(x=cdf['Date'], y=cdf[col], mode='lines', name=label, line=dict(color=color, width=1.5)), row=1, col=1)
        
    last_row = cdf.iloc[-1]
    fig.add_trace(go.Scatter(
        x=[last_row['Date']], y=[last_row['Low'] * 0.98], mode='markers+text', name='발굴타점',
        marker=dict(symbol='triangle-up', size=14, color='#EF553B'), text=['발굴타점'], textposition='bottom center'
    ), row=1, col=1)
    
    vol_colors = ['#EF553B' if c >= o else '#3B82F6' for c, o in zip(cdf['Close'], cdf['Open'])]
    fig.add_trace(go.Bar(x=cdf['Date'], y=cdf['Volume'], name='거래량', marker_color=vol_colors), row=2, col=1)
    fig.update_layout(height=520, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)

try:
    data = load_scan_result()
except FileNotFoundError:
    st.warning("분석 결과 파일(data/scan_result.json)이 없습니다. GitHub Actions를 실행해 주세요.")
    st.stop()

with st.sidebar:
    st.success(f"👤 접속자: **{st.session_state['current_user']}**")
    
    if st.button("🔄 최신 데이터 즉시 새로고침", type="primary", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
        
    if st.button("로그아웃", use_container_width=True):
        st.session_state["authenticated"] = False
        st.rerun()
        
    st.divider()
    st.caption(f"📅 데이터 기준일: **{data.get('기준일', '-')}**")
    st.caption(f"📊 유동성 필터 통과: **{data.get('대상종목수', 0):,}종목**")
    st.caption("⏰ 매일 19:30(KST) 자동 갱신")

st.title("📈 다중 전략 종목 발굴 & 팀 공유 대시보드")

strategies_data = data.get('strategies', {})
strat_keys = ['golden_cross', 'pullback', 'breakout']
strat_tabs = st.tabs([f"🔥 {strategies_data[k]['title']} ({len(strategies_data[k]['signals'])}종목)" for k in strat_keys if k in strategies_data])

for idx, key in enumerate([k for k in strat_keys if k in strategies_data]):
    with strat_tabs[idx]:
        s_info = strategies_data[key]
        summ = s_info['summary']
        sigs = s_info['signals']
        eq = s_info['equity_curve']
        
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("오늘 발굴", f"{len(sigs)} 개")
        c2.metric("전략 평균 승률", f"{summ['평균승률(%)']}%")
        c3.metric("건당 평균 수익", f"{summ['건당평균수익률(%)']}%")
        c4.metric("포트폴리오 MDD", f"{summ['포트폴리오_MDD(%)']}%")
        c5.metric("누적 자산(원금100)", f"{summ['최종누적자산']}")
        
        st.divider()
        l_col, r_col = st.columns([1.3, 1.1])
        
        event = None
        with l_col:
            st.subheader(f"🎯 [{s_info['title']}] 추천 종목 (75점 이상)")
            if sigs:
                st.caption("👇 표에서 원하는 종목 줄(행)을 클릭하면 오른쪽 상세 내용이 바뀝니다.")
                df_sigs = pd.DataFrame(sigs)[['종목코드', '종목명', '종가', '시가총액(억)', '점수']]
                event = st.dataframe(
                    df_sigs,
                    use_container_width=True,
                    hide_index=True,
                    on_select="rerun",
                    selection_mode="single-row",
                    key=f"tbl_{key}"
                )
            else:
                st.info("금일 조건을 충족한 발굴 종목이 없습니다.")
                
        with r_col:
            st.subheader("🔍 상세 분석 & 차트 / 매매일지")
            if sigs:
                labels = [f"{s['종목명']} ({s['종목코드']}) - {s['점수']}점" for s in sigs]
                selected_idx = 0
                if event and event.selection and event.selection.rows:
                    selected_idx = event.selection.rows[0]
                
                sel = st.selectbox("종목 선택 (표 클릭 또는 목록 선택):", labels, index=selected_idx, key=f"sel_{key}_{selected_idx}")
                target = sigs[labels.index(sel)]
                
                st.info(f"선택된 종목: **{target['종목명']} ({target['종목코드']})** | 현재가: **{target['종가']:,}원**")
                
                if st.button("📈 일봉 캔들 차트 팝업 열기", key=f"btn_{key}", type="primary", use_container_width=True):
                    show_candle_chart_modal(target, s_info['title'])
                    
                for r in target['발굴사유'].split(" + "):
                    st.markdown(f"- **{r}**")
                    
                with st.form(f"form_{key}", clear_on_submit=True):
                    fc1, fc2, fc3 = st.columns(3)
                    status = fc1.selectbox("상태", ["매수진입", "관심보류", "매수거절", "익절청산", "손절청산"])
                    price = fc2.number_input("단가(원)", min_value=0, value=int(target['종가']), step=100)
                    yld = fc3.number_input("수익률(%)", value=0.0, step=0.5)
                    memo = st.text_input("투자 메모", placeholder=f"[{s_info['title']}] 진입 근거 및 메모")
                    if st.form_submit_button("GitHub DB 영구 저장"):
                        save_record(st.session_state['current_user'], target['종목코드'], target['종목명'], f"[{s_info['title']}] {status}", price, yld, memo)
                        st.success("저장 및 GitHub 영구 백업 완료!")
                        st.rerun()

        if eq:
            with st.expander(f"📊 [{s_info['title']}] 백테스트 누적 수익 곡선 및 낙폭(MDD) 차트 펼쳐보기"):
                eq_df = pd.DataFrame(eq)
                fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.7, 0.3])
                fig.add_trace(go.Scatter(x=eq_df.index, y=eq_df['누적자산'], mode='lines', name='누적자산', line=dict(color='#00CC96', width=2)), row=1, col=1)
                fig.add_trace(go.Scatter(x=eq_df.index, y=eq_df['Drawdown(%)'], mode='lines', fill='tozeroy', name='MDD', line=dict(color='#EF553B', width=1.5)), row=2, col=1)
                fig.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10), showlegend=False)
                st.plotly_chart(fig, use_container_width=True)

st.divider()
st.subheader("🗂️ 팀 전체 매수·매도·메모 공유 내역 (필터링 · 수정 · 삭제)")
j_df = load_records()

if not j_df.empty:
    f1, f2, f3 = st.columns([1.5, 1, 1])
    search_stock = f1.text_input("🔍 종목명 또는 코드 검색", placeholder="예: 삼성전자 또는 005930")
    filter_author = f2.selectbox("👤 작성자 필터", ["전체"] + sorted(j_df['author'].dropna().unique().tolist()))
    filter_status = f3.selectbox("📌 상태 필터", ["전체"] + sorted(j_df['status'].dropna().unique().tolist()))

    filtered_j = j_df.copy()
    if search_stock:
        filtered_j = filtered_j[
            filtered_j['name'].str.contains(search_stock, case=False, na=False) |
            filtered_j['ticker'].str.contains(search_stock, case=False, na=False)
        ]
    if filter_author != "전체":
        filtered_j = filtered_j[filtered_j['author'] == filter_author]
    if filter_status != "전체":
        filtered_j = filtered_j[filtered_j['status'] == filter_status]

    st.dataframe(
        filtered_j[['id', 'created_at', 'author', 'name', 'ticker', 'status', 'entry_price', 'yield_pct', 'memo']],
        use_container_width=True, hide_index=True
    )

    with st.expander("✏️ 등록된 매매일지 수정 또는 삭제하기"):
        record_options = {
            f"[#{row['id']}] {row['created_at']} | {row['author']} - {row['name']} ({row['status']})": row
            for _, row in filtered_j.iterrows()
        }
        if record_options:
            selected_rec_label = st.selectbox("수정/삭제할 기록 선택:", list(record_options.keys()))
            rec = record_options[selected_rec_label]

            with st.form("edit_journal_form"):
                ec1, ec2, ec3 = st.columns(3)
                new_status = ec1.text_input("상태 수정", value=str(rec['status']))
                new_price = ec2.number_input("단가(원) 수정", min_value=0, value=int(rec['entry_price']), step=100)
                new_yield = ec3.number_input("수익률(%) 수정", value=float(rec['yield_pct']), step=0.5)
                new_memo = st.text_input("메모 수정", value=str(rec['memo']) if pd.notna(rec['memo']) else "")

                btn_col1, btn_col2 = st.columns(2)
                if btn_col1.form_submit_button("💾 수정 내용 저장 (GitHub 반영)", type="primary", use_container_width=True):
