import json
import pandas as pd
import numpy as np

def normalize_columns(df):
    df.columns = [str(c).strip() for c in df.columns]
    col_map = {
        '날짜': 'Date', '일자': 'Date', '기준일자': 'Date', '거래일': 'Date', 'date': 'Date',
        '종목코드': 'Ticker', '티커': 'Ticker', '단축코드': 'Ticker', '코드': 'Ticker', 'ticker': 'Ticker',
        '종목명': 'Name', '한글종목명': 'Name', 'name': 'Name',
        '시가': 'Open', 'open': 'Open',
        '고가': 'High', 'high': 'High',
        '저가': 'Low', 'low': 'Low',
        '종가': 'Close', '현재가': 'Close', 'close': 'Close',
        '거래량': 'Volume', 'volume': 'Volume',
        '시가총액': 'MarketCap', '상장시가총액': 'MarketCap', 'market_cap': 'MarketCap',
        '거래대금': 'Amount', 'amount': 'Amount'
    }
    df = df.rename(columns=col_map)

    if 'Date' not in df.columns:
        date_cols = [c for c in df.columns if str(c).replace('-', '').replace('/', '').isdigit() and len(str(c).replace('-', '').replace('/', '')) == 8]
        if len(date_cols) >= 10:
            id_vars = [c for c in ['Ticker', 'Name'] if c in df.columns]
            if not id_vars:
                df = df.rename(columns={df.columns[0]: 'Ticker'})
                id_vars = ['Ticker']
            df = df.melt(id_vars=id_vars, value_vars=date_cols, var_name='Date', value_name='Close')

    if 'Date' not in df.columns:
        for c in df.columns:
            sample = str(df[c].dropna().iloc[0]).replace('-', '').replace('/', '')
            if sample.isdigit() and len(sample) == 8 and sample.startswith(('201', '202')):
                df = df.rename(columns={c: 'Date'})
                break

    for num_col in ['Open', 'High', 'Low', 'Close', 'Volume', 'MarketCap', 'Amount']:
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(df[num_col].astype(str).str.replace(',', ''), errors='coerce')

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
    valid_tickers = latest_df[(latest_df['MarketCap'] >= min_cap) & (latest_df['Amount'] >= min_amount)]['Ticker'].unique()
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
    gc_s, gc_r, pb_s, pb_r, bo_s, bo_r = [], [], [], [], [], []
    for _, row in data.iterrows():
        if pd.isna(row['MA120']):
            gc_s.append(0); gc_r.append("")
            pb_s.append(0); pb_r.append("")
            bo_s.append(0); bo_r.append("")
            continue

        align = (row['MA20'] > row['MA60'] > row['MA120'])
        if (row['Prev_MA5'] <= row['Prev_MA20']) and (row['MA5'] > row['MA20']):
            s, r = 40, ["5/20일 골든크로스(40점)"]
            if align: s += 25; r.append("장기 완전정배열(25점)")
            if row['Vol_Ratio'] >= 1.5: s += 20; r.append(f"거래량 {row['Vol_Ratio']}배(20점)")
            if 50 <= row['RSI'] < 70: s += 15; r.append(f"RSI {row['RSI']}(15점)")
            gc_s.append(s); gc_r.append(" + ".join(r))
        else:
            gc_s.append(0); gc_r.append("")

        near_ma20 = abs(row['Low'] - row['MA20']) / row['MA20'] <= 0.02
        bullish = row['Close'] >= row['Open'] and row['Close'] > row['MA20']
        if align and near_ma20 and bullish:
            s, r = 45, ["정배열 20일선 눌림목 지지(45점)"]
            if row['Vol_Ratio'] >= 1.2: s += 20; r.append(f"반등 거래량 {row['Vol_Ratio']}배(20점)")
            if 45 <= row['RSI'] <= 65: s += 20; r.append(f"건전한 조정 RSI {row['RSI']}(20점)")
            if row['MACD'] > row['MACD_Signal']: s += 15; r.append("MACD 우상향(15점)")
            pb_s.append(s); pb_r.append(" + ".join(r))
        else:
            pb_s.append(0); pb_r.append("")

        if pd.notna(row['High_60D']) and row['Close'] > row['High_60D']:
            s, r = 45, ["60일 전고점 종가 돌파(45점)"]
            if row['Vol_Ratio'] >= 2.0: s += 25; r.append(f"폭발적 거래량 {row['Vol_Ratio']}배(25점)")
            elif row['Vol_Ratio'] >= 1.5: s += 15; r.append(f"거래량 {row['Vol_Ratio']}배(15점)")
            if align: s += 15; r.append("정배열 추세(15점)")
            if row['MACD'] > row['MACD_Signal']: s += 15; r.append("MACD 강세(15점)")
            bo_s.append(s); bo_r.append(" + ".join(r))
        else:
            bo_s.append(0); bo_r.append("")

    data['GC_Score'], data['GC_Reason'] = gc_s, gc_r
    data['PB_Score'], data['PB_Reason'] = pb_s, pb_r
    data['BO_Score'], data['BO_Reason'] = bo_s, bo_r
    return data

def backtest_by_col(df, score_col, min_score=75):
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
            if not half and p_buy >= 0.10:
                ret += (p_buy - 0.002) * 0.5
                half = True
            w = 0.5 if half else 1.0
            reason = None
            if p_buy <= -0.05 and not half: reason = "손절(-5%)"
            elif half and p_high <= -0.05: reason = "트레일링스탑"
            elif row['Dead_Cross']: reason = "데드크로스"
            elif i == len(sim_df) - 1: reason = "기간종료"
            if reason:
                ret += (p_buy - 0.002) * w
                trades.append({'매도일': str(row['Date']), '청산사유': reason, '최종수익률(%)': round(ret * 100, 2)})
                in_pos = False
    return pd.DataFrame(trades)

def main():
    raw_df = normalize_columns(pd.read_csv('data/all_stocks.csv.gz', dtype=str))
    filtered_df = filter_liquid_stocks(raw_df)
    
    strategies = {
        'golden_cross': {'name': '골든크로스', 's_col': 'GC_Score', 'r_col': 'GC_Reason'},
        'pullback': {'name': '20일선 눌림목', 's_col': 'PB_Score', 'r_col': 'PB_Reason'},
        'breakout': {'name': '60일 전고점 돌파', 's_col': 'BO_Score', 'r_col': 'BO_Reason'}
    }
    
    results = {k: {'signals': [], 'trades': []} for k in strategies}
    min_score = 75

    for ticker, group in filtered_df.groupby('Ticker'):
        if len(group) < 130:
            continue
        analyzed = score_strategies(prepare_indicators(group))
        last = analyzed.iloc[-1]
        c_cols = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume', 'MA5', 'MA20', 'MA60', 'MA120']
        c_data = analyzed.tail(120)[c_cols].fillna(0).to_dict(orient='records')
        st_name = str(group['Name'].iloc[-1])

        for key, meta in strategies.items():
            if last[meta['s_col']] >= min_score:
                item = {
                    '종목코드': ticker,
                    '종목명': st_name,
                    '종가': int(last['Close']),
                    '시가총액(억)': round(last['MarketCap'] / 100_000_000),
                    '점수': int(last[meta['s_col']]),
                    '발굴사유': last[meta['r_col']],
                    'chart_data': c_data
                }
                results[key]['signals'].append(item)

            t_df = backtest_by_col(analyzed, meta['s_col'], min_score=min_score)
            if not t_df.empty:
                t_df['종목명'] = st_name
                results[key]['trades'].append(t_df)

    final_output = {
        '기준일': str(filtered_df['Date'].max()),
        '대상종목수': int(filtered_df['Ticker'].nunique()),
        'strategies': {}
    }

    for key, meta in strategies.items():
        sigs = sorted(results[key]['signals'], key=lambda x: (x['점수'], x['시가총액(억)']), reverse=True)
        if results[key]['trades']:
            tt = pd.concat(results[key]['trades'], ignore_index=True).sort_values('매도일').reset_index(drop=True)
            tt['누적자산'] = ((1 + (tt['최종수익률(%)'] / 100) * 0.10).cumprod() * 100).round(2)
            tt['Drawdown(%)'] = (((tt['누적자산'] - tt['누적자산'].cummax()) / tt['누적자산'].cummax()) * 100).round(2)
            win_rate = round((len(tt[tt['최종수익률(%)'] > 0]) / len(tt)) * 100, 2)
