#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计章节的有效字数与汉字数，并检查是否达到本书设定的下限。

有效字数：去掉 Markdown 标记和所有空白后剩下的可见字符（含标点）。
汉字数：只数汉字。
第一个一级标题（章名）不计入；HTML 注释里的文字不计入。
用哪个数对下限，由书目录 book.json 的 count_basis 决定（chars / han），默认 chars。

用法：
    python3 scripts/count_words.py --book books/我的书 --chapter 3
    python3 scripts/count_words.py --book books/我的书 --all
    python3 scripts/count_words.py --file 某章.md --min 2000
    以上都可以加 --json。

退出码：0 全部达标（或没有设下限）；1 有文件不达标；2 用法错误或文件读不了。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import booklib  # noqa: E402
from booklib import count_file, open_book  # noqa: E402

LABELS = {"chars": "有效字数", "han": "汉字"}


def collect(book, args):
    """整理出要统计的目标：[(标签, 路径, 下限或 None)]。"""
    if args.file:
        path = Path(args.file)
        if not path.is_absolute():
            path = Path.cwd() / path
        if not path.is_file() and book is not None:
            path = book.dir / args.file
        return [(path.name, path, args.min)]
    targets = []
    min_chars = args.min if args.min is not None else book.min_chars
    if args.all:
        for number, path, status in booklib.all_chapter_paths(book):
            tag = "第 {} 章".format(number) if status else "第 {} 章（未登记）".format(number)
            targets.append(("{} {}".format(tag, path.name), path, min_chars))
        return targets
    path, _ = booklib.one_chapter_path(book, args.chapter)
    targets.append(("第 {} 章".format(args.chapter), path, min_chars))
    return targets


def run(argv=None):
    parser = argparse.ArgumentParser(description="统计章节字数并检查下限。")
    parser.add_argument("--book", help="书目录（含 book.json）")
    parser.add_argument("--chapter", type=int, help="章号")
    parser.add_argument("--all", action="store_true", help="统计正文目录里所有章节文件")
    parser.add_argument("--file", help="直接指定一个文件")
    parser.add_argument("--min", type=int, help="字数下限；不填则取 book.json 的 min_chars")
    parser.add_argument("--basis", choices=("chars", "han"), help="用哪个数对下限；默认取 book.json")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = parser.parse_args(argv)

    if not args.book and not args.file:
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

    basis = args.basis or (book.count_basis if book else "chars")
    rows = []
    data = []
    below = 0
    for tag, path, min_chars in collect(book, args):
        if path is None or not Path(path).is_file():
            rows.append([tag, "—", "—", min_chars if min_chars is not None else "—", "找不到文件"])
            data.append({"label": tag, "file": str(path) if path else None, "error": "找不到文件"})
            below += 1
            continue
        counts = count_file(path)
        got = counts[basis]
        if min_chars is None:
            verdict = "未设下限"
            ok = True
        else:
            ok = got >= min_chars
            verdict = "达标" if ok else "不达标"
        if not ok:
            below += 1
        rows.append([tag, counts["chars"], counts["han"], min_chars if min_chars is not None else "—", verdict])
        data.append({
            "label": tag,
            "file": str(path),
            "chars": counts["chars"],
            "han": counts["han"],
            "basis": basis,
            "min": min_chars,
            "ok": ok,
        })

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif len(rows) == 1:
        tag, chars, han, min_chars, verdict = rows[0]
        print("{}：有效字数 {}，汉字 {}，下限 {}（按{}计）→ {}".format(
            tag, chars, han, min_chars, LABELS[basis], verdict))
    else:
        booklib.print_table(["章节", "有效字数", "汉字", "下限", "结论"], rows)
        print()
        print("共 {} 个文件，不达标 {} 个（下限按{}计）。".format(len(rows), below, LABELS[basis]))
    return 1 if below else 0


if __name__ == "__main__":
    sys.exit(run())
