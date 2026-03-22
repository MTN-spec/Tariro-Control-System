"""
serve_download.py
=================
Starts a minimal local web server with a styled download page for the
Tariro T1D study database.

Usage:
    py serve_download.py

Then open http://localhost:8080 in your browser.
Press Ctrl+C to stop.
"""

import http.server
import os
import socketserver
import urllib.parse

PORT = 8080
DB_FILE = "t1d_study_database.db"

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Tariro — Database Download</title>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Inter', sans-serif;
      min-height: 100vh;
      display: flex; align-items: center; justify-content: center;
      background: linear-gradient(135deg, #0f0c29, #302b63, #24243e);
      color: #e0e0e0;
    }
    .card {
      background: rgba(255,255,255,0.06);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(255,255,255,0.12);
      border-radius: 20px;
      padding: 48px 40px;
      max-width: 520px;
      width: 90%%;
      text-align: center;
      box-shadow: 0 8px 32px rgba(0,0,0,0.4);
    }
    .icon {
      font-size: 48px;
      margin-bottom: 16px;
    }
    h1 {
      font-size: 1.6rem;
      font-weight: 700;
      margin-bottom: 8px;
      background: linear-gradient(90deg, #7f5af0, #2cb67d);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }
    .subtitle { font-size: 0.9rem; color: #a0a0b0; margin-bottom: 28px; }
    .meta {
      display: flex; justify-content: space-around;
      margin-bottom: 32px;
      gap: 12px;
    }
    .meta-item {
      background: rgba(255,255,255,0.04);
      border-radius: 12px;
      padding: 14px 18px;
      flex: 1;
    }
    .meta-label { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 1px; color: #888; }
    .meta-value { font-size: 1.1rem; font-weight: 600; color: #fff; margin-top: 4px; }
    .btn {
      display: inline-flex; align-items: center; gap: 8px;
      padding: 14px 36px;
      background: linear-gradient(135deg, #7f5af0, #2cb67d);
      color: #fff;
      border: none; border-radius: 12px;
      font-size: 1rem; font-weight: 600;
      cursor: pointer;
      text-decoration: none;
      transition: transform 0.2s, box-shadow 0.2s;
    }
    .btn:hover {
      transform: translateY(-2px);
      box-shadow: 0 6px 20px rgba(127,90,240,0.4);
    }
    .btn svg { width: 20px; height: 20px; }
    .footer { margin-top: 24px; font-size: 0.75rem; color: #666; }
  </style>
</head>
<body>
  <div class="card">
    <div class="icon">🧬</div>
    <h1>Tariro T1D Study Database</h1>
    <p class="subtitle">Closed-Loop Adaptive Learning Control System</p>
    <div class="meta">
      <div class="meta-item">
        <div class="meta-label">File</div>
        <div class="meta-value">%(filename)s</div>
      </div>
      <div class="meta-item">
        <div class="meta-label">Size</div>
        <div class="meta-value">%(size)s</div>
      </div>
      <div class="meta-item">
        <div class="meta-label">Tables</div>
        <div class="meta-value">%(tables)s</div>
      </div>
    </div>
    <a class="btn" href="/download">
      <svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2M7 10l5 5 5-5M12 15V3"/>
      </svg>
      Download Database
    </a>
    <p class="footer">Served locally · %(rows)s</p>
  </div>
</body>
</html>"""


def format_size(size_bytes):
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def get_db_info(db_path):
    """Return table count and total row summary."""
    import sqlite3
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    tables = [r[0] for r in cur.fetchall()]
    total_rows = 0
    for t in tables:
        total_rows += cur.execute(f"SELECT COUNT(*) FROM [{t}]").fetchone()[0]
    conn.close()
    return len(tables), f"{total_rows:,} total rows"


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/download":
            self._serve_file()
        else:
            self._serve_page()

    def _serve_page(self):
        db_path = os.path.join(os.path.dirname(__file__) or ".", DB_FILE)
        size = format_size(os.path.getsize(db_path))
        table_count, rows = get_db_info(db_path)
        page = HTML_PAGE % {
            "filename": DB_FILE,
            "size": size,
            "tables": str(table_count),
            "rows": rows,
        }
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(page.encode())

    def _serve_file(self):
        db_path = os.path.join(os.path.dirname(__file__) or ".", DB_FILE)
        if not os.path.isfile(db_path):
            self.send_error(404, "Database file not found")
            return
        file_size = os.path.getsize(db_path)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{DB_FILE}"')
        self.send_header("Content-Length", str(file_size))
        self.end_headers()
        with open(db_path, "rb") as f:
            while chunk := f.read(65536):
                self.wfile.write(chunk)

    def log_message(self, format, *args):
        print(f"  [{self.address_string()}] {format % args}")


if __name__ == "__main__":
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print(f"\n  Tariro Database Download Server")
        print(f"  ================================")
        print(f"  Open:  http://localhost:{PORT}")
        print(f"  File:  {DB_FILE}")
        print(f"  Press Ctrl+C to stop.\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n  Server stopped.")
