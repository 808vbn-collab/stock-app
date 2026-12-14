import streamlit as st
import pandas as pd

# 1. 페이지 기본 설정 (앱 이름 변경 위치)
APP_TITLE = "새로운 종목발굴 앱"  # <-- 원하시는 앱 이름으로 수정하세요!
st.set_page_config(page_title=APP_TITLE, layout="wide")

st.title(f"📈 {APP_TITLE}")
st.markdown("---")

# 2. 예시 데이터 (실제 사용하시는 데이터프레임이나 리스트로 교체하세요)
stock_data = [
    {"code": "003490", "name": "대한항공", "price": "23,500원", "sector": "항공/운송", "summary": "국내 최대 항공사 및 화물 운송 기업"},
    {"code": "005930", "name": "삼성전자", "price": "72,000원", "sector": "반도체/전자", "summary": "글로벌 메모리 반도체 및 스마트폰 제조 기업"},
    {"code": "035420", "name": "NAVER", "price": "185,000원", "sector": "IT/플랫폼", "summary": "국내 1위 검색 포털 및 AI·클라우드 플랫폼"},
    {"code": "000660", "name": "SK하이닉스", "price": "195,000원", "sector": "반도체", "summary": "HBM 및 DRAM 주력 글로벌 반도체 기업"},
]
df = pd.DataFrame(stock_data)

# 3. 선택된 종목을 기억할 세션 상태 초기화 (처음엔 None으로 비워둠 -> 대한항공 고정 해제)
if "selected_stock" not in st.session_state:
    st.session_state.selected_stock = None

# 4. 화면 좌우 분할 (왼쪽 4 : 오른쪽 6 비율)
left_col, right_col = st.columns([4, 6], gap="large")

# [왼쪽 영역] 체크박스 없이 종목 줄(버튼) 클릭 리스트
with left_col:
    st.subheader("🔍 발굴 종목 리스트")
    st.caption("종목 줄을 클릭하면 오른쪽에 상세 정보가 표시됩니다.")
    
    # 각 종목을 체크박스 없는 깔끔한 전체 너비 버튼으로 생성
    for idx, row in df.iterrows():
        # 현재 선택된 종목인지 확인 (선택된 줄은 강조 스타일 적용)
        is_selected = (
            st.session_state.selected_stock is not None 
            and st.session_state.selected_stock["code"] == row["code"]
        )
        btn_type = "primary" if is_selected else "secondary"
        
        # 버튼에 표시될 텍스트 (종목명 | 현재가)
        label = f"{row['name']} ({row['code']})  |  {row['price']}"
        
        # 줄을 클릭하면 해당 종목 데이터를 session_state에 저장하고 화면 즉시 갱신
        if st.button(label, key=f"stock_btn_{row['code']}", use_container_width=True, type=btn_type):
            st.session_state.selected_stock = row.to_dict()
            st.rerun()

# [오른쪽 영역] 클릭된 종목의 상세 내용만 표시
with right_col:
    st.subheader("📋 종목 상세 분석")
    
    # 클릭된 종목이 있을 때만 내용 표시
    if st.session_state.selected_stock is not None:
        stock = st.session_state.selected_stock
        
        with st.container(border=True):
            st.markdown(f"## {stock['name']} `{stock['code']}`")
            st.markdown("---")
            
            col1, col2 = st.columns(2)
            col1.metric("현재가", stock["price"])
            col2.metric("업종", stock["sector"])
            
            st.markdown("#### 💡 기업 및 발굴 요약")
            st.info(stock["summary"])
            
            # 추가적인 차트나 재무제표 코드가 있다면 이 아래에 넣으시면 됩니다.
            
    else:
        # 아무것도 클릭하지 않았을 때 기본 안내 화면
        with st.container(border=True):
            st.markdown("<br><br>", unsafe_allow_html=True)
            st.info("👈 왼쪽 리스트에서 종목을 클릭하면 상세 내용이 여기에 표시됩니다.")
            st.markdown("<br><br>", unsafe_allow_html=True)
