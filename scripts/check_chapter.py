#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一章写完后跑一遍：字数、禁忌词、文件齐全、状态与正文目录对应，
并打印需要人工核对的连贯与信息层次清单。

校验通过只说明这一章「有资格进入待审」。脚本不会锁定章节，也不会开下一章；
--record 只把结果记进状态文件里该章的 checks 字段，不改状态。

用法：
    python3 scripts/check_chapter.py --book books/我的书 --chapter 3
    python3 scripts/check_chapter.py --book books/我的书 --chapter 3 --record
    python3 scripts/check_chapter.py --book books/我的书 --all
    python3 scripts/check_chapter.py --book books/我的书 --file 09_正式正文/第003章_xxx.md
    python3 scripts/check_chapter.py --book books/我的书 --chapter 3 --json

退出码：0 硬性检查全部通过；1 有硬性检查未通过；2 用法错误或文件读不了。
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
    STATUS_LABELS,
    chapter_files_in,
    count_file,
    find_summary,
    get_chapter,
    load_forbidden_words,
    load_state,
    now_stamp,
    open_book,
    pad,
    read_text,
    save_state,
    scan_forbidden,
    text_width,
)

HARD = "hard"
SOFT = "soft"
BASIS_LABELS = {"chars": "有效字数", "han": "汉字"}

# 以下两组只能人工核对。脚本负责在合适的时候把它们摆到眼前。
COHERENCE_ITEMS = [
    "本章时间与 05_时间线、上一章结尾衔接：间隔与时长和写前登记一致",
    "出场人物的位置、伤势、持有物与 04、11 的记录一致，没有人凭空挪动",
    "每个角色只按 07 里记的「已知 / 误信」说话行事，没有角色说出他不该知道的事",
    "力量使用符合 03：境界、代价、破境条件有据，没有无来源的宝物或突然开挂",
    "地理与制度符合 02：路程、规章、势力管辖没有矛盾",
    "正文里的数字（年龄、金额、人数、距离、时长）与写前登记一致",
    "本章埋下、推进或回收的伏笔，都对得上 06 里的编号",
    "上一章的钩子在本章有回应；若有意延后，已写进未决问题",
    "与已锁定正文没有冲突；若发现冲突，已停下并写进未决问题",
]
KNOWLEDGE_ITEMS = [
    "读者此刻知道什么？本章给读者新增了哪些信息？",
    "每个角色知道什么、误信什么？有没有角色表现得像什么都知道？",
    "有没有角色的误信在推动他的选择？这条误信现在还成立吗？",
    "叙述有没有越界，说出视角人物不可能知道的信息？",
]


def check_one(book, number, file_path=None):
    """对一章做全部自动检查，返回 (硬性检查是否全过, 结果列表)。"""
    state = load_state(book)
    entry = get_chapter(state, number)
    results = []

    def add(level, name, ok, message):
        results.append({"level": level, "name": name, "ok": ok, "message": message})
        return ok

    if file_path is None:
        file_path, _ = booklib.one_chapter_path(book, number)
    file_path = Path(file_path) if file_path else None
    if file_path is None or not file_path.is_file():
        add(HARD, "章节文件", False, "找不到第 {} 章的正文文件".format(number))
        return False, results
    add(HARD, "章节文件", True, book.rel(file_path))

    if entry is None:
        add(HARD, "状态登记", False,
            "第 {} 章还没登记进 {}；先 chapter_state.py add {}，或 sync --apply".format(
                number, book.state_path.name, number))
    else:
        add(HARD, "状态登记", True, "当前状态：{}".format(STATUS_LABELS.get(entry["status"], entry["status"])))

    counts = count_file(file_path)
    got = counts[book.count_basis]
    ok_count = got >= book.min_chars
    add(HARD, BASIS_LABELS[book.count_basis], ok_count, "{} / 下限 {}（汉字 {}）".format(
        got, book.min_chars, counts["han"]))

    words_path, fallback = book.forbidden_words_path()
    words = load_forbidden_words(words_path)
    text = read_text(file_path)
    hits = scan_forbidden(text, words)
    source = book.rel(words_path) if not fallback else "仓库示例词表 config/style-forbidden.example.txt"
    message = "命中 {} 处（词表：{}，{} 个词条）".format(len(hits), source, len(words))
    for hit in hits:
        message += "\n    第 {} 行「{}」  {}".format(hit["line"], hit["term"], hit["text"])
        if hit["note"]:
            message += "  ← {}".format(hit["note"])
    add(HARD, "文风禁忌词", not hits, message)

    summary = find_summary(book, number)
    add(SOFT, "章节摘要", summary is not None,
        book.rel(summary) if summary else
        "缺失：{} 里没有第 {} 章的摘要".format(book.rel(book.summary_dir), number))

    missing = [rel for rel in book.str_list("must_update_after_chapter")
               if not (book.dir / rel).exists()]
    add(SOFT, "必更账本", not missing,
        "{} 份账本都在".format(len(book.str_list("must_update_after_chapter"))) if not missing
        else "缺文件：" + "、".join(missing))

    files = chapter_files_in(book.chapter_dir)
    registered = {c.get("number") for c in state["chapters"]}
    orphans = sorted(set(files) - registered)
    lost = [c["number"] for c in state["chapters"]
            if c.get("file") and c.get("status") != "pending"
            and not (book.dir / c["file"]).is_file()]
    dupes = {n: [p.name for p in ps] for n, ps in files.items() if len(ps) > 1}
    problems = []
    if orphans:
        problems.append("正文目录里有文件但未登记：第 " + "、".join(str(n) for n in orphans) + " 章")
    if lost:
        problems.append("已登记且已动笔、但找不到文件：第 " + "、".join(str(n) for n in lost) + " 章")
    if dupes:
        problems.append("同一章号有多个文件：" + "；".join(
            "第 {} 章（{}）".format(n, " / ".join(names)) for n, names in dupes.items()))
    add(SOFT, "状态与正文目录对应", not problems, "；".join(problems) if problems else "一一对应")

    hard_ok = all(r["ok"] for r in results if r["level"] == HARD)
    return hard_ok, results


def build_checks(hard_ok, results):
    """整理成可以写进章节记录 checks 字段的结构。"""
    return {
        "at": now_stamp(),
        "ok": hard_ok,
        "problems": [r["message"] for r in results if r["level"] == HARD and not r["ok"]],
        "warnings": [r["message"] for r in results if r["level"] == SOFT and not r["ok"]],
    }


def record_checks(book, number, hard_ok, results):
    """把校验结果写进该章的 checks 字段。只记录，不改状态。"""
    state = load_state(book)
    entry = get_chapter(state, number)
    if entry is None:
        return False
    entry["checks"] = build_checks(hard_ok, results)
    save_state(book, state)
    return True


def print_results(number, results, quiet=False):
    for r in results:
        if r["ok"]:
            mark = "通过"
        elif r["level"] == HARD:
            mark = "未过"
        else:
            mark = "提醒"
        first, _, rest = r["message"].partition("\n")
        print("  [{}] {} {}".format(mark, pad(r["name"], text_width("状态与正文目录对应") + 2), first))
        for extra in rest.splitlines():
            print("         " + extra.strip())
    if quiet:
        return
    print()
    print("  人工核对 · 连贯（逐条打勾，核对完再提交待审）")
    for i, item in enumerate(COHERENCE_ITEMS, start=1):
        print("    [ ] {}. {}".format(i, item))
    print("  人工核对 · 信息层次")
    for i, item in enumerate(KNOWLEDGE_ITEMS, start=1):
        print("    [ ] {}. {}".format(i, item))


def run(argv=None):
    parser = argparse.ArgumentParser(
        description="一章写完后跑一遍：字数、禁忌词、文件齐全，并打印人工核对清单。")
    parser.add_argument("--book", help="书目录（含 book.json）")
    parser.add_argument("--chapter", type=int, help="章号")
    parser.add_argument("--file", help="直接指定章节文件；可与 --chapter 同用")
    parser.add_argument("--all", action="store_true", help="检查正文目录里所有已有文件的章")
    parser.add_argument("--record", action="store_true",
                        help="把结果记进状态文件的 checks 字段（不改状态）")
    parser.add_argument("--quiet", action="store_true", help="不打印人工核对清单")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = parser.parse_args(argv)

    if not args.book:
        parser.print_help()
        return 2
    book = open_book(args.book)

    if args.all:
        state = load_state(book)
        rows = []
        any_hard_bad = False
        counted = set()
        for number, path, status in booklib.all_chapter_paths(book):
            counted.add(number)
            hard_ok, results = check_one(book, number, path)
            counts = count_file(path)
            any_hard_bad = any_hard_bad or not hard_ok
            verdict = "硬性检查全过" if hard_ok else "未过：" + "、".join(
                r["name"] for r in results if r["level"] == HARD and not r["ok"])
            warned = [r["name"] for r in results if r["level"] == SOFT and not r["ok"]]
            if warned:
                verdict += "（提醒：" + "、".join(warned) + "）"
            rows.append([number, STATUS_LABELS.get(status, "未登记") if status else "未登记",
                         path.stem, counts[book.count_basis], verdict])
        for entry in state["chapters"]:
            if entry["number"] not in counted:
                rows.append([entry["number"], STATUS_LABELS.get(entry["status"], entry["status"]),
                             entry.get("title", ""), "—", "尚无正文，跳过"])
        if args.json:
            print(json.dumps([dict(zip(("chapter", "status", "title", "count", "verdict"), r)) for r in rows],
                             ensure_ascii=False, indent=2))
        else:
            print("《{}》全书体检（下限 {} {}）".format(book.title, book.min_chars, BASIS_LABELS[book.count_basis]))
            booklib.print_table(["章", "状态", "标题", BASIS_LABELS[book.count_basis], "结论"], rows)
        return 1 if any_hard_bad else 0

    if args.chapter is None and not args.file:
        parser.print_help()
        print("\n请指定 --chapter 章号、--file 文件，或用 --all。", file=sys.stderr)
        return 2

    path_arg = None
    if args.file:
        path_arg = Path(args.file)
        if not path_arg.is_absolute():
            path_arg = (Path.cwd() / path_arg)
        if not path_arg.is_file():
            path_arg = book.dir / args.file
    number = args.chapter
    if number is None:
        parsed = booklib.parse_chapter_name(path_arg.name) if path_arg else None
        number = parsed[0] if parsed else 0
    hard_ok, results = check_one(book, number, path_arg)
    counts = count_file(path_arg) if path_arg and path_arg.is_file() else {"chars": 0, "han": 0}
    title = ""
    state = load_state(book)
    entry = get_chapter(state, number)
    if entry:
        title = entry.get("title", "")

    recorded = False
    if args.record:
        recorded = record_checks(book, number, hard_ok, results)

    if args.json:
        print(json.dumps({
            "book": book.title,
            "chapter": number,
            "title": title,
            "status": entry["status"] if entry else None,
            "chars": counts["chars"],
            "han": counts["han"],
            "basis": book.count_basis,
            "min_chars": book.min_chars,
            "hard_ok": hard_ok,
            "recorded": recorded,
            "results": results,
            "manual": {"coherence": COHERENCE_ITEMS, "knowledge": KNOWLEDGE_ITEMS},
        }, ensure_ascii=False, indent=2))
        return 0 if hard_ok else 1

    print("《{}》第 {} 章 {}".format(book.title, number, title))
    print_results(number, results, args.quiet)
    if args.record:
        print()
        print("  已把校验结果记入 checks 字段；章节状态没有变，仍是「{}」。".format(
            STATUS_LABELS[entry["status"]] if entry else "未登记"))
    hard_total = sum(1 for r in results if r["level"] == HARD)
    hard_bad = sum(1 for r in results if r["level"] == HARD and not r["ok"])
    soft_bad = sum(1 for r in results if r["level"] == SOFT and not r["ok"])
    print()
    if hard_bad:
        print("结论：硬性检查 {} 项，未通过 {} 项 → 不能提交待审。".format(hard_total, hard_bad))
    else:
        notes = "，另有 {} 条提醒".format(soft_bad) if soft_bad else ""
        print("结论：硬性检查 {} 项全过{} → 可以提交待审（submit），等作者确认后才会锁定。".format(
            hard_total, notes))
    return 0 if hard_ok else 1


if __name__ == "__main__":
    sys.exit(run())
