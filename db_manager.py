import os
import sqlite3
import pandas as pd
import streamlit as st
from datetime import datetime
from github import Github, GithubException

DB_PATH = "data/journal.db"
CSV_PATH = "data/trade_journal.csv"

def sync_from_github():
    try:
        token = st.secrets["GITHUB_TOKEN"]
        repo_name = st.secrets["GITHUB_REPO"]
        g = Github(token)
        repo = g.get_repo(repo_name)
        contents = repo.get_contents(CSV_PATH)
        os.makedirs("data", exist_ok=True)
        with open(CSV_PATH, "wb") as f:
            f.write(contents.decoded_content)
    except Exception:
        pass

def push_to_github(commit_msg="chore: update team trade journal"):
    try:
        token = st.secrets["GITHUB_TOKEN"]
        repo_name = st.secrets["GITHUB_REPO"]
        g = Github(token)
        repo = g.get_repo(repo_name)
        with open(CSV_PATH, "r", encoding="utf-8-sig") as f:
            content = f.read()
        try:
            contents = repo.get_contents(CSV_PATH)
            repo.update_file(contents.path, commit_msg, content, contents.sha)
        except GithubException:
            repo.create_file(CSV_PATH, commit_msg, content)
        return True
    except Exception as e:
        st.warning(f"로컬 저장은 완료되었으나 GitHub 백업 중 오류가 발생했습니다: {e}")
        return False

def init_db():
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(CSV_PATH):
        sync_from_github()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS journal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT, author TEXT, ticker TEXT, name TEXT,
            status TEXT, entry_price INTEGER, yield_pct REAL, memo TEXT
        )
    ''')
    conn.commit()
    c.execute("SELECT COUNT(*) FROM journal")
    if c.fetchone()[0] == 0 and os.path.exists(CSV_PATH):
        df = pd.read_csv(CSV_PATH, dtype={'ticker': str})
        if not df.empty:
            df.to_sql('journal', conn, if_exists='replace', index=False)
    conn.close()

def save_record(author, ticker, name, status, entry_price, yield_pct, memo):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    c.execute('''
        INSERT INTO journal (created_at, author, ticker, name, status, entry_price, yield_pct, memo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (now_str, author, ticker, name, status, entry_price, yield_pct, memo))
    conn.commit()
    df = pd.read_sql_query("SELECT * FROM journal ORDER BY id DESC", conn)
    df.to_csv(CSV_PATH, index=False, encoding='utf-8-sig')
    conn.close()
    push_to_github(f"journal: {author} - {name} ({status})")

def update_record(record_id, status, entry_price, yield_pct, memo):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        UPDATE journal
        SET status = ?, entry_price = ?, yield_pct = ?, memo = ?
        WHERE id = ?
    ''', (status, entry_price, yield_pct, memo, record_id))
    conn.commit()
    df = pd.read_sql_query("SELECT * FROM journal ORDER BY id DESC", conn)
    df.to_csv(CSV_PATH, index=False, encoding='utf-8-sig')
    conn.close()
    push_to_github(f"journal: update record #{record_id}")

def delete_record(record_id):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM journal WHERE id = ?", (record_id,))
    conn.commit()
    df = pd.read_sql_query("SELECT * FROM journal ORDER BY id DESC", conn)
    df.to_csv(CSV_PATH, index=False, encoding='utf-8-sig')
    conn.close()
    push_to_github(f"journal: delete record #{record_id}")

def load_records():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM journal ORDER BY id DESC", conn)
    conn.close()
    return df
