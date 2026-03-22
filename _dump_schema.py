import sqlite3
conn = sqlite3.connect('t1d_study_database.db')
cur = conn.cursor()
rows = cur.execute("SELECT sql FROM sqlite_master WHERE type='table'").fetchall()
with open('_schema_dump.txt', 'w') as f:
    for r in rows:
        f.write(str(r[0]) + '\n\n')
conn.close()
print("Done")
