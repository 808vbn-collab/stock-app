import os
import time
import requests
import pandas as pd
from bs4 import BeautifulSoup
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
            if 'Ticker' not in df.columns: df = df.rename(columns={df.columns[0]: 'Ticker'})
            df = df.melt(id_vars=id_v, value_vars=d_cols, var_name='Date', value_name='Close')
    if 'Date' not in df.columns:
        for c in df.columns:
            s = str(df[c].dropna().iloc[0]).replace('-', '').replace('/', '')
            if s.isdigit() and len(s) == 8 and s.startswith(('201', '202')):
                df = df.rename(columns={c: 'Date'}); break
    if 'Date' not in df.columns:
        df = df.rename(columns={df.columns[0]: 'Date'})
    for ohlc in ['Open', 'High', 'Low']:
        if ohlc not in df.columns and 'Close' in df.columns: df[ohlc] = df['Close']
    if 'Volume' not in df.columns: df['Volume'] = 100000
    if 'Amount' not in df.columns and {'Close', 'Volume'}.issubset(df.columns):
        df['Amount'] = pd.to_numeric(df['Close'], errors='coerce') * pd.to_numeric(df['Volume'], errors='coerce')
    if 'MarketCap' not in df.columns: df['MarketCap'] = 200_000_000_000
    if 'Ticker' not in df.columns: df['Ticker'] = df.iloc[:, 1] if len(df.columns) > 1 else df.iloc[:, 0]
    if 'Name' not in df.columns: df['Name'] = df['Ticker']
    df['Ticker'] = df['Ticker'].astype(str).str.strip().str.zfill(6)
    df['Date'] = df['Date'].apply(format_date_str)
    return df

def get_naver_latest_date():
    """네이버 금융 삼성전자 일별 시세에서 최신 개장일(YYYY-MM-DD) 확인"""
    url = "https://naver.com"
    headers = {'User-Agent': 'Mozilla/5.0'}
    res = requests.get(url, headers=headers, timeout=10)
    soup = BeautifulSoup(res.text, 'html.parser')
    for span in soup.select('table.type2 span.tah.p10.gray03'):
        txt = span.text.strip().replace('.', '-')
        if len(txt) == 10:
            return txt
    kst = timezone(timedelta(hours=9))
    return datetime.now(kst).strftime("%Y-%m-%d")

def fetch_naver_market(sosok, latest_date):
    """네이버 금융 시가총액 페이지(sosok=0 코스피, 1 코스닥)에서 시총 1,000억 이상 종목 고속 수집"""
    headers = {'User-Agent': 'Mozilla/5.0'}
    rows = []
    # 시가총액(억), 시가, 고가, 저가, 거래량, 거래대금(백만) 필드 선택 요청
    base_url = "https://naver.com{}%26page%3D{}&fieldIds=market_sum&fieldIds=open_val&fieldIds=high_val&fieldIds=low_val&fieldIds=quant&fieldIds=amount"
    
    for page in range(1, 25):  # 시총 순 정렬이므로 25페이지(1,250위) 이내에 시총 1,000억 이상 모두 포함
        url = base_url.format(sosok, page)
        res = requests.get(url, headers=headers, timeout=10)
        res.encoding = 'euc-kr'
        soup = BeautifulSoup(res.text, 'html.parser')
        table = soup.select_one('table.type_2')
        if not table:
            break
            
        stop_page = False
        for tr in table.select('tbody tr'):
            tds = tr.select('td')
            if len(tds) < 12:
                continue
            a_tag = tds[1].select_one('a')
            if not a_tag:
                continue
            href = a_tag.get('href', '')
            if 'code=' not in href:
                continue
            ticker = href.split('code=')[-1].strip().zfill(6)
            name = a_tag.text.strip()
            
            def to_int(td):
                t = td.text.strip().replace(',', '')
                return int(t) if t.isdigit() else 0
                
            close_p = to_int(tds[2])
            marcap_eok = to_int(tds[6])   # 시가총액(억원)
            open_p = to_int(tds[7])
            high_p = to_int(tds[8])
            low_p = to_int(tds[9])
            vol = to_int(tds[10])
            amt_million = to_int(tds[11]) # 거래대금(백만원)
            
            if marcap_eok < 1000:  # 시총 1,000억 미만 도달 시 조기 종료
                stop_page = True
                break
                
            if close_p > 0:
                rows.append({
                    'Date': latest_date,
                    'Ticker': ticker,
                    'Name': name,
                    'Open': open_p if open_p > 0 else close_p,
                    'High': high_p if high_p > 0 else close_p,
                    'Low': low_p if low_p > 0 else close_p,
                    'Close': close_p,
                    'Volume': vol,
                    'Amount': amt_million * 1_000_000,
                    'MarketCap': marcap_eok * 100_000_000
                })
        if stop_page:
            break
        time.sleep(0.15)
    return pd.DataFrame(rows)

def main():
    latest_date = get_naver_latest_date()
    print(f"네이버 금융 기준 최신 거래일: {latest_date}")
    
    kospi_df = fetch_naver_market(0, latest_date)
    kosdaq_df = fetch_naver_market(1, latest_date)
    new_df = pd.concat([kospi_df, kosdaq_df], ignore_index=True)
    
    if new_df.empty:
        print("수집된 데이터가 없습니다.")
        return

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
    print(f"네이버 금융 초고속 수집 완료! 기준일: {latest_date}, 수집 종목: {len(new_df)}개, 총 {len(combined_df):,}행")

if __name__ == '__main__':
    main()
