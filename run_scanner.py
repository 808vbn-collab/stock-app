import json
import pandas as pd
import numpy as np

def normalize_columns(df):
    df.columns = [str(c).strip() for c in df.columns]
    col_map = {
        '날짜': 'Date', '일자': 'Date', '기준일자': 'Date', '거래일': 'Date', 'date': 'Date',
        '종목코드': 'Ticker', '티커': 'Ticker', '단축코드': 'Ticker', '코드': 'Ticker', 'ticker': 'Ticker',
        '종목명': 'Name', '한글종목명': 'Name', 'name': 'Name',
        '시가': 'Open', 'open': 'Open', '고가': 'High', 'high': 'High',
        '저가': 'Low', 'low': 'Low', '종가': 'Close', '현재가': 'Close', 'close': 'Close',
        '거래량': 'Volume', 'volume': 'Volume',
        '시가총액': 'MarketCap', '상장시가총액': 'MarketCap', 'market_cap': 'MarketCap',
        '거래대금': 'Amount', 'amount': 'Amount'
    }
    df = df.rename(columns=col_map)
    if 'Date' not in df.columns:
        d_cols = [c for c in df.columns if str(c).replace('-', '').replace('/', '').isdigit() and len(str(c).replace('-', '').replace('/', '')) == 8]
        if len(d_cols) >= 10:
            id_v = [c for c in ['Ticker', 'Name'] if c in df.columns] or [df.columns[0]]
            if 'Ticker' not in df.columns: df = df.rename(columns={df.columns[0]: 'Ticker'})
            df = df.melt(id_vars=id_v, value_vars=d_cols, var_name='Date', value_name='Close')
    if 'Date' not in df.columns:
        for c in df.columns:
            s = str(df[c].dropna().iloc[0]).replace('-', '').replace('/', '')
            if s.isdigit() and len(s) == 8 and s.startswith(('201', '202')):
                df = df.rename(columns={c: 'Date'}); break
    for col in ['Open', 'High', 'Low', 'Close', 'Volume', 'MarketCap', 'Amount']:
        if col in df.columns: df[col] = pd.to_numeric(df[col].astype(str).str.replace(',', ''), errors='coerce')
    for ohlc in ['Open', 'High', 'Low']:
        if ohlc not in df.columns: df[ohlc] = df['Close']
    if 'Volume' not in df.columns: df['Volume'] = 100000
    if 'Amount' not in df.columns: df['Amount'] = df['Close'] * df['Volume']
    if 'MarketCap' not in df.columns: df['MarketCap'] = 200_000_000_000
    if 'Ticker' not in df.columns: df['Ticker'] = df.iloc[:, 0]
    if 'Name' not in df.columns: df['Name'] = df['Ticker']
    df['Ticker'] = df['Ticker'].astype(str).str.strip().str.zfill(6)
    df['Date'] = df['Date'].astype(str).str.strip()
    return df.dropna(subset=['Date', 'Close'])

def filter_liquid_stocks(df, min_cap=100_000_000_000, min_amount=1_000_000_000):
    latest = df[df['Date'] == df['Date'].max()]
    valid = latest[(latest['MarketCap'] >= min_cap) & (latest['Amount'] >= min_amount)]['Ticker'].unique()
    return df[df['Ticker'].isin(valid)].copy() if len(valid) > 0 else df.copy()

def prepare_indicators(df):
    d = df.copy().sort_values('Date').reset_index(drop=True)
    for w in (5, 20, 60, 120):
        d[f'MA{w}'] = d['Close'].rolling(w).mean()
    d['Vol_MA20'] = d['Volume'].rolling(20).mean()
    d['Vol_Ratio'] = (d['Volume'] / d['Vol_MA20'].replace(0, np.nan)).fillna(1.0).round(1)
    d['High_60D'] = d['High'].shift(1).rolling(60).max()
    delta = d['Close'].diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    d['RSI'] = (100 - (100 / (1 + (gain / loss.replace(0, np.nan))))).fillna(50.0).round(1)
    d['MACD'] = d['Close'].ewm(span=12, adjust=False).mean() - d['Close'].ewm(span=26, adjust=False).mean()
    d['MACD_Signal'] = d['MACD'].ewm(span=9, adjust=False).mean()
    d['Prev_MA5'], d['Prev_MA20'] = d['MA5'].shift(1), d['MA20'].shift(1)
    d['Dead_Cross'] = (d['Prev_MA5'] >= d['Prev_MA20']) & (d['MA5'] < d['MA20'])
    
    # 연속 유지 일수 및 시작일 계산용 보조 컬럼
    d['Is_Align'] = (d['MA20'] > d['MA60']) & (d['MA60'] > d['MA120'])
    d['Is_RSI50'] = d['RSI'] >= 50
    d['Is_MACD_Bull'] = d['MACD'] > d['MACD_Signal']
    return d

def get_streak_info(d, idx, col_name):
    """idx 시점 기준으로 col_name 조건이 언제부터 며칠 연속 유지되었는지 반환"""
    streak = 0
    start_date = d.loc[idx, 'Date']
    for k in range(idx, -1, -1):
        if bool(d.loc[k, col_name]):
            streak += 1
            start_date = d.loc[k, 'Date']
        else:
            break
    return start_date, streak

def score_strategies(d):
    gc_s, gc_r, pb_s, pb_r, bo_s, bo_r = [], [], [], [], [], []
    for i, row in d.iterrows():
        if pd.isna(row['MA120']):
            gc_s.append(0); gc_r.append(""); pb_s.append(0); pb_r.append(""); bo_s.append(0); bo_r.append(""); continue
        
        dt = str(row['Date'])
        align = bool(row['Is_Align'])
        align_start, align_days = get_streak_info(d, i, 'Is_Align') if align else ("", 0)
        rsi_start, rsi_days = get_streak_info(d, i, 'Is_RSI50') if bool(row['Is_RSI50']) else ("", 0)
        macd_start, macd_days = get_streak_info(d, i, 'Is_MACD_Bull') if bool(row['Is_MACD_Bull']) else ("", 0)

        # 1. 골든크로스
        if (row['Prev_MA5'] <= row['Prev_MA20']) and (row['MA5'] > row['MA20']):
            s = 40
            r = [f"5일/20일 골든크로스(40점) : {dt} 발생 (5일선 {int(row['MA5']):,}원 > 20일선 {int(row['MA20']):,}원 상향 돌파)"]
            if align:
                s += 25
                r.append(f"장기 완전정배열(25점) : {align_start}부터 {align_days}거래일 연속 정배열(20>60>120일선) 유지 중")
            if row['Vol_Ratio'] >= 1.5:
                s += 20
                r.append(f"거래량 {row['Vol_Ratio']}배(20점) : 직전 20일 평균 거래량 대비 {row['Vol_Ratio']}배 급증 ({int(row['Volume']):,}주)")
            if 50 <= row['RSI'] < 70:
                s += 15
                r.append(f"RSI {row['RSI']}(15점) : {rsi_start}부터 {rsi_days}거래일 연속 RSI 50 이상 상승 탄력 유지")
            gc_s.append(s); gc_r.append(" || ".join(r))
        else:
            gc_s.append(0); gc_r.append("")

        # 2. 20일선 눌림목
        if align and (abs(row['Low'] - row['MA20']) / row['MA20'] <= 0.02) and (row['Close'] >= row['Open']) and (row['Close'] > row['MA20']):
            s = 45
            r = [f"정배열 20일선 눌림목 지지(45점) : {dt} 발생 ({align_start}부터 {align_days}일째 정배열 속 20일선 {int(row['MA20']):,}원 지지 반등)"]
            if row['Vol_Ratio'] >= 1.2:
                s += 20
                r.append(f"반등 거래량 {row['Vol_Ratio']}배(20점) : 20일 평균 거래량 대비 {row['Vol_Ratio']}배 수급 유입")
            if 45 <= row['RSI'] <= 65:
                s += 20
                r.append(f"건전한 조정 RSI {row['RSI']}(20점) : 과열 없는 적정 강세 구간 유지")
            if row['MACD'] > row['MACD_Signal']:
                s += 15
                r.append(f"MACD 우상향(15점) : {macd_start}부터 {macd_days}거래일 연속 시그널선 상회 유지")
            pb_s.append(s); pb_r.append(" || ".join(r))
        else:
            pb_s.append(0); pb_r.append("")

        # 3. 60일 전고점 돌파
        if pd.notna(row['High_60D']) and row['Close'] > row['High_60D']:
            s = 45
            r = [f"60일 전고점 종가 돌파(45점) : {dt} 발생 (직전 60일 최고가 {int(row['High_60D']):,}원 상향 돌파)"]
            if row['Vol_Ratio'] >= 2.0:
                s += 25
                r.append(f"폭발적 거래량 {row['Vol_Ratio']}배(25점) : 20일 평균 거래량 대비 {row['Vol_Ratio']}배 대량 거래 동반")
            elif row['Vol_Ratio'] >= 1.5:
                s += 15
                r.append(f"거래량 {row['Vol_Ratio']}배(15점) : 20일 평균 거래량 대비 {row['Vol_Ratio']}배 거래 증가")
            if align:
                s += 15
                r.append(f"장기 완전정배열(15점) : {align_start}부터 {align_days}거래일 연속 정배열 추세 유지")
            if row['MACD'] > row['MACD_Signal']:
                s += 15
                r.append(f"MACD 강세(15점) : {macd_start}부터 {macd_days}거래일 연속 상승 모멘텀 유지")
            bo_s.append(s); bo_r.append(" || ".join(r))
        else:
            bo_s.append(0); bo_r.append("")

    d['GC_Score'], d['GC_Reason'], d['PB_Score'], d['PB_Reason'], d['BO_Score'], d['BO_Reason'] = gc_s, gc_r, pb_s, pb_r, bo_s, bo_r
    return d

def backtest_by_col(df, score_col, min_score=75):
    sim = df.dropna(subset=['MA120']).reset_index(drop=True)
    in_pos, buy_p, high_p, half, ret, trades = False, 0.0, 0.0, False, 0.0, []
    for i in range(len(sim)):
        row = sim.iloc[i]; cp = row['Close']
        if not in_pos:
            if row[score_col] >= min_score and i < len(sim) - 1:
                in_pos, buy_p, high_p, half, ret = True, cp, cp, False, 0.0
        else:
            high_p = max(high_p, cp)
            p_buy, p_high = (cp - buy_p) / buy_p, (cp - high_p) / high_p
            if not half and p_buy >= 0.10: ret += (p_buy - 0.002) * 0.5; half = True
            w = 0.5 if half else 1.0
            reason = "손절(-5%)" if (p_buy <= -0.05 and not half) else ("트레일링스탑" if (half and p_high <= -0.05) else ("데드크로스" if row['Dead_Cross'] else ("기간종료" if i == len(sim) - 1 else None)))
            if reason:
                ret += (p_buy - 0.002) * w
                trades.append({'매도일': str(row['Date']), '청산사유': reason, '최종수익률(%)': round(ret * 100, 2)})
                in_pos = False
    return pd.DataFrame(trades)

def main():
    raw_df = normalize_columns(pd.read_csv('data/all_stocks.csv.gz', dtype=str))
    filtered_df = filter_liquid_stocks(raw_df)
    strategies = {'golden_cross': ('골든크로스', 'GC_Score', 'GC_Reason'), 'pullback': ('20일선 눌림목', 'PB_Score', 'PB_Reason'), 'breakout': ('60일 전고점 돌파', 'BO_Score', 'BO_Reason')}
    results = {k: {'signals': [], 'trades': []} for k in strategies}
    for ticker, group in filtered_df.groupby('Ticker'):
        if len(group) < 130: continue
        analyzed = score_strategies(prepare_indicators(group))
        last = analyzed.iloc[-1]
        c_data = analyzed.tail(120)[['Date', 'Open', 'High', 'Low', 'Close', 'Volume', 'MA5', 'MA20', 'MA60', 'MA120']].fillna(0).to_dict(orient='records')
        st_name = str(group['Name'].iloc[-1])
        for key, (title, s_col, r_col) in strategies.items():
            if last[s_col] >= 75:
                results[key]['signals'].append({'종목코드': ticker, '종목명': st_name, '종가': int(last['Close']), '시가총액(억)': round(last['MarketCap'] / 100_000_000), '점수': int(last[s_col]), '발굴사유': last[r_col], 'chart_data': c_data})
            t_df = backtest_by_col(analyzed, s_col, 75)
            if not t_df.empty: t_df['종목명'] = st_name; results[key]['trades'].append(t_df)

