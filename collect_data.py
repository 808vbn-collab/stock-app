import os
import time
import pandas as pd
from datetime import datetime, timedelta
from pykrx import stock

DATA_PATH = "data/all_stocks.csv.gz"

def get_latest_trading_day():
    """오늘 기준으로 가장 최근의 실제 주식 거래일(YYYYMMDD) 탐색"""
    today = datetime.now()
    for i in range(10):
        target_str = (today - timedelta(days=i)).strftime("%Y%m%d")
        try:
            df = stock.get_market_ohlcv(target_str, market="KOSPI")
            if not df.empty and df['거래량'].sum() > 0:
                return target_str
        except Exception:
            time.sleep(0.5)
    return None

def fetch_daily_all_stocks(target_date):
    """특정 거래일의 코스피 + 코스닥 전종목 시세 및 시가총액 수집"""
    frames = []
    for market in ["KOSPI", "KOSDAQ"]:
        ohlcv = stock.get_market_ohlcv(target_date, market=market)
        cap = stock.get_market_cap(target_date, market=market)[['시가총액']]
        merged = ohlcv.join(cap, how='left').reset_index()
        
        # 종목명 매핑
        merged['Name'] = merged['티커'].apply(lambda t: stock.get_market_ticker_name(t))
        merged['Date'] = f"{target_date[:4]}-{target_date[4:6]}-{target_date[6:]}"
        
        merged = merged.rename(columns={
            '티커': 'Ticker',
            '시가': 'Open',
            '고가': 'High',
            '저가': 'Low',
            '종가': 'Close',
            '거래량': 'Volume',
            '거래대금': 'Amount',
            '시가총액': 'MarketCap'
        })
        
        # 시가총액 1,000억 이상 유동성 종목만 추려서 용량 최적화
        merged = merged[merged['MarketCap'] >= 100_000_000_000]
        cols = ['Date', 'Ticker', 'Name', 'Open', 'High', 'Low', 'Close', 'Volume', 'Amount', 'MarketCap']
        frames.append(merged[cols])
        time.sleep(1)
        
    return pd.concat(frames, ignore_index=True)

def main():
    target_date = get_latest_trading_day()
    if not target_date:
        print("유효한 최근 거래일을 찾지 못했습니다.")
        return

    formatted_date = f"{target_date[:4]}-{target_date[4:6]}-{target_date[6:]}"
    print(f"수집 대상 거래일: {formatted_date}")

    new_df = fetch_daily_all_stocks(target_date)
    if new_df.empty:
        print("수집된 데이터가 없습니다.")
        return

    if os.path.exists(DATA_PATH):
        old_df = pd.read_csv(DATA_PATH, dtype={'Ticker': str})
        # 기존 데이터에서 동일 날짜가 있다면 중복 방지를 위해 제거 후 병합
        old_df = old_df[old_df['Date'] != formatted_date]
        combined_df = pd.concat([old_df, new_df], ignore_index=True)
    else:
        combined_df = new_df

    # 최근 260거래일(약 1년 1개월)만 유지하여 파일 용량 증가 방지
    recent_dates = sorted(combined_df['Date'].unique())[-260:]
    combined_df = combined_df[combined_df['Date'].isin(recent_dates)]
    combined_df = combined_df.sort_values(['Ticker', 'Date']).reset_index(drop=True)

    os.makedirs("data", exist_ok=True)
    combined_df.to_csv(DATA_PATH, index=False, compression='gzip')
    print(f"저장 완료! 총 {len(combined_df):,}행 (최신일: {formatted_date})")

if __name__ == "__main__":
    main()
