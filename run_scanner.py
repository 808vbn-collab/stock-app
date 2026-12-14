import json
import pandas as pd
import numpy as np

def normalize_columns(df):
    df.columns = [str(c).strip() for c in df.columns]
    col_map = {
        '날짜': 'Date', '일자': 'Date', '기준일자': 'Date', '거래일': 'Date', '거래일자': 'Date', 'date': 'Date', 'Date': 'Date',
        '종목코드': 'Ticker', '티커': 'Ticker', '단축코드': 'Ticker', '코드': 'Ticker', 'ticker': 'Ticker', 'Ticker': 'Ticker',
        '종목명': 'Name', '한글종목명': 'Name', '한글종목약명': 'Name', 'name': 'Name', 'Name': 'Name',
        '시가': 'Open', 'open': 'Open', 'Open': 'Open',
        '고가': 'High', 'high': 'High', 'High': 'High',
        '저가': 'Low', 'low': 'Low', 'Low': 'Low',
        '종가': 'Close', '현재가': 'Close', 'close': 'Close', 'Close': 'Close',
        '거래량': 'Volume', 'volume': 'Volume', 'Volume': 'Volume',
        '시가총액': 'MarketCap', '상장시가총액': 'MarketCap', 'market_cap': 'MarketCap', 'MarketCap': 'MarketCap',
        '거래대금': 'Amount', 'amount': 'Amount', 'Amount': 'Amount'
    }
    df = df.rename(columns=col_map)

    if 'Date' not in df.columns:
        date_like_cols = [c for c in df.columns if str(c).replace('-', '').replace('/', '').isdigit() and len(str(c).replace('-', '').replace('/', '')) == 8]
        if len(date_like_cols) >= 10:
            id_vars = [c for c in ['Ticker', 'Name'] if c in df.columns]
            if not id_vars:
                df = df.rename(columns={df.columns[0]: 'Ticker'})
                id_vars = ['Ticker']
            df = df.melt(id_vars=id_vars, value_vars=date_like_cols, var_name='Date', value_name='Close')

    if 'Date' not in df.columns:
        for c in df.columns:
            sample = str(df[c].dropna().iloc[0]).replace('-', '').replace('/', '')
            if sample.isdigit() and len(sample) == 8 and sample.startswith(('201', '202')):
                df = df.rename(columns={c: 'Date'})
                break

    if 'Date' not in df.columns:
        raise KeyError(f"날짜 컬럼을 찾을 수 없습니다. 현재 CSV 컬럼 목록: {list(df.columns)}")

    for num_col in ['Open', 'High', 'Low', 'Close', 'Volume', 'MarketCap', 'Amount']:
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(df[num_col].astype(str).str.replace(',', ''), errors='coerce')

    if 'Close' not in df.columns:
        raise KeyError(f"종가(Close) 컬럼을 찾을 수 없습니다. 현재 CSV 컬럼 목록: {list(df.columns)}")

    for ohlc in ['Open', 'High', 'Low']:
        if ohlc not in df.columns:
            df[ohlc] = df['Close']
    if 'Volume' not in df.columns:
        df['Volume'] = 100000
    if 'Amount' not in df.columns:
        df['Amount'] = df['Close'] * df['Volume']
    if 'MarketCap' not in df.columns:
        df['MarketCap'] = 200_000_000_000
    if 'Ticker' not in df.columns:
        df['Ticker'] = df.iloc[:, 0]
    if 'Name' not in df.columns:
        df['Name'] = df['Ticker']

    df['Ticker'] = df['Ticker'].astype(str).str.strip().str.zfill(6)
    df['Date'] = df['Date'].astype(str).str.strip()
    return df.dropna(subset=['Date', 'Close'])

def filter_liquid_stocks(all_stocks_df, min_cap=100_000_000_000, min_amount=1_000_000_000):
    latest_date = all_stocks_df['Date'].max()
    latest_df = all_stocks_df[all_stocks_df['Date'] == latest_date]
    valid_tickers = latest_df[
        (latest_df['MarketCap'] >= min_cap) & (latest_df['Amount'] >= min_amount)
    ]['Ticker'].unique()
    if len(valid_tickers) == 0:
        return all_stocks_df.copy()
    return all_stocks_df[all_stocks_df['Ticker'].isin(valid_tickers)].copy()

def prepare_indicators(df):
    data = df.copy().sort_values('Date').reset_index(drop=True)
    data['MA5'] = data['Close'].rolling(5).mean()
    data['MA20'] = data['Close'].rolling(20).mean()
    data['MA60'] = data['Close'].rolling(60).mean()
    data['MA120'] = data['Close'].rolling(120).mean()
    data['Vol_MA20'] = data['Volume'].rolling(20).mean()
    data['Vol_Ratio'] = (data['Volume'] / data['Vol_MA20'].replace(0, np.nan)).fillna(1.0).round(1)
    data['High_60D'] = data['High'].shift(1).rolling(60).max()
    
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    data['RSI'] = (100 - (100 / (1 + (gain / loss.replace(0, np.nan))))).fillna(50.0).round(1)
    
    ema12 = data['Close'].ewm(span=12, adjust=False).mean()
    ema26 = data['Close'].ewm(span=26, adjust=False).mean()
    data['MACD'] = ema12 - ema26
    data['MACD_Signal'] = data['MACD'].ewm(span=9, adjust=False).mean()
    
    data['Prev_MA5'] = data['MA5'].shift(1)
    data['Prev_MA20'] = data['MA20'].shift(1)
    data['Dead_Cross'] = (data['Prev_MA5'] >= data['Prev_MA20']) & (data['MA5'] < data['MA20'])
    return data

def score_strategies(data):
    gc_scores, gc_reasons = [], []
    pb_scores, pb_reasons = [], []
    bo_scores, bo_reasons = [], []

    for _, row in data.iterrows():
        if pd.isna(row['MA120']):
            gc_scores.append(0)
            gc_reasons.append("")
            pb_scores.append(0)
            pb_reasons.append("")
            bo_scores.append(0)
            bo_reasons.append("")
            continue

        is_full_align = (row['MA20'] > row['MA60'] > row['MA120'])
        
        if (row['Prev_MA5'] <= row['Prev_MA20']) and (row['MA5'] > row['MA20']):
            s, r = 40, ["5/20일 골든크로스(40점)"]
            if is_full_align:
                s += 25
                r.append("장기 완전정배열(25점)")
            if row['Vol_Ratio'] >= 1.5:
                s += 20
                r.append(f"거래량 {row['Vol_Ratio']}배(20점)")
            if 50 <= row['RSI'] < 70:
                s += 15
                r.append(f"RSI {row['RSI']}(15점)")
            gc_scores.append(s)
            gc_reasons.append(" + ".join(r))
        else:
            gc_scores.append(0)
            gc_reasons.append("")

        near_ma20 = abs(row['Low'] - row['MA20']) / row['MA20'] <= 0.02
        is_bullish = row['Close'] >= row['Open'] and row['Close'] > row['MA20']
        if is_full_align and near_ma20 and is_bullish:
            s, r = 45, ["정배열 20일선 눌림목 지지(45점)"]
            if row['Vol_Ratio'] >= 1.2:
                s += 20
                r.append(f"반등 거래량 {row['Vol_Ratio']}배(20점)")
            if 45 <= row['RSI'] <= 65:
                s += 20
                r.append(f"건전한 조정 RSI {row['RSI']}(20점)")
            if row['MACD'] > row['MACD_Signal']:
                s += 15
                r.append("MACD 우상향(15점)")
            pb_scores.append(s)
            pb_reasons.append(" + ".join(r))
        else:
            pb_scores.append(0)
            pb_reasons.append("")

        if pd.notna(row['High_60D']) and row['Close'] > row['High_60D']:
            s, r = 45, ["60일 전고점 종가 돌파(45점)"]
            if row['Vol_Ratio'] >= 2.0:
                s += 25
                r.append(f"폭발적 거래량 {row['Vol_Ratio']}배(25점)")
            elif row['Vol_Ratio'] >= 1.5:
                s += 15
                r.append(f"거래량 {row['Vol_Ratio']}배(15점)")
            if is_full_align:
                s += 15
                r.append("정배열 추세(15점)")
            if row['MACD'] > row['MACD_Signal']:
                s += 15
                r.append("MACD 강세(15점)")
            bo_scores.append(s)
            bo_reasons.append(" + ".join(r))
        else:
            bo_scores.append(0)
            bo_reasons.append("")

    data['GC_Score'] = gc_scores
    data['GC_Reason'] = gc_reasons
    data['PB_Score'] = pb_scores
    data['PB_Reason'] = pb_reasons
    data['BO_Score'] = bo_scores
    data['BO_Reason'] = bo_reasons
    return data

def backtest_by_col(df, score_col, min_score=75, stop_loss=-0.05, take_profit=0.10, trailing_stop=-0.05, fee=0.002):
    sim_df = df.dropna(subset=['MA120']).reset_index(drop=True)
    in_pos, buy_p, high_p, half, ret = False, 0.0, 0.0, False, 0.0
    trades = []
    for i in range(len(sim_df)):
        row = sim_df.iloc[i]
        cp = row['Close']
        if not in_pos:
            if row[score_col] >= min_score and i < len(sim_df) - 1:
                in_pos, buy_p, high_p, half, ret = True, cp, cp, False, 0.0
        else:
            high_p = max(high_p, cp)
            p_buy = (cp - buy_p) / buy_p
            p_high = (cp - high_p) / high_p
            if not half and p_buy >= take_profit:
                ret += (p_buy - fee) * 0.5
                half = True
            w = 0.5 if half else 1.0
            reason = None
            if p_buy <= stop_loss and not half:
                reason = "손절(-5%)"
            elif half and p_high <= trailing_stop:
                reason = "트레일링스탑"
            elif row['Dead_Cross']:
                reason = "데드크로스"
            elif i == len(sim_df) - 1:
                reason = "기간종료"
            if reason:
                ret += (p_buy - fee) * w
                trades.append({'매도일': str(row['Date']), '청산사유': reason, '최종수익률(%)': round(ret * 100, 2)})
                in_pos = False
    return pd.DataFrame(trades)

def main():
    raw_df = normalize_columns(pd.read_csv('data/all_stocks.csv.gz', dtype=str))
    filtered_df = filter_liquid_stocks(raw_df)
    
    strategies = {
        'golden_cross': {'name': '골든크로스', 'score_col': 'GC_Score', 'reason_col': 'GC_Reason'},
        'pullback': {'name': '20일선 눌림목', 'score_col': 'PB_Score', 'reason_col': 'PB_Reason'},
        'breakout': {'name': '60일 전고점 돌파', 'score_col': 'BO_Score', 'reason_col': 'BO_Reason'}
    }
    
    results = {k: {'signals': [], 'trades': []} for k in strategies}
    min_score = 75

    for ticker, group in filtered_df.groupby('Ticker'):
        if len(group) < 130:
            continue
        analyzed = score_strategies(prepare_indicators(group))
        last = analyzed.iloc[-1]
        chart_cols = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume', 'MA5', 'MA20', 'MA60', 'MA120']
        chart_data = analyzed.tail(120)[chart_cols].fillna(0).to_dict(orient='records')

        for key, meta in strategies.items():
            if last[meta['score_col']] >= min_score:
                results[key]['signals'].append({
                    '종목코드': ticker,
