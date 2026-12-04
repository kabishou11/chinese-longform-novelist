#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地只读书房：把一部书的章节状态、字数、交接包标题和账本存在性显示成一个网页。

只监听本机回环地址（127.0.0.1），只响应 GET / HEAD，不接收任何写入，
不访问网络，没有广告、二维码、赞助或注册。

它只负责「看」：不能代替作者确认，也不能锁定章节。
推进状态请用 scripts/chapter_state.py，并由作者显式执行 lock。

用法：
    python3 scripts/study_server.py --book books/我的书
    python3 scripts/study_server.py --book books/我的书 --port 9000 --open
启动后浏览器打开 http://127.0.0.1:8765/ ，Ctrl+C 关闭。
"""
from __future__ import annotations

import argparse
import datetime
import json
import mimetypes
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import booklib  # noqa: E402
from booklib import STATUSES, STATUS_LABELS  # noqa: E402

STUDY_DIR = (Path(__file__).resolve().parent.parent / "study").resolve()
LAST_WIDTH = 60


def headings_of(path):
    """取出 Markdown 里的标题行：[(级别, 文字)]。"""
    rows = []
    if not path.is_file():
        return rows
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            rows.append((level, line.lstrip("#").strip()))
    return rows


def last_line_of(path):
    """最后一行非空文字（截短），用来显示「中断时写到哪里」。"""
    if not path.is_file():
        return ""
    lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not lines:
        return ""
    text = lines[-1]
    return text if len(text) <= LAST_WIDTH else text[:LAST_WIDTH] + "……"


def modified_stamp(path):
    if not path.is_file():
        return ""
    return datetime.datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")


def build_summary(book_dir):
    """把一部书读成一份给面板用的 JSON。每次请求都重新读盘。"""
    book = booklib.open_book(book_dir)
    state = booklib.load_state(book)
    registered = set()
    chapters = []
    for entry in state["chapters"]:
        registered.add(entry.get("number"))
        path = book.dir / entry["file"] if entry.get("file") else None
        exists = bool(path and path.is_file())
        counts = booklib.count_file(path) if exists else {"chars": 0, "han": 0}
        checks = entry.get("checks") or {}
        chapters.append({
            "number": entry["number"],
            "title": entry.get("title", ""),
            "status": entry["status"],
            "label": STATUS_LABELS.get(entry["status"], entry["status"]),
            "file": entry.get("file", ""),
            "file_exists": exists,
            "chars": counts["chars"],
            "han": counts["han"],
            "enough": counts[book.count_basis] >= book.min_chars,
            "summary": booklib.find_summary(book, entry["number"]) is not None,
            "locked_at": entry.get("locked_at", ""),
            "updated_at": entry.get("updated_at", ""),
            "checks_ok": checks.get("ok"),
            "last_line": last_line_of(path) if exists and entry["status"] == "in_progress" else "",
        })
    orphans = [path.name for _, path, status in booklib.all_chapter_paths(book) if status is None]
    tally = {status: 0 for status in STATUSES}
    for chapter in chapters:
        tally[chapter["status"]] += 1
    handoff = book.handoff_path
    return {
        "book": book.title,
        "min_chars": book.min_chars,
        "count_basis": book.count_basis,
        "generated_at": booklib.now_stamp(),
        "tally": tally,
        "total": len(chapters),
        "handoff": {
            "file": book.rel(handoff),
            "exists": handoff.is_file(),
            "updated_at": modified_stamp(handoff),
            "headings": headings_of(handoff),
        },
        "ledgers": [{"file": rel, "exists": (book.dir / rel).exists()}
                    for rel in book.str_list("ledgers")],
        "must_update": book.str_list("must_update_after_chapter"),
        "chapters": chapters,
        "orphans": orphans,
    }


class StudyHandler(BaseHTTPRequestHandler):
    """只读：GET / HEAD 之外一律 405。"""
    server_version = "StudyRoom/1.0"
    book_dir = "."

    def do_GET(self):
        self.handle_read(False)

    def do_HEAD(self):
        self.handle_read(True)

    def handle_read(self, head_only):
        path = unquote(urlparse(self.path).path)
        if path == "/api/book":
            self.send_json(build_summary(self.book_dir), head_only)
            return
        self.send_static(path, head_only)

    def send_json(self, data, head_only=False):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def send_static(self, path, head_only=False):
        rel = path.lstrip("/") or "index.html"
        target = (STUDY_DIR / rel).resolve()
        if target.is_dir():
            index = target / "index.html"
            target = index if index.is_file() else None
        if target is None or STUDY_DIR not in target.parents or not target.is_file():
            self.send_text(404, "找不到这个文件。", head_only)
            return
        body = target.read_bytes()
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def send_text(self, code, text, head_only=False):
        """状态行只用英文短语，中文放在正文里（状态行只允许 latin-1）。"""
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def reject_write(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self.send_response(405)
        self.send_header("Allow", "GET, HEAD")
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        body = "书房只读：不接受写入。推进状态请用 scripts/chapter_state.py，并由作者显式锁定。".encode("utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = reject_write
    do_PUT = reject_write
    do_PATCH = reject_write
    do_DELETE = reject_write

    def log_message(self, fmt, *args):
        sys.stderr.write("{} {}\n".format(self.log_date_time_string(), fmt % args))


def make_handler(book_dir):
    """生成绑定了书目录的处理器类。"""
    return type("BoundStudyHandler", (StudyHandler,), {"book_dir": str(Path(book_dir).resolve())})


def serve(book_dir, port=8765, open_browser=False):
    handler = make_handler(book_dir)
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError as exc:
        print("错误：无法监听 127.0.0.1:{}（{}）。换个端口试试：--port 9000".format(port, exc), file=sys.stderr)
        return 2
    url = "http://127.0.0.1:{}/".format(httpd.server_address[1])
    print("书房已开：{}".format(url))
    print("正在观察：《{}》".format(booklib.Book(book_dir).title))
    print("只读面板：只观察，不代替作者确认或锁定。按 Ctrl+C 关闭。")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n书房已关闭。")
    finally:
        httpd.server_close()
    return 0


def run(argv=None):
    parser = argparse.ArgumentParser(description="本地只读书房：观察一部书的进度，不能改动任何状态。")
    parser.add_argument("--book", required=True, help="书目录（含 book.json）")
    parser.add_argument("--port", type=int, default=8765, help="端口，默认 8765")
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    args = parser.parse_args(argv)
    booklib.open_book(args.book)
    return serve(args.book, args.port, args.open)


if __name__ == "__main__":
    sys.exit(run())
