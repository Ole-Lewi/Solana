import sqlite3
import tempfile
from pathlib import Path

from solana_ai.memory import MemoryStore

with tempfile.TemporaryDirectory() as folder:
    store = MemoryStore(Path(folder) / "m.db")
    print("add ->", store.add("I live in Nairobi"))
    conn = sqlite3.connect(store.path)
    #Raw look at what is actually stored, bypassing our own code.
    print("raw rows:", conn.execute("select rowid, text, created from memories"). fetchall())
    conn.close()
    print("search ->", store.search("nairobi"))