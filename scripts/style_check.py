#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文风禁忌词检查：读取可配置词表，扫描章节，报告命中的行。

词表格式（纯文本，每行一条）：
    # 井号开头是注释
    值得一提的是
    显而易见 | 说明书腔：换成人物自己的判断
「词 | 备注」里的备注会在命中时一起打印。匹配按子串进行，大小写敏感。

词表位置：优先用书目录 book.json 里登记的 forbidden_words_file
（默认 config/style-forbidden.txt）；没有就退回仓库自带的示例词表，
并在输出里注明。

用法：
    python3 scripts/style_check.py --book books/我的书 --chapter 3
    python3 scripts/style_check.py --book books/我的书 --all
    python3 scripts/style_check.py --file 某章.md --words config/style-forbidden.txt
    以上都可以加 --json。

退出码：0 没有命中；1 有命中；2 用法错误或文件读不了。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import booklib  # noqa: E402
from booklib import (  # noqa: E402
    DEFAULT_FORBIDDEN,
    load_forbidden_words,
    open_book,
    read_text,
    scan_forbidden,
)


def collect(book, args):
    """整理出要扫描的目标：[(标签, 路径)]。"""
    if args.file:
        path = Path(args.file)
        if not path.is_absolute():
            path = Path.cwd() / path
        if not path.is_file() and book is not None:
            path = book.dir / args.file
        return [(path.name, path)]
    if args.all:
        return [("第 {} 章 {}".format(number, path.name) if status else "第 {} 章（未登记）{}".format(number, path.name),
                 path)
                for number, path, status in booklib.all_chapter_paths(book)]
    path, _ = booklib.one_chapter_path(book, args.chapter)
    return [("第 {} 章".format(args.chapter), path)]


def run(argv=None):
    parser = argparse.ArgumentParser(description="按可配置词表扫描章节里的文风禁忌词。")
    parser.add_argument("--book", help="书目录（含 book.json）")
    parser.add_argument("--chapter", type=int, help="章号")
    parser.add_argument("--all", action="store_true", help="扫描正文目录里所有章节文件")
    parser.add_argument("--file", help="直接指定一个文件")
    parser.add_argument("--words", help="词表路径；不填则用书的配置，再退回仓库示例词表")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = parser.parse_args(argv)

    if not args.book and not (args.file and args.words):
        parser.print_help()
        return 2
    book = open_book(args.book) if args.book else None
    if book is None and args.chapter:
        print("错误：--chapter 需要同时给 --book。", file=sys.stderr)
        return 2
    if args.file is None and args.chapter is None and not args.all:
        parser.print_help()
        print("\n请指定 --chapter 章号、--file 文件，或用 --all。", file=sys.stderr)
        return 2

    if args.words:
        words_path, fallback = Path(args.words), False
    else:
        words_path, fallback = book.forbidden_words_path()
    words = load_forbidden_words(words_path)
    if not words and not args.words:
        print("提醒：词表是空的（{}），本次不会命中任何词。".format(words_path))

    files = []
    total = 0
    for tag, path in collect(book, args):
        if path is None or not Path(path).is_file():
            print("错误：找不到文件：{}".format(path), file=sys.stderr)
            return 2
        hits = scan_forbidden(read_text(path), words)
        total += len(hits)
        files.append({
            "label": tag,
            "file": str(path),
            "hits": [{"line": h["line"], "term": h["term"], "note": h["note"], "text": h["text"]} for h in hits],
        })

    if args.json:
        print(json.dumps({
            "words_file": str(words_path),
            "using_example": fallback,
            "terms": len(words),
            "total": total,
            "files": files,
        }, ensure_ascii=False, indent=2))
        return 1 if total else 0

    if book is not None and not fallback:
        source = book.rel(words_path)
    elif fallback:
        source = "仓库示例词表 {}".format(DEFAULT_FORBIDDEN.name)
    else:
        source = str(words_path)
    print("词表：{}（{} 个词条）{}".format(
        source, len(words),
        "；可在书目录 config/style-forbidden.txt 自行增删" if fallback else ""))
    for item in files:
        if not item["hits"]:
            print("{}  没有命中".format(item["label"]))
            continue
        print("{}  命中 {} 处".format(item["label"], len(item["hits"])))
        for hit in item["hits"]:
            line = "    第 {} 行「{}」  {}".format(hit["line"], hit["term"], hit["text"])
            if hit["note"]:
                line += "  ← {}".format(hit["note"])
            print(line)
    print()
    print("结论：命中 {} 处。{}".format(total, "请改写后再提交待审。" if total else "文风禁忌词这一项通过。"))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(run())
