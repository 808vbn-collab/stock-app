import os
import pandas as pd
import FinanceDataReader as fdr
from datetime import datetime, timezone, timedelta

DATA_PATH = "data/all_stocks.csv.gz"

def format_date_str(val):
    s = str(val).strip().replace('/', '-')
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return s[:10]

def normalize_old_df(df):
    df.columns = [str(c).strip() for c in df.columns]
    col_map = {
        '날짜': 'Date', '일자': 'Date', '기준일자': 'Date', '거래일': 'Date', '거래일자': 'Date', 'date': 'Date',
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
            if 'Ticker' not in df.columns:
                df = df.rename(columns={df.columns[0]: 'Ticker'})
            df = df.melt(id_vars=id_v, value_vars=d_cols, var_name='Date', value_name='Close')

    if 'Date' not in df.columns:
        for c in df.columns:
            s = str(df[c].dropna().iloc[0]).replace('-', '').replace('/', '')
            if s.isdigit() and len(s) == 8 and s.startswith(('201', '202')):
                df = df.rename(columns={c: 'Date'})
                break

    if 'Date' not in df.columns:
        df = df.rename(columns={df.columns[0]: 'Date'})

    for ohlc in ['Open', 'High', 'Low']:
        if ohlc not in df.columns and 'Close' in df.columns:
            df[ohlc] = df['Close']
    if 'Volume' not in df.columns:
        df['Volume'] = 100000
    if 'Amount' not in df.columns and {'Close', 'Volume'}.issubset(df.columns):
        df['Amount'] = pd.to_numeric(df['Close'], errors='coerce') * pd.to_numeric(df['Volume'], errors='coerce')
    if 'MarketCap' not in df.columns:
        df['MarketCap'] = 200_000_000_000
    if 'Ticker' not in df.columns:
        df['Ticker'] = df.iloc[:, 1] if len(df.columns) > 1 else df.iloc[:, 0]
    if 'Name' not in df.columns:
        df['Name'] = df['Ticker']

    df['Ticker'] = df['Ticker'].astype(str).str.strip().str.zfill(6)
    df['Date'] = df['Date'].apply(format_date_str)
    return df

def main():
    krx = fdr.StockListing('KRX')
    krx = krx[krx['Market'].isin(['KOSPI', 'KOSDAQ'])].copy()
    
    krx['Marcap'] = pd.to_numeric(krx['Marcap'], errors='coerce')
    krx = krx[krx['Marcap'] >= 100_000_000_000].copy()
    
    kst = timezone(timedelta(hours=9))
    today_kst = datetime.now(kst).strftime("%Y-%m-%d")
    
    ref_df = fdr.DataReader('005930', (datetime.now(kst) - timedelta(days=10)).strftime("%Y-%m-%d"))
    latest_date = str(ref_df.index[-1])[:10] if not ref_df.empty else today_kst

    new_df = pd.DataFrame({
        'Date': latest_date,
        'Ticker': krx['Code'].astype(str).str.strip().str.zfill(6),
        'Name': krx['Name'].astype(str).str.strip(),
        'Open': pd.to_numeric(krx['Open'], errors='coerce').fillna(0).astype(int),
        'High': pd.to_numeric(krx['High'], errors='coerce').fillna(0).astype(int),
        'Low': pd.to_numeric(krx['Low'], errors='coerce').fillna(0).astype(int),
        'Close': pd.to_numeric(krx['Close'], errors='coerce').fillna(0).astype(int),
        'Volume': pd.to_numeric(krx['Volume'], errors='coerce').fillna(0).astype(int),
        'Amount': pd.to_numeric(krx['Amount'], errors='coerce').fillna(0).astype(int),
        'MarketCap': krx['Marcap'].fillna(0).astype(int)
    })
    new_df = new_df[new_df['Close'] > 0].copy()

    if os.path.exists(DATA_PATH):
        old_df = normalize_old_df(pd.read_csv(DATA_PATH, dtype=str))
        old_df = old_df[old_df['Date'] != latest_date]
        cols = ['Date', 'Ticker', 'Name', 'Open', 'High', 'Low', 'Close', 'Volume', 'Amount', 'MarketCap']
        valid_cols = [c for c in cols if c in old_df.columns]
        combined_df = pd.concat([old_df[valid_cols], new_df], ignore_index=True)
    else:
        combined_df = new_df

    recent_dates = sorted(combined_df['Date'].unique())[-260:]
    combined_df = combined_df[combined_df['Date'].isin(recent_dates)]
    combined_df = combined_df.sort_values(['Ticker', 'Date']).reset_index(drop=True)

    os.makedirs("data", exist_ok=True)
    combined_df.to_csv(DATA_PATH, index=False, compression='gzip')
    print(f"초고속 수집 완료! 기준일: {latest_date}, 총 {len(combined_df):,}행")

if __name__ == '__main__':
    main()
