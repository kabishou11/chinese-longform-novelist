#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""书稿读写的公共函数。

包含：书目配置（book.json）读取、章节文件发现、状态文件读写、
有效字数统计、文风禁忌词扫描、终端表格排版。

只依赖 Python 3 标准库。所有相对路径都相对于「书目录」解析；
书目录是用 scripts/new_book.py 从 templates/book 复制出来的那一份。
"""
from __future__ import annotations

import datetime
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = REPO_ROOT / "templates" / "book"
DEFAULT_FORBIDDEN = REPO_ROOT / "config" / "style-forbidden.example.txt"

# 对外状态只有这四个。校验结果另记在章节记录的 checks 字段里，不新增状态名。
STATUSES = ("pending", "in_progress", "pending_review", "locked")
STATUS_LABELS = {
    "pending": "待写",
    "in_progress": "写作中",
    "pending_review": "待审",
    "locked": "已锁定",
}
BUSY_STATUSES = ("in_progress", "pending_review")

CHAPTER_NAME_RE = re.compile(r"^第\s*(\d+)\s*章[_\-\s]*(.*?)\s*\.md$")
SUMMARY_NAME_RE = re.compile(r"^第\s*0*(\d+)\s*章")

HAN_RE = re.compile(
    "[\u3400-\u4dbf\u4e00-\u9fff"
    "\U00020000-\U0002a6df\U0002a700-\U0002ebef\U00030000-\U0003134f]"
)
_SPACE_RE = re.compile(r"[\s\u200b-\u200f\u202a-\u202e\ufeff]+")

_FRONT_MATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.S)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_FENCE_RE = re.compile(r"```.*?```", re.S)
_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
_ITALIC_RE = re.compile(r"(\*|_)(.+?)\1")
_CODE_RE = re.compile(r"`([^`]*)`")
_STRIKE_RE = re.compile(r"~~(.+?)~~")
_TITLE_RE = re.compile(r"^#\s+\S")
_HEADING_RE = re.compile(r"^#{1,6}\s*")
_QUOTE_RE = re.compile(r"^(?:>\s?)+")
_LIST_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_HRULE_RE = re.compile(r"^(?:\*\s*){3,}$|^(?:-\s*){3,}$|^(?:_\s*){3,}$")
_TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")


# ---------- 时间与终端排版 ----------

def now_stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def text_width(text):
    """终端显示宽度：全角字符算 2，其余算 1。"""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def pad(text, width):
    text = str(text)
    return text + " " * max(0, width - text_width(text))


def print_table(headers, rows):
    widths = [text_width(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], text_width(cell))
    print("  ".join(pad(h, widths[i]) for i, h in enumerate(headers)))
    print("  ".join("-" * widths[i] for i in range(len(widths))))
    for row in rows:
        print("  ".join(pad(cell, widths[i]) for i, cell in enumerate(row)))


def str_list(cfg, key):
    """把配置里的字符串或字符串列表统一成列表。"""
    value = cfg.get(key, [])
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


# ---------- 书目配置 ----------

class Book:
    """一部书：目录加 book.json 配置。读不了时把原因写进 problem。"""

    def __init__(self, book_dir):
        self.dir = Path(book_dir).resolve()
        self.cfg = {}
        self.problem = None
        cfg_path = self.dir / "book.json"
        if not cfg_path.is_file():
            self.problem = "找不到书目配置：{}".format(cfg_path)
            return
        try:
            self.cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            self.problem = "book.json 不是合法的 JSON：{}".format(exc)
        if not isinstance(self.cfg, dict):
            self.problem = "book.json 顶层应该是一个对象"
            self.cfg = {}

    @property
    def title(self):
        return str(self.cfg.get("title") or self.dir.name)

    def path(self, key, default):
        value = self.cfg.get(key) or default
        return self.dir / str(value)

    @property
    def chapter_dir(self):
        return self.path("chapter_dir", "09_正式正文")

    @property
    def summary_dir(self):
        return self.path("summary_dir", "10_章节摘要与场景索引")

    @property
    def state_path(self):
        return self.path("state_file", "chapter-state.json")

    @property
    def handoff_path(self):
        return self.path("handoff_file", "12_近期续写交接包.md")

    @property
    def min_chars(self):
        try:
            return int(self.cfg.get("min_chars", 2000))
        except (TypeError, ValueError):
            return 2000

    @property
    def count_basis(self):
        basis = str(self.cfg.get("count_basis", "chars"))
        return basis if basis in ("chars", "han") else "chars"

    @property
    def chapter_pad(self):
        try:
            return max(1, int(self.cfg.get("chapter_pad", 3)))
        except (TypeError, ValueError):
            return 3

    def forbidden_words_path(self):
        """返回 (词表路径, 是否退回了仓库示例词表)。"""
        setting = self.cfg.get("forbidden_words_file", "config/style-forbidden.txt")
        if setting:
            candidate = self.dir / str(setting)
            if candidate.is_file():
                return candidate, False
        return DEFAULT_FORBIDDEN, True

    def str_list(self, key):
        """读出配置里的字符串列表（写成单个字符串也行）。"""
        return str_list(self.cfg, key)

    def rel(self, path):
        """书目录内的相对路径（统一用 / 分隔），用于显示和登记。"""
        try:
            return Path(path).resolve().relative_to(self.dir).as_posix()
        except ValueError:
            return str(path)


def open_book(book_dir):
    """打开一部书；配置有问题时直接说明并以退出码 2 结束。"""
    book = Book(book_dir)
    if book.problem:
        print("错误：" + book.problem, file=sys.stderr)
        print("提示：用 python3 scripts/new_book.py <目录> --title <书名> 新建一部书。", file=sys.stderr)
        sys.exit(2)
    return book


# ---------- 章节文件 ----------

def parse_chapter_name(name):
    """从「第XXX章_标题.md」里取 (章号, 标题)；不是章节文件返回 None。"""
    match = CHAPTER_NAME_RE.match(name)
    if not match:
        return None
    return int(match.group(1)), (match.group(2) or "").strip()


def chapter_filename(number, title, pad_width=3):
    return "第{}章_{}.md".format(str(number).zfill(pad_width), title or "未命名")


def chapter_files_in(dir_path):
    """返回 {章号: [路径, ...]}，按章号升序。只看一层目录。"""
    found = {}
    dir_path = Path(dir_path)
    if not dir_path.is_dir():
        return found
    for path in sorted(dir_path.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        parsed = parse_chapter_name(path.name)
        if parsed:
            found.setdefault(parsed[0], []).append(path)
    return dict(sorted(found.items()))


def find_summary(book, number):
    """在摘要目录里找某一章的摘要文件，找不到返回 None。"""
    dir_path = book.summary_dir
    if not dir_path.is_dir():
        return None
    for path in sorted(dir_path.iterdir()):
        match = SUMMARY_NAME_RE.match(path.name)
        if match and int(match.group(1)) == number and path.is_file():
            return path
    return None


def one_chapter_path(book, number):
    """定位某一章的正文文件，返回 (路径或 None, 已登记的状态或 None)。

    优先用状态文件里登记的路径；没登记时看正文目录，恰好一个文件才算数。
    """
    state = load_state(book)
    entry = get_chapter(state, number)
    if entry and entry.get("file"):
        path = book.dir / entry["file"]
        if path.is_file():
            return path, entry["status"]
    candidates = chapter_files_in(book.chapter_dir).get(number, [])
    if len(candidates) == 1:
        return candidates[0], None
    return None, (entry["status"] if entry else None)


def all_chapter_paths(book):
    """返回 [(章号, 路径, 状态或 None)]：状态文件与正文目录取并集。

    没登记的文件状态为 None；同一章号多个文件时全部列出。
    """
    state = load_state(book)
    rows = []
    seen = set()
    for entry in state["chapters"]:
        if not entry.get("file"):
            continue
        path = book.dir / entry["file"]
        if path.is_file():
            rows.append((entry["number"], path, entry["status"]))
            seen.add(path.resolve())
    for number, paths in chapter_files_in(book.chapter_dir).items():
        for path in paths:
            if path.resolve() not in seen:
                rows.append((number, path, None))
    rows.sort(key=lambda row: (row[0], row[1].name))
    return rows


# ---------- 状态文件 ----------

def load_state(book):
    path = book.state_path
    if not path.is_file():
        return {"schema": 1, "chapters": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        print("错误：状态文件读取失败 {}：{}".format(path, exc), file=sys.stderr)
        sys.exit(2)
    if not isinstance(data, dict):
        data = {"schema": 1, "chapters": []}
    data.setdefault("chapters", [])
    return data


def save_state(book, state):
    path = book.state_path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def get_chapter(state, number):
    for entry in state["chapters"]:
        if entry.get("number") == number:
            return entry
    return None


def new_entry(number, title="", file_rel=""):
    return {
        "number": number,
        "title": title or "",
        "file": file_rel or "",
        "status": "pending",
        "created_at": now_stamp(),
        "history": [],
    }


def add_history(entry, from_status, to_status, note="", by="", action=""):
    entry.setdefault("history", []).append({
        "from": from_status,
        "to": to_status,
        "at": now_stamp(),
        "by": by or "",
        "action": action,
        "note": note or "",
    })


# ---------- 字数 ----------

def strip_markdown(text):
    """去掉 Markdown 标记，只留下会被读者读到的文字。

    处理范围：文件头信息、注释、代码块、图片、链接（保留链接文字）、
    标题井号、引用符号、列表符号、粗斜体、行内代码、删除线、
    分隔线与表格分隔行。第一个一级标题视为章名，不计入正文。
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _FRONT_MATTER_RE.sub("", text, count=1)
    text = _HTML_COMMENT_RE.sub("", text)
    text = _FENCE_RE.sub("", text)
    lines = []
    title_dropped = False
    for raw in text.split("\n"):
        line = raw.strip()
        if not title_dropped and _TITLE_RE.match(line):
            title_dropped = True
            continue
        if not line or _HRULE_RE.match(line) or _TABLE_SEP_RE.match(line):
            continue
        line = _IMAGE_RE.sub("", line)
        line = _LINK_RE.sub(r"\1", line)
        previous = None
        while previous != line:
            previous = line
            line = _QUOTE_RE.sub("", line)
            line = _HEADING_RE.sub("", line)
            line = _LIST_RE.sub("", line)
        line = _BOLD_RE.sub(r"\2", line)
        line = _ITALIC_RE.sub(r"\2", line)
        line = _CODE_RE.sub(r"\1", line)
        line = _STRIKE_RE.sub(r"\1", line)
        lines.append(line.replace("|", " "))
    return "\n".join(lines)


def count_text(text):
    """返回 {chars: 有效字数, han: 汉字数}。有效字数 = 去标记去空白后的全部可见字符。"""
    body = strip_markdown(text)
    return {"chars": len(_SPACE_RE.sub("", body)), "han": len(HAN_RE.findall(body))}


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        print("错误：读取失败 {}：{}".format(path, exc), file=sys.stderr)
        sys.exit(2)


def count_file(path):
    return count_text(read_text(path))


# ---------- 文风禁忌词 ----------

def load_forbidden_words(path):
    """读取禁忌词表：每行一个词；# 开头是注释；可用「词 | 备注」附一句提醒。"""
    words = []
    path = Path(path)
    if not path.is_file():
        return words
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        term, _, note = line.partition("|")
        term = term.strip()
        if term:
            words.append((term, note.strip()))
    return words


def visible_lines(text):
    """按行返回 (行号, 行文本)，跳过 HTML 注释内部的文字。"""
    rows = []
    in_comment = False
    for number, raw in enumerate(text.replace("\r\n", "\n").split("\n"), start=1):
        line = raw
        if in_comment:
            if "-->" not in line:
                continue
            line = line.split("-->", 1)[1]
            in_comment = False
        while "<!--" in line:
            before, _, rest = line.partition("<!--")
            if "-->" in rest:
                line = before + rest.split("-->", 1)[1]
            else:
                line = before
                in_comment = True
                break
        rows.append((number, line))
    return rows


def scan_forbidden(text, words):
    """返回命中列表：[{line, term, note, text}, ...]，按行号排序。"""
    hits = []
    for number, line in visible_lines(text):
        for term, note in words:
            if term in line:
                hits.append({
                    "line": number,
                    "term": term,
                    "note": note,
                    "text": line.strip()[:80],
                })
    return hits
