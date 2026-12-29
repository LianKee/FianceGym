"""Read-only Notion report archive. Keep private text outside the web root."""
import datetime
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def api(path, payload=None):
    request = urllib.request.Request(
        "https://api.notion.com/v1/" + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + os.environ["NOTION_TOKEN"],
                 "Notion-Version": "2025-09-03", "Content-Type": "application/json"})
    for attempt in range(4):
        time.sleep(.36)
        try:
            with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 3:
                raise
            time.sleep(int(exc.headers.get("Retry-After", "3")))


def items(fetch, path, query=False):
    params = {"page_size": 100}
    while True:
        data = fetch(path, params.copy()) if query else fetch(path + "?" + urllib.parse.urlencode(params))
        yield from data["results"]
        if not data["has_more"]:
            return
        params["start_cursor"] = data["next_cursor"]


def plain(parts):
    return "".join(part["plain_text"] for part in parts)


def collect(root, fetch=api):
    pending = [root]
    pages = {}

    def blocks(parent, content):
        for block in items(fetch, f"blocks/{parent}/children"):
            kind = block["type"]
            value = block[kind]
            if kind == "child_page":
                pending.append(block["id"])
            elif kind == "child_database":
                for source in fetch("databases/" + block["id"])["data_sources"]:
                    for row in items(fetch, "data_sources/" + source["id"] + "/query", True):
                        if row["object"] == "page":
                            pending.append(row["id"])
            else:
                parts = value.get("rich_text", [])
                text = plain(parts)
                if kind == "table_row":
                    text = " | ".join(map(plain, value["cells"]))
                links = [part["href"] for part in parts if part.get("href")]
                if value.get("url"):
                    links.append(value["url"])
                content.append([kind, text, links])
                if block["has_children"]:
                    blocks(block["id"], content)

    while pending:
        pid = pending.pop()
        if pid in pages:
            continue
        page = fetch("pages/" + pid)
        content = []
        blocks(pid, content)
        props = page["properties"]
        pages[pid] = dict(url=page["url"], edited=page["last_edited_time"],
                          title=next((plain(p["title"]) for p in props.values() if p["type"] == "title"), ""),
                          properties={k: p[p["type"]] for k, p in props.items()
                                      if p["type"] in ("date", "select", "multi_select", "rich_text", "url", "status", "relation", "number", "checkbox")},
                          blocks=content)
    return pages


def archive(db, pages):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    count = 0
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS snapshots(page TEXT, observed TEXT, body TEXT)")
        for pid, page in pages.items():
            body = json.dumps(page, ensure_ascii=False, sort_keys=True)
            last = db.execute("SELECT body FROM snapshots WHERE page=? ORDER BY rowid DESC LIMIT 1", (pid,)).fetchone()
            if last != (body,):
                db.execute("INSERT INTO snapshots VALUES(?,?,?)", (pid, now, body))
                count += 1
    return count


if __name__ == "__main__":
    if len(sys.argv) != 2 or not re.fullmatch("[a-fA-F0-9]{32}", sys.argv[1]):
        sys.exit("请提供 32 位 Notion 页面 ID")
    if not os.getenv("NOTION_TOKEN"):
        sys.exit("请先在环境密钥中配置 NOTION_TOKEN")
    try:
        pages = collect(sys.argv[1])
    except urllib.error.HTTPError as exc:
        sys.exit(f"Notion HTTP {exc.code}，请检查网络、集成权限和页面连接。未更新存档。")
    os.umask(0o077)
    folder = Path(__file__).resolve().parent.parent / ".fiancegym"
    folder.mkdir(mode=0o700, exist_ok=True)
    with sqlite3.connect(folder / "reports.sqlite") as db:
        print(f"读取 {len(pages)} 页，新增 {archive(db, pages)} 个版本")
