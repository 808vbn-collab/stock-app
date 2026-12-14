import json
import pandas as pd
import numpy as np

def normalize_columns(df):
    df.columns = [str(c).strip() for c in df.columns]
    cmap = {'날짜': 'Date', '일자': 'Date', 'date': 'Date', '종목코드': 'Ticker', '티커': 'Ticker', 'ticker': 'Ticker', '종목명': 'Name', 'name': 'Name', '시가': 'Open', 'open': 'Open', '고가': 'High', 'high': 'High', '저가': 'Low', 'low': 'Low', '종가': 'Close', 'close': 'Close', '거래량': 'Volume', 'volume': 'Volume', '시가총액': 'MarketCap', 'market_cap': 'MarketCap', '거래대금': 'Amount', 'amount': 'Amount'}
    df = df.rename(columns=cmap)
    for col in ('Open', 'High', 'Low', 'Close', 'Volume', 'MarketCap', 'Amount'):
        if col in df.columns: df[col] = pd.to_numeric(df[col].astype(str).str.replace(',', ''), errors='coerce')
    for ohlc in ('Open', 'High', 'Low'):
        if ohlc not in df.columns: df[ohlc] = df['Close']
    if 'Volume' not in df.columns: df['Volume'] = 100000
    if 'Amount' not in df.columns: df['Amount'] = df['Close'] * df['Volume']
    if 'MarketCap' not in df.columns: df['MarketCap'] = 200_000_000_000
    df['Ticker'] = df['Ticker'].astype(str).str.strip().str.zfill(6)
    df['Date'] = df['Date'].astype(str).str.strip()
    return df.dropna(subset=('Date', 'Close'))

def filter_liquid(df, min_cap=100_000_000_000, min_amt=1_500_000_000):
    lat = df[df['Date'] == df['Date'].max()]
    val = lat[(lat['MarketCap'] >= min_cap) & (lat['Amount'] >= min_amt)]['Ticker'].unique()
    return df[df['Ticker'].isin(val)].copy() if len(val) > 0 else df.copy()

def prep_ind(df):
    d = df.copy().sort_values('Date').reset_index(drop=True)
    for w in (5, 20, 60, 120): d[f'MA{w}'] = d['Close'].rolling(w).mean()
    d['Vol_MA20'] = d['Volume'].rolling(20).mean()
    d['Vol_Ratio'] = (d['Volume'] / d['Vol_MA20'].replace(0, np.nan)).fillna(1.0).round(1)
    d['High_60D'] = d['High'].shift(1).rolling(60).max()
    d['High_120D'] = d['High'].shift(1).rolling(120).max()
    dl = d['Close'].diff()
    gn, ls = dl.where(dl > 0, 0).rolling(14).mean(), (-dl.where(dl < 0, 0)).rolling(14).mean()
    d['RSI'] = (100 - (100 / (1 + (gn / ls.replace(0, np.nan))))).fillna(50.0).round(1)
    d['MACD'] = d['Close'].ewm(span=12, adjust=False).mean() - d['Close'].ewm(span=26, adjust=False).mean()
    d['MACD_Sig'] = d['MACD'].ewm(span=9, adjust=False).mean()
    d['Prev_MA5'], d['Prev_MA20'] = d['MA5'].shift(1), d['MA20'].shift(1)
    d['Dead_Cross'] = (d['Prev_MA5'] >= d['Prev_MA20']) & (d['MA5'] < d['MA20'])
    d['Is_Align'] = (d['MA20'] > d['MA60']) & (d['MA60'] > d['MA120'])
    d['Is_MidAlign'] = d['MA20'] > d['MA60']
    d['Is_RSI50'] = d['RSI'] >= 50
    d['Is_MACD'] = d['MACD'] > d['MACD_Sig']
    return d

def get_stk(d, idx, col):
    st, sdt = 0, d.loc[idx, 'Date']
    for k in range(idx, -1, -1):
        if bool(d.loc[k, col]): st += 1; sdt = d.loc[k, 'Date']
        else: break
    return sdt, st

def score_all(d):
    gc_s, gc_r, pb_s, pb_r, bo_s, bo_r = list(), list(), list(), list(), list(), list()
    for i, r in d.iterrows():
        if pd.isna(r['MA120']) or r['Close'] < r['MA60']:
            gc_s.append(0); gc_r.append(""); pb_s.append(0); pb_r.append(""); bo_s.append(0); bo_r.append(""); continue
        dt, al, mal = str(r['Date']), bool(r['Is_Align']), bool(r['Is_MidAlign'])
        ad, ay = get_stk(d, i, 'Is_Align') if al else ("", 0)
        mad, may = get_stk(d, i, 'Is_MidAlign') if mal else ("", 0)
        rd, ry = get_stk(d, i, 'Is_RSI50') if bool(r['Is_RSI50']) else ("", 0)
        md, my = get_stk(d, i, 'Is_MACD') if bool(r['Is_MACD']) else ("", 0)
        vr, vl, ae = r['Vol_Ratio'], int(r['Volume']), round(r['Amount'] / 100_000_000)

        if (r['Prev_MA5'] <= r['Prev_MA20']) and (r['MA5'] > r['MA20']) and (vr >= 1.5):
            s, t = 40, [f"5일/20일 골든크로스(40점) : {dt} 발생 (5일선 {int(r['MA5']):,}원 > 20일선 {int(r['MA20']):,}원 돌파)"]
            if al: s += 25; t.append(f"장기 완전정배열(25점) : {ad}부터 {ay}거래일 연속 정배열 유지 중")
            else: s += 10; t.append(f"중기 상승추세(10점) : 60일선({int(r['MA60']):,}원) 상회 중")
            if vr >= 2.0: s += 25; t.append(f"거래량 {vr}배(25점) : 20일 평균 대비 {vr}배 폭발 급증 ({vl:,}주)")
            else: s += 15; t.append(f"거래량 {vr}배(15점) : 20일 평균 대비 {vr}배 급증 ({vl:,}주)")
            if 50 <= r['RSI'] < 70: s += 10; t.append(f"RSI {r['RSI']}(10점) : {rd}부터 {ry}거래일 연속 RSI 50 이상 상승 탄력")
            else: t.append(f"RSI {r['RSI']}(0점) : 적정 탄력 구간(50~70) 외")
            gc_s.append(s); gc_r.append(" || ".join(t))
        else: gc_s.append(0); gc_r.append("")

        gap_20 = (r['Low'] - r['MA20']) / r['MA20']
        if mal and (-0.03 <= gap_20 <= 0.035) and (r['Close'] >= r['Open']) and (r['Close'] > r['MA20']):
            s, t = 50, [f"20일선 눌림목 양봉지지(50점) : {dt} 발생 ({mad}부터 {may}일째 20>60일 정배열 속 20일선 {int(r['MA20']):,}원 지지)"]
            if al: s += 15; t.append(f"장기 완전정배열(15점) : {ad}부터 {ay}거래일 연속 20>60>120일 정배열 유지")
            else: t.append("장기 완전정배열(0점) : 중기 정배열(20>60일선) 단계")
            if vr >= 1.2: s += 15; t.append(f"반등 거래량 {vr}배(15점) : 20일 평균 대비 {vr}배 수급 유입 ({vl:,}주)")
            elif vr <= 0.8: s += 10; t.append(f"건전한 거래량 감소 {vr}배(10점) : 매물 소화 후 조용한 지지 ({vl:,}주)")
            else: t.append(f"거래량 {vr}배(0점) : 평균 수준 거래량 ({vl:,}주)")
            if 45 <= r['RSI'] <= 68: s += 10; t.append(f"건전한 조정 RSI {r['RSI']}(10점) : 과열 없는 적정 강세 구간")
            else: t.append(f"RSI {r['RSI']}(0점) : 적정 조정 구간(45~68) 외")
            if r['MACD'] > r['MACD_Sig']: s += 10; t.append(f"MACD 우상향(10점) : {md}부터 {my}거래일 연속 시그널선 상회")
            else: t.append("MACD(0점) : 시그널선 하회 상태")
            pb_s.append(s); pb_r.append(" || ".join(t))
        else: pb_s.append(0); pb_r.append("")

        nw = (r['High'] > 0) and (r['Close'] >= r['High'] * 0.95)
        no = (r['MA20'] > 0) and (r['Close'] <= r['MA20'] * 1.20)
        if pd.notna(r['High_60D']) and (r['Close'] > r['High_60D']) and (vr >= 1.5) and (ae >= 50) and nw and no:
            dp = round((r['Close'] / r['MA20']) * 100, 1)
            s, t = 55, [f"60일 전고점 돌파(55점) : {dt} 발생 (60일 고점 {int(r['High_60D']):,}원 돌파, 이격 {dp}%)"]
            if ae >= 150 and vr >= 2.0: s += 20; t.append(f"대형 수급 폭발(20점) : 거래대금 {ae:,}억, 거래량 {vr}배 ({vl:,}주)")
            elif ae >= 50: s += 10; t.append(f"수급 유입(10점) : 거래대금 {ae:,}억, 거래량 {vr}배 ({vl:,}주)")
            if al: s += 15; t.append(f"장기 완전정배열(15점) : {ad}부터 {ay}거래일 연속 정배열 유지")
            else: t.append("장기 완전정배열(0점) : 부분 정배열 상태")
            if pd.notna(r['High_120D']) and (r['Close'] > r['High_120D']): s += 10; t.append(f"120일 반기 신고가 돌파(10점) : 직전 120일 고점({int(r['High_120D']):,}원) 돌파")
            elif r['MACD'] > r['MACD_Sig']: s += 5; t.append(f"MACD 강세(5점) : {md}부터 {my}거래일 연속 상승 모멘텀 유지")
            bo_s.append(s); bo_r.append(" || ".join(t))
        else: bo_s.append(0); bo_r.append("")

    d['GC_Score'], d['GC_Reason'], d['PB_Score'], d['PB_Reason'], d['BO_Score'], d['BO_Reason'] = gc_s, gc_r, pb_s, pb_r, bo_s, bo_r
    return d

def bt_col(df, scol, mcut=85):
    sim = df.dropna(subset=('MA120',)).reset_index(drop=True)
    pos, bp, hp, hf, rt, tr = False, 0.0, 0.0, False, 0.0, list()
    for i in range(len(sim)):
        r = sim.iloc[i]; cp = r['Close']
        if not pos:
            if r[scol] >= mcut and i < len(sim) - 1: pos, bp, hp, hf, rt = True, cp, cp, False, 0.0
        else:
            hp = max(hp, cp); pb, ph = (cp - bp) / bp, (cp - hp) / hp
            if not hf and pb >= 0.15: rt += (pb - 0.002) * 0.5; hf = True
            w = 0.5 if hf else 1.0
            rs = "손절(-7%)" if (pb <= -0.07 and not hf) else ("익절후_트레일링(-7%)" if (hf and ph <= -0.07) else ("데드크로스" if r['Dead_Cross'] else ("기간종료" if i == len(sim) - 1 else None)))
            if rs: rt += (pb - 0.002) * w; tr.append({'매도일': str(r['Date']), '청산사유': rs, '최종수익률(%)': round(rt * 100, 2)}); pos = False
    return pd.DataFrame(tr)

def main():
    f_df = filter_liquid(normalize_columns(pd.read_csv('data/all_stocks.csv.gz', dtype=str)))
    st_map = {'golden_cross': ('골든크로스', 'GC_Score', 'GC_Reason'), 'pullback': ('20일선 눌림목', 'PB_Score', 'PB_Reason'), 'breakout': ('60일 전고점 돌파', 'BO_Score', 'BO_Reason')}
    res = {k: {'signals': list(), 'trades': list()} for k in st_map}
    for tk, grp in f_df.groupby('Ticker'):
        if len(grp) < 130: continue
        an = score_all(prep_ind(grp)); lt = an.iloc[-1]
        cd = an.tail(120)[['Date', 'Open', 'High', 'Low', 'Close', 'Volume', 'MA5', 'MA20', 'MA60', 'MA120']].fillna(0).to_dict(orient='records')
        nm = str(grp['Name'].iloc[-1])
        for k, (ti, sc, rc) in st_map.items():
            if lt[sc] >= 85: res[k]['signals'].append({'종목코드': tk, '종목명': nm, '종가': int(lt['Close']), '시가총액(억)': round(lt['MarketCap'] / 100_000_000), '점수': int(lt[sc]), '발굴사유': lt[rc], 'chart_data': cd})
            td = bt_col(an, sc, 85)
            if not td.empty: td['종목명'] = nm; res[k]['trades'].append(td)
    out = {'기준일': str(f_df['Date'].max()), '대상종목수': int(f_df['Ticker'].nunique()), 'strategies': dict()}
    for k, (ti, _, _) in st_map.items():
        sg = sorted(res[k]['signals'], key=lambda x: (x['점수'], x['시가총액(억)']), reverse=True)
        sm, eq = {'평균승률(%)': 0, '건당평균수익률(%)': 0, '포트폴리오_MDD(%)': 0, '최종누적자산': 100.0}, list()
        if res[k]['trades']:
            tt = pd.concat(res[k]['trades'], ignore_index=True).sort_values('매도일').reset_index(drop=True)
            tt['누적자산'] = ((1 + (tt['최종수익률(%)'] / 100) * 0.10).cumprod() * 100).round(2)
            tt['Drawdown(%)'] = (((tt['누적자산'] - tt['누적자산'].cummax()) / tt['누적자산'].cummax()) * 100).round(2)
            sm = {'평균승률(%)': round((len(tt[tt['최종수익률(%)'] > 0]) / len(tt)) * 100, 2), '건당평균수익률(%)': round(tt['최종수익률(%)'].mean(), 2), '포트폴리오_MDD(%)': round(tt['Drawdown(%)'].min(), 2), '최종누적자산': float(tt['누적자산'].iloc[-1])}
            eq = tt[['매도일', '종목명', '청산사유', '최종수익률(%)', '누적자산', 'Drawdown(%)']].to_dict(orient='records')
        out['strategies'][k] = {'title': ti, 'summary': sm, 'signals': sg, 'equity_curve': eq}
    with open('data/scan_result.json', 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False, indent=2)

main()
