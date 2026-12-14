import os
import pandas as pd
import FinanceDataReader as fdr
from datetime import datetime, timezone, timedelta

DATA_PATH = "data/all_stocks.csv.gz"

def main():
    # 1. 단 1회 호출로 코스피·코스닥 전종목 당일 시세 일괄 조회 (약 3초 소요)
    krx = fdr.StockListing('KRX')
    krx = krx[krx['Market'].isin(['KOSPI', 'KOSDAQ'])].copy()
    
    # 시가총액 1,000억 이상 유동성 종목 필터링
    krx['Marcap'] = pd.to_numeric(krx['Marcap'], errors='coerce')
    krx = krx[krx['Marcap'] >= 100_000_000_000].copy()
    
    # 한국시간(KST) 기준 오늘 날짜 또는 최신 영업일 추출
    kst = timezone(timedelta(hours=9))
    today_kst = datetime.now(kst).strftime("%Y-%m-%d")
    
    # 대표 종목(삼성전자 005930)으로 실제 가장 최근 개장일(거래일) 확인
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
        old_df = pd.read_csv(DATA_PATH, dtype={'Ticker': str})
        old_df['Ticker'] = old_df['Ticker'].astype(str).str.strip().str.zfill(6)
        old_df = old_df[old_df['Date'] != latest_date]
        combined_df = pd.concat([old_df, new_df], ignore_index=True)
    else:
        combined_df = new_df

    # 최근 260거래일(약 1년) 데이터만 유지
    recent_dates = sorted(combined_df['Date'].unique())[-260:]
    combined_df = combined_df[combined_df['Date'].isin(recent_dates)]
    combined_df = combined_df.sort_values(['Ticker', 'Date']).reset_index(drop=True)

    os.makedirs("data", exist_ok=True)
    combined_df.to_csv(DATA_PATH, index=False, compression='gzip')
    print(f"초고속 수집 완료! 기준일: {latest_date}, 총 {len(combined_df):,}행")

if __name__ == '__main__':
    main()
