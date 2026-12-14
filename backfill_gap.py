import os
import time
import requests
import pandas as pd
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

DATA_PATH = "data/all_stocks.csv.gz"
NAVER_HOST = "https://finance" + ".naver.com"

def fetch_recent_20d(info):
    ticker, name, marcap = info
    headers = {'User-Agent': 'Mozilla/5.0'}
    rows = []
    for page in (1, 2):
        url = f"{NAVER_HOST}/item/sise_day.naver?code={ticker}&page={page}"
        try:
            res = requests.get(url, headers=headers, timeout=8)
            soup = BeautifulSoup(res.text, 'html.parser')
            for tr in soup.select('table.type2 tr'):
                tds = tr.select('td')
                if len(tds) < 7: continue
                dt_txt = tds[0].text.strip().replace('.', '-')
                if len(dt_txt) != 10 or dt_txt < "2026-11-28" or dt_txt >= "2026-12-14":
                    continue
                def to_int(td):
                    t = td.text.strip().replace(',', '')
                    return int(t) if t.isdigit() else 0
                c = to_int(tds[1])
                o = to_int(tds[3])
                h = to_int(tds[4])
                l = to_int(tds[5])
                v = to_int(tds[6])
                if c > 0:
                    rows.append({
                        'Date': dt_txt, 'Ticker': ticker, 'Name': name,
                        'Open': o if o > 0 else c, 'High': h if h > 0 else c,
                        'Low': l if l > 0 else c, 'Close': c,
                        'Volume': v, 'Amount': c * v, 'MarketCap': marcap
                    })
        except Exception:
            pass
        time.sleep(0.05)
    return rows

def main():
    df = pd.read_csv(DATA_PATH, dtype={'Ticker': str})
    df['Ticker'] = df['Ticker'].str.zfill(6)
    latest = df[df['Date'] == df['Date'].max()]
    targets = [(r['Ticker'], r['Name'], int(float(r['MarketCap']))) for _, r in latest.iterrows()]
    
    all_gap_rows = []
    with ThreadPoolExecutor(max_workers=15) as ex:
        for res in ex.map(fetch_recent_20d, targets):
            all_gap_rows.extend(res)
            
    if all_gap_rows:
        gap_df = pd.DataFrame(all_gap_rows)
        combined = pd.concat([df, gap_df], ignore_index=True)
        combined = combined.drop_duplicates(subset=['Ticker', 'Date'], keep='last')
        combined = combined.sort_values(['Ticker', 'Date']).reset_index(drop=True)
        combined.to_csv(DATA_PATH, index=False, compression='gzip')
        print(f"빈 날짜(11/28~12/13) 복구 완료! 추가된 행: {len(gap_df):,}행")

if __name__ == '__main__':
    main()
