import json
import pandas as pd
import numpy as np

def normalize_columns(df):
    col_map = {
        '날짜': 'Date', '일자': 'Date', 'date': 'Date',
        '종목코드': 'Ticker', '티커': 'Ticker', '단축코드': 'Ticker', 'ticker': 'Ticker',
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
    for num_col in ['Open', 'High', 'Low', 'Close', 'Volume', 'MarketCap', 'Amount']:
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(df[num_col], errors='coerce')
    if 'Amount' not in df.columns and {'Close', 'Volume'}.issubset(df.columns):
        df['Amount'] = df['Close'] * df['Volume']
    if 'MarketCap' not in df.columns:
        df['MarketCap'] = 200_000_000_000
    if 'Name' not in df.columns:
        df['Name'] = df['Ticker']
    df['Ticker'] = df['Ticker'].astype(str).str.zfill(6)
    return df

def filter_liquid_stocks(all_stocks_df, min_cap=100_000_000_000, min_amount=1_000_000_000):
    latest_date = all_stocks_df['Date'].max()
    latest_df = all_stocks_df[all_stocks_df['Date'] == latest_date]
    valid_tickers = latest_df[
        (latest_df['MarketCap'] >= min_cap) & (latest_df['Amount'] >= min_amount)
    ]['Ticker'].unique()
    return all_stocks_df[all_stocks_df['Ticker'].isin(valid_tickers)].copy()

def prepare_indicators(df):
    data = df.copy().sort_values('Date').reset_index(drop=True)
    data['MA5'] = data['Close'].rolling(5).mean()
    data['MA20'] = data['Close'].rolling(20).mean()
    data['MA60'] = data['Close'].rolling(60).mean()
    data['MA120'] = data['Close'].rolling(120).mean()
    data['Vol_MA20'] = data['Volume'].rolling(20).mean()
    data['Vol_Ratio'] = (data['Volume'] / data['Vol_MA20']).round(1)
    data['High_60D'] = data['High'].shift(1).rolling(60).max()
    
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    data['RSI'] = (100 - (100 / (1 + (gain / loss.replace(0, np.nan))))).round(1)
    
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
            gc_scores.append(0); gc_reasons.append("")
            pb_scores.append(0); pb_reasons.append("")
            bo_scores.append(0); bo_reasons.append("")
            continue

        is_full_align = (row['MA20'] > row['MA60'] > row['MA120'])
        
        if (row['Prev_MA5'] <= row['Prev_MA20']) and (row['MA5'] > row['MA20']):
            s, r = 40, ["5/20일 골든크로스(40점)"]
            if is_full_align: s += 25; r.append("장기 완전정배열(25점)")
            if row['Vol_Ratio'] >= 1.5: s += 20; r.append(f"거래량 {row['Vol_Ratio']}배(20점)")
            if 50 <= row['RSI'] < 70: s += 15; r.append(f"RSI {row['RSI']}(15점)")
            gc_scores.append(s); gc_reasons.append(" + ".join(r))
        else:
            gc_scores.append(0); gc_reasons.append("")

        near_ma20 = abs(row['Low'] - row['MA20']) / row['MA20'] <= 0.02
        is_bullish = row['Close'] > row['Open'] and row['Close'] > row['MA20']
        if is_full_align and near_ma20 and is_bullish:
            s, r = 45, ["정배열 20일선 눌림목 양봉지지(45점)"]
            if row['Vol_Ratio'] >= 1.2: s += 20; r.append(f"반등 거래량 {row['Vol_Ratio']}배(20점)")
            if 45 <= row['RSI'] <= 65: s += 20; r.append(f"건전한 조정 RSI {row['RSI']}(20점)")
            if row['MACD'] > row['MACD_Signal']: s += 15; r.append("MACD 우상향(15점)")
            pb_scores.append(s); pb_reasons.append(" + ".join(r))
        else:
            pb_scores.append(0); pb_reasons.append("")

        if pd.notna(row['High_60D']) and row['Close'] > row['High_60D']:
            s, r = 45, ["60일 전고점 종가 돌파(45점)"]
            if row['Vol_Ratio'] >= 2.0: s += 25; r.append(f"폭발적 거래량 {row['Vol_Ratio']}배(25점)")
            elif row['Vol_Ratio'] >= 1.5: s += 15; r.append(f"거래량 {row['Vol_Ratio']}배(15점)")
            if is_full_align: s += 15; r.append("정배열 추세(15점)")
            if row['MACD'] > row['MACD_Signal']: s += 15; r.append("MACD 강세(15점)")
            bo_scores.append(s); bo_reasons.append(" + ".join(r))
        else:
            bo_scores.append(0); bo_reasons.append("")

    data['GC_Score'], data['GC_Reason'] = gc_scores, gc_reasons
    data['PB_Score'], data['PB_Reason'] = pb_scores, pb_reasons
    data['BO_Score'], data['BO_Reason'] = bo_scores, bo_reasons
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
            if p_buy <= stop_loss and not half: reason = "손절(-5%)"
            elif half and p_high <= trailing_stop: reason = "트레일링스탑"
            elif row['Dead_Cross']: reason = "데드크로스"
            elif i == len(sim_df) - 1: reason = "기간종료"
            if reason:
                ret += (p_buy - fee) * w
                trades.append({'매도일': str(row['Date']), '청산사유': reason, '최종수익률(%)': round(ret * 100, 2)})
                in_pos = False
    return pd.DataFrame(trades)

def main():
    # 압축된 all_stocks.csv.gz 파일을 자동으로 불러옵니다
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
        if len(group) < 130: continue
        analyzed = score_strategies(prepare_indicators(group))
        last = analyzed.iloc[-1]
        chart_cols = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume', 'MA5', 'MA20', 'MA60', 'MA120']
        chart_data = analyzed.tail(120)[chart_cols].fillna(0).to_dict(orient='records')

        for key, meta in strategies.items():
            if last[meta['score_col']] >= min_score:
                results[key]['signals'].append({
                    '종목코드': ticker, '종목명': str(group['Name'].iloc[-1]),
                    '종가': int(last['Close']), '시가총액(억)': round(last['MarketCap'] / 100_000_000),
                    '점수': int(last[meta['score_col']]), '발굴사유': last[meta['reason_col']],
                    'chart_data': chart_data
                })
            t_df = backtest_by_col(analyzed, meta['score_col'], min_score=min_score)
            if not t_df.empty:
                t_df['종목명'] = str(group['Name'].iloc[-1])
                results[key]['trades'].append(t_df)

    final_output = {'기준일': str(filtered_df['Date'].max()), '대상종목수': int(filtered_df['Ticker'].nunique()), 'strategies': {}}
    for key, meta in strategies.items():
        sigs = sorted(results[key]['signals'], key=lambda x: (x['점수'], x['시가총액(억)']), reverse=True)
        if results[key]['trades']:
            tt = pd.concat(results[key]['trades'], ignore_index=True).sort_values('매도일').reset_index(drop=True)
            tt['누적자산'] = ((1 + (tt['최종수익률(%)'] / 100) * 0.10).cumprod() * 100).round(2)
            tt['Drawdown(%)'] = (((tt['누적자산'] - tt['누적자산'].cummax()) / tt['누적자산'].cummax()) * 100).round(2)
            win_rate = round((len(tt[tt['최종수익률(%)'] > 0]) / len(tt)) * 100, 2)
            summary = {
                '평균승률(%)': win_rate, '건당평균수익률(%)': round(tt['최종수익률(%)'].mean(), 2),
                '포트폴리오_MDD(%)': round(tt['Drawdown(%)'].min(), 2), '최종누적자산': float(tt['누적자산'].iloc[-1])
            }
            eq = tt[['매도일', '종목명', '청산사유', '최종수익률(%)', '누적자산', 'Drawdown(%)']].to_dict(orient='records')
        else:
            summary, eq = {'평균승률(%)': 0, '건당평균수익률(%)': 0, '포트폴리오_MDD(%)': 0, '최종누적자산': 100.0}, []
            
        final_output['strategies'][key] = {'title': meta['name'], 'summary': summary, 'signals': sigs, 'equity_curve': eq}

    with open('data/scan_result.json', 'w', encoding='utf-8') as f:
        json.dump(final_output, f, ensure_ascii=False, indent=2)

if __name__ == '__main__':
    main()
