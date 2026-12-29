"""Private loopback dashboard. No external dependencies."""
import json
import fcntl
from analyst import news
from dot import studies
from market import UNIVERSE
import os
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from market import snapshot
from ledger import update
from notion_sync import archive, collect, plain

ROOT = Path(__file__).resolve().parent
DB = Path(os.getenv("FIANCE_DATA", ROOT.parent / ".fiancegym")) / "reports.sqlite"
PORT = 8091
book = {"status":"等待首次同步"}
state = "正在同步"


health = {"state":"starting"}


def sync():
    global health
    while True:
        start = int(time.time())
        delay = 600
        try:
            info = cycle()
            if info['notion'] and not info['errors']:
                delay = 3600
            health = dict(info, state='ok' if delay==3600 else 'degraded', started=start,
                          finished=int(time.time()), next=int(time.time())+delay)
            with sqlite3.connect(DB) as db:
                db.execute('CREATE TABLE IF NOT EXISTS runs(started INTEGER, result TEXT)')
                db.execute('INSERT INTO runs VALUES(?,?)',(start,json.dumps(health)))
                db.execute('DELETE FROM runs WHERE started<?',(start-90*86400,))
            print(json.dumps(health),flush=True)
        except Exception as exc:
            health = dict(state='failed',started=start,error=type(exc).__name__)
            print(health,flush=True)
            delay = 600
        time.sleep(delay)


def cycle():
    global state, book
    data = dict(reports=[], assets={}, ready=False)
    try:
        pages = collect(os.getenv("NOTION_ROOT") or (DB.parent / "notion_root").read_text().strip())
        DB.parent.mkdir(mode=0o700, exist_ok=True)
        with sqlite3.connect(DB) as db:
            count = archive(db, pages)
            db.execute("CREATE TABLE IF NOT EXISTS active(page TEXT PRIMARY KEY)")
            db.execute("DELETE FROM active")
            db.executemany("INSERT INTO active VALUES(?)", [(pid,) for pid in pages])
            data = dict(feed(db),ready=True)
        state = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()) + f" · 新增 {count} 个版本"
        print(state, flush=True)
    except Exception as exc:
        state = "同步失败，显示上次存档"
        print(state, type(exc).__name__, getattr(exc, "code", ""), flush=True)
    try:
        DB.parent.mkdir(mode=0o700, exist_ok=True)
        with sqlite3.connect(DB) as db:
            try:
                now = int(time.time())
                data['studies'] = studies(pages,data,now) if data['ready'] else {}
                for code,card in data['studies'].items():
                    card['news'] = news(UNIVERSE[code][0],now)
            except Exception as exc:
                print("research", type(exc).__name__,flush=True)
                data['studies'] = {}
        quotes, errors = snapshot()
        DB.parent.mkdir(mode=0o700, exist_ok=True)
        with sqlite3.connect(DB) as db:
            book = update(db,quotes,errors,data,int(time.time()))
    except Exception as exc:
        print("paper",type(exc).__name__,flush=True)
        book = dict(book,status="刷新失败 · 暂停交易")
        raise
    cards = data['studies']
    return dict(notion=data['ready'],errors=errors,news=sum(len(c['news'] or []) for c in cards.values()),
                mode='Dot',studies=sum('result' in c for c in cards.values()))



def feed(db):
    reports, assets = [], {}
    for pid, body in db.execute("""SELECT page,body FROM snapshots WHERE rowid IN
            (SELECT max(snapshots.rowid) FROM snapshots JOIN active USING(page) GROUP BY page)"""):
        page = json.loads(body)
        props = page["properties"]
        item = dict(id=pid,title=page["title"], url=page["url"])
        if "报告类型" in props:
            reports.append(dict(item, date=(props.get("报告日期") or {}).get("start", ""),
                direction=(props.get("影响方向") or {}).get("name", ""),
                kind=(props["报告类型"] or {}).get("name", "未分类"),
                topics=[t["name"] for t in props.get("主题", [])],
                summary=plain(props.get("要点摘要", [])),
                signals=plain(props.get("关键验证信号", [])),
                related=[r["id"] for r in props.get("关联标的", [])]))
        elif "代码" in props:
            assets[pid] = dict(item, code=plain(props["代码"]),
                signals=plain(props.get("关键观察指标", [])), summary=plain(props.get("主要风险", [])))
    return dict(reports=sorted(reports, key=lambda r:r["date"], reverse=True), assets=assets)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path == "/health":
            content = json.dumps(health).encode()
            mime = "application/json"
        elif path == "/research.json":
            data = dict(reports=[], assets={})
            if DB.exists():
                with sqlite3.connect(DB) as db:
                    if db.execute("SELECT 1 FROM sqlite_master WHERE name='active'").fetchone():
                        data = feed(db)
            content = json.dumps(dict(data, state=state)).encode()
            mime = "application/json"
        elif path == "/paper.json":
            content = json.dumps(dict(book,health=health,log=book.get("log",[])[:50])).encode()
            mime = "application/json"
        elif path in ("/", "/paper.js", "/ui.js", "/engine.js", "/research.js"):
            content = (ROOT / ("index.html" if path == "/" else path[1:])).read_bytes()
            mime = "text/html" if path == "/" else "text/javascript"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


if __name__ == "__main__":
    os.umask(0o077)
    DB.parent.mkdir(mode=0o700, exist_ok=True)
    lock = (DB.parent / "worker.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    sync()
