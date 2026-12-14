import os
import pandas as pd
import FinanceDataReader as fdr
from datetime import datetime, timedelta

DATA_PATH = "data/all_stocks.csv.gz"

def main():
    # 코스피, 코스닥 상장 전종목 목록 조회 (종목코드, 종목명, 시가총액 포함)
    krx_list = fdr.StockListing('KRX')
    krx_list = krx_list[krx_list['Market'].isin(['KOSPI', 'KOSDAQ'])].copy()
    
    # 시가총액 1,000억 이상 유동성 종목만 선별
    krx_list['Marcap'] = pd.to_numeric(krx_list['Marcap'], errors='coerce')
    target_stocks = krx_list[krx_list['Marcap'] >= 100_000_000_000].copy()
    
    start_str = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d")
    frames = []
    
    for _, row in target_stocks.iterrows():
        ticker = str(row['Code']).zfill(6)
        name = str(row['Name'])
        marcap = row['Marcap']
        try:
            df = fdr.DataReader(ticker, start_str)
            if df.empty:
                continue
            last_row = df.iloc[-1]
            date_str = str(df.index[-1])[:10]
            
            frames.append({
                'Date': date_str,
                'Ticker': ticker,
                'Name': name,
                'Open': int(last_row['Open']),
                'High': int(last_row['High']),
                'Low': int(last_row['Low']),
                'Close': int(last_row['Close']),
                'Volume': int(last_row['Volume']),
                'Amount': int(last_row['Close'] * last_row['Volume']),
                'MarketCap': int(marcap)
            })
        except Exception:
            continue

    if not frames:
        print("수집된 데이터가 없습니다.")
        return

    new_df = pd.DataFrame(frames)
    latest_date = new_df['Date'].max()
    new_df = new_df[new_df['Date'] == latest_date]

    if os.path.exists(DATA_PATH):
        old_df = pd.read_csv(DATA_PATH, dtype={'Ticker': str})
        old_df['Ticker'] = old_df['Ticker'].str.zfill(6)
        old_df = old_df[old_df['Date'] != latest_date]
        combined_df = pd.concat([old_df, new_df], ignore_index=True)
    else:
        combined_df = new_df

    recent_dates = sorted(combined_df['Date'].unique())[-260:]
    combined_df = combined_df[combined_df['Date'].isin(recent_dates)]
    combined_df = combined_df.sort_values(['Ticker', 'Date']).reset_index(drop=True)

    os.makedirs("data", exist_ok=True)
    combined_df.to_csv(DATA_PATH, index=False, compression='gzip')
    print(f"수집 및 병합 완료! 기준일: {latest_date}, 총 {len(combined_df):,}행")

if __name__ == '__main__':
    main()
