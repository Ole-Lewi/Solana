import sqlite3

c = sqlite3.connect(":memory:")
c.execute("create virtual table t using fts5(text, created unindexed, tokenize='porter unicode61')")
c.execute("insert into t(text, created) values ('I live in Nairobi', '2026-12-09')")
c.execute("insert into t(text, created) values ('My dog is called Max', '2026-12-09')")
#These bypass all of our code: plain SQLite, same table definition as memory.py.
print(c.execute("select rowid, text from t where t match '\"nairobi\"'").fetchall())
print(c.execute("select rowid, text from t where t match '\"dogs\"'").fetchall())