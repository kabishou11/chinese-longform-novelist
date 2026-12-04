#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""章节状态机：登记章节、推进状态、显式锁定。

对外状态只有四个：
    pending         待写
    in_progress     写作中（中断后恢复仍是这个状态）
    pending_review  写完且校验通过，等待作者确认
    locked          作者已确认并锁定

合法跳转（其余一律拒绝）：
    pending / in_progress --start-->            in_progress
    in_progress          --submit-->            pending_review   （会先跑一遍校验）
    pending_review       --revise-->            in_progress      （作者要求修改）
    pending_review       --lock --confirm-->    locked            （唯一变成正典的动作）
    locked               --unlock --confirm --> in_progress      （必须写原因）
    in_progress / pending_review --withdraw-->  pending           （退回重写）

默认逐章串行：上一章没锁定时，start 下一章会被拒绝，除非显式加 --allow-parallel。

用法示例：
    python3 scripts/chapter_state.py --book books/我的书 list
    python3 scripts/chapter_state.py --book books/我的书 add 3 --title "夜航"
    python3 scripts/chapter_state.py --book books/我的书 start 3
    python3 scripts/chapter_state.py --book books/我的书 submit 3
    python3 scripts/chapter_state.py --book books/我的书 lock 3 --confirm

退出码：0 成功；2 用法错误或跳转被拒绝。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import booklib  # noqa: E402
import check_chapter  # noqa: E402
from booklib import (  # noqa: E402
    BUSY_STATUSES,
    STATUSES,
    STATUS_LABELS,
    add_history,
    chapter_filename,
    chapter_files_in,
    count_file,
    get_chapter,
    load_state,
    new_entry,
    now_stamp,
    open_book,
    print_table,
    save_state,
)

# 命令名 -> (允许的来源状态, 目标状态, 说明)
TRANSITIONS = {
    "start": ({"pending", "in_progress"}, "in_progress", "开始写 / 中断后续写"),
    "submit": ({"in_progress"}, "pending_review", "校验并提交待审"),
    "revise": ({"pending_review"}, "in_progress", "作者要求修改"),
    "lock": ({"pending_review"}, "locked", "作者确认并锁定"),
    "unlock": ({"locked"}, "in_progress", "解锁改稿"),
    "withdraw": ({"in_progress", "pending_review"}, "pending", "退回待写"),
}
COMMAND_FOR_STATUS = {
    "in_progress": None,  # 可能是 start / revise / unlock，按当前状态判断
    "pending_review": "submit",
    "locked": "lock",
    "pending": "withdraw",
}


def refuse(message):
    print("已拒绝：" + message, file=sys.stderr)
    sys.exit(2)


def need_chapter(state, number):
    entry = get_chapter(state, number)
    if entry is None:
        refuse("第 {} 章还没有登记。先 add {} --title 标题，或 sync --apply。".format(number, number))
    return entry


def label(status):
    return STATUS_LABELS.get(status, status)


def busy_chapters(state, except_number=None):
    return [c for c in state["chapters"]
            if c["number"] != except_number and c["status"] in BUSY_STATUSES]


def next_step_hint(state):
    for status in ("in_progress", "pending_review"):
        numbers = [c["number"] for c in state["chapters"] if c["status"] == status]
        if numbers:
            if status == "in_progress":
                return "写作中：第 {} 章。读 12 交接包和本章已写片段，接着往下写；写完跑 check_chapter.py，再 submit。".format(
                    "、".join(str(n) for n in numbers))
            return "待审：第 {} 章。等作者确认；确认后执行 lock 章号 --confirm。确认之前不要开下一章。".format(
                "、".join(str(n) for n in numbers))
    pending = [c["number"] for c in state["chapters"] if c["status"] == "pending"]
    if pending:
        return "下一步：填好第 {} 章的细纲和交接包，再 start {}。".format(pending[0], pending[0])
    numbers = [c["number"] for c in state["chapters"]]
    if numbers:
        return "最后一章（第 {} 章）已锁定。下一步：add {} 登记新章，填好细纲和交接包，再 start。".format(
            max(numbers), max(numbers) + 1)
    return "还没有登记任何章节。先用 add 章号 --title 标题 登记第一章。"


# ---------- 各命令 ----------

def cmd_list(book, args):
    state = load_state(book)
    if not state["chapters"]:
        print("还没有登记任何章节（状态文件：{}）。".format(book.rel(book.state_path)))
        print("可以 add 章号 --title 标题 逐章登记，或 sync --apply 导入正文目录里已有的章节文件。")
        return 0
    rows = []
    data = []
    for entry in state["chapters"]:
        path = book.dir / entry["file"] if entry.get("file") else None
        exists = bool(path and path.is_file())
        counts = count_file(path) if exists else {"chars": 0, "han": 0}
        rows.append([entry["number"], label(entry["status"]), counts[book.count_basis],
                     entry.get("title", ""), "有" if exists else "无"])
        data.append({
            "number": entry["number"],
            "title": entry.get("title", ""),
            "status": entry["status"],
            "file": entry.get("file", ""),
            "file_exists": exists,
            "chars": counts["chars"],
            "han": counts["han"],
            "locked_at": entry.get("locked_at", ""),
            "updated_at": entry.get("updated_at", ""),
        })
    header = {"chars": "有效字数", "han": "汉字"}[book.count_basis]
    if args.json:
        print(json.dumps({"book": book.title, "chapters": data}, ensure_ascii=False, indent=2))
        return 0
    tally = Counter(entry["status"] for entry in state["chapters"])
    print("《{}》  下限 {} {}  共 {} 章：{}".format(
        book.title, book.min_chars, header, len(state["chapters"]),
        " · ".join("{} {}".format(label(s), tally.get(s, 0)) for s in STATUSES)))
    print()
    print_table(["章", "状态", header, "标题", "正文文件"], rows)
    print()
    print(next_step_hint(state))
    return 0


def cmd_show(book, args):
    state = load_state(book)
    entry = need_chapter(state, args.number)
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    return 0


def cmd_add(book, args):
    state = load_state(book)
    if get_chapter(state, args.number) is not None:
        refuse("第 {} 章已经登记过了。".format(args.number))
    if args.number < 1:
        refuse("章号从 1 开始。")
    default_file = book.rel(book.chapter_dir / chapter_filename(args.number, args.title, book.chapter_pad))
    file_rel = args.file or default_file
    if args.file and Path(args.file).is_file():
        file_rel = book.rel(Path(args.file))
    entry = new_entry(args.number, args.title, file_rel)
    state["chapters"].append(entry)
    state["chapters"].sort(key=lambda c: c["number"])
    save_state(book, state)
    print("已登记第 {} 章「{}」，状态：待写。正文将写到 {}".format(
        args.number, args.title, file_rel))
    return 0


def cmd_start(book, args):
    state = load_state(book)
    entry = need_chapter(state, args.number)
    allowed, target, _ = TRANSITIONS["start"]
    if entry["status"] not in allowed:
        refuse("第 {} 章现在是「{}」，不能开始写。{} ".format(
            args.number, label(entry["status"]),
            "待审的章请等作者确认，或用 revise 按作者意见修改。" if entry["status"] == "pending_review"
            else "锁定的章要先 unlock --confirm --reason。"))
    busy = busy_chapters(state, args.number)
    busy_text = "、".join("第 {} 章（{}）".format(c["number"], label(c["status"])) for c in busy)
    if busy and not args.allow_parallel:
        refuse("默认逐章串行：{}还没锁定。等它锁定再开下一章；确要并行请加 --allow-parallel。".format(busy_text))
    if busy:
        print("提醒：正在并行写作（{}）。这不是默认做法；几章共用的账本要分别标明各自改了什么。".format(busy_text))
    earlier = [c["number"] for c in state["chapters"] if c["number"] < args.number and c["status"] == "pending"]
    if earlier:
        print("提醒：第 {} 章还是待写状态，这一章会写到它前面。".format("、".join(str(n) for n in earlier)))
    previous = entry["status"]
    resumed = previous == "in_progress"
    entry["status"] = target
    entry.setdefault("started_at", now_stamp())
    entry["updated_at"] = now_stamp()
    add_history(entry, previous, target, args.note, args.by, "resume" if resumed else "start")
    save_state(book, state)
    if resumed:
        print("第 {} 章继续写作中（中断续写）：先读 12 交接包和本章已写片段，接着往下写；不要另起平行文件。".format(
            args.number))
    else:
        print("第 {} 章 → 写作中。动笔前先过一遍写前清单（15_续写工作流.md）。".format(args.number))
    return 0


def cmd_submit(book, args):
    state = load_state(book)
    entry = need_chapter(state, args.number)
    allowed, target, _ = TRANSITIONS["submit"]
    if entry["status"] not in allowed:
        refuse("第 {} 章现在是「{}」，只有写作中的章才能提交待审。".format(args.number, label(entry["status"])))
    hard_ok, results = check_chapter.check_one(book, args.number)
    print("提交前校验：")
    check_chapter.print_results(args.number, results)
    print()
    if not hard_ok:
        if not args.force:
            refuse("校验未通过，不能进入待审。先改到通过；作者有意接受时（比如刻意写短章）用 --force --note 说明。")
        if not args.note:
            refuse("用 --force 跳过校验时必须用 --note 写明作者为什么接受。")
    entry["checks"] = check_chapter.build_checks(hard_ok, results)
    previous = entry["status"]
    entry["status"] = target
    entry["updated_at"] = now_stamp()
    add_history(entry, previous, target, args.note, args.by, "submit" + (" --force" if not hard_ok else ""))
    save_state(book, state)
    print("第 {} 章 → 待审。现在交给作者：先正文，再账本变更，最后未决问题。".format(args.number))
    print("作者确认后执行：lock {} --confirm。在此之前不要开下一章。".format(args.number))
    return 0


def cmd_revise(book, args):
    state = load_state(book)
    entry = need_chapter(state, args.number)
    allowed, target, _ = TRANSITIONS["revise"]
    if entry["status"] not in allowed:
        refuse("第 {} 章现在是「{}」，只有待审的章才能按作者意见退回修改。".format(args.number, label(entry["status"])))
    if not args.note:
        refuse("退回修改要写明作者的意见：--note \"……\"")
    previous = entry["status"]
    entry["status"] = target
    entry["updated_at"] = now_stamp()
    add_history(entry, previous, target, args.note, args.by, "revise")
    save_state(book, state)
    print("第 {} 章 → 写作中（按作者意见修改）。改完重新 submit。".format(args.number))
    return 0


def cmd_lock(book, args):
    state = load_state(book)
    entry = need_chapter(state, args.number)
    allowed, target, _ = TRANSITIONS["lock"]
    if not args.confirm:
        refuse("锁定是唯一把一章变成正典的动作，必须由作者显式确认：加 --confirm。")
    if entry["status"] not in allowed:
        refuse("第 {} 章现在是「{}」，只有待审的章才能锁定。不能跳过写作、校验和作者确认。".format(
            args.number, label(entry["status"])))
    checks = entry.get("checks") or {}
    if not checks.get("ok"):
        print("提醒：这一章没有记录到「校验通过」，本次锁定视为作者明知并接受。")
    previous = entry["status"]
    entry["status"] = target
    entry["locked_at"] = now_stamp()
    entry["locked_by"] = args.by
    entry["updated_at"] = entry["locked_at"]
    add_history(entry, previous, target, args.note, args.by, "lock")
    save_state(book, state)
    print("第 {} 章 已锁定（{}）。从现在起它是正典，默认不再改动。".format(args.number, entry["locked_at"]))
    print("收尾：确认摘要与各账本已更新，交接包已指向下一章。")
    return 0


def cmd_unlock(book, args):
    state = load_state(book)
    entry = need_chapter(state, args.number)
    allowed, target, _ = TRANSITIONS["unlock"]
    if not args.confirm:
        refuse("改动锁定章必须由作者显式确认：加 --confirm。")
    if not args.reason:
        refuse("改动锁定章必须写明原因：--reason \"……\"")
    if entry["status"] not in allowed:
        refuse("第 {} 章现在是「{}」，不是锁定章。".format(args.number, label(entry["status"])))
    previous = entry["status"]
    entry["status"] = target
    entry["updated_at"] = now_stamp()
    entry.setdefault("revisions", []).append({
        "unlocked_at": entry["updated_at"], "reason": args.reason, "by": args.by,
        "previous_lock": entry.get("locked_at", ""),
    })
    add_history(entry, previous, target, args.reason, args.by, "unlock")
    save_state(book, state)
    print("第 {} 章已解锁 → 写作中。原因：{}".format(args.number, args.reason))
    print("接下来：改稿 → submit → 作者再次确认 → lock；并把原因与改动范围记入 01_作者决策与变更日志.md。")
    return 0


def cmd_withdraw(book, args):
    state = load_state(book)
    entry = need_chapter(state, args.number)
    allowed, target, _ = TRANSITIONS["withdraw"]
    if not args.note:
        refuse("退回待写要写明原因：--note \"……\"")
    if entry["status"] not in allowed:
        refuse("第 {} 章现在是「{}」，不能退回待写。".format(args.number, label(entry["status"])))
    previous = entry["status"]
    entry["status"] = target
    entry["updated_at"] = now_stamp()
    add_history(entry, previous, target, args.note, args.by, "withdraw")
    save_state(book, state)
    print("第 {} 章 → 待写。原因：{}".format(args.number, args.note))
    return 0


def cmd_set(book, args):
    """通用入口：set 章号 状态。按目标状态换算成具体命令，跳转规则完全相同。"""
    if args.status not in STATUSES:
        refuse("未知状态「{}」。可用：{}。".format(args.status, "、".join(STATUSES)))
    state = load_state(book)
    entry = need_chapter(state, args.number)
    if entry["status"] == args.status:
        if args.status == "in_progress":
            return cmd_start(book, args)
        print("第 {} 章已经是「{}」，无需改动。".format(args.number, label(args.status)))
        return 0
    command = COMMAND_FOR_STATUS[args.status]
    if command is None:
        command = "revise" if entry["status"] == "pending_review" else (
            "unlock" if entry["status"] == "locked" else "start")
    return DISPATCH[command](book, args)


def cmd_sync(book, args):
    """核对正文目录与状态文件；--apply 时把没登记的章节文件登记进来。"""
    state = load_state(book)
    files = chapter_files_in(book.chapter_dir)
    registered = {c.get("number") for c in state["chapters"]}
    orphans = sorted(set(files) - registered)
    lost = [c["number"] for c in state["chapters"]
            if c.get("file") and c.get("status") != "pending" and not (book.dir / c["file"]).is_file()]
    dupes = {n: [p.name for p in ps] for n, ps in files.items() if len(ps) > 1}

    print("正文目录：{}".format(book.rel(book.chapter_dir)))
    print("已登记 {} 章，目录里有 {} 个章号。".format(len(state["chapters"]), len(files)))
    if orphans:
        print("有文件但未登记：第 {} 章".format("、".join(str(n) for n in orphans)))
    else:
        print("没有未登记的章节文件。")
    if lost:
        print("已登记且已动笔、但找不到文件：第 {} 章".format("、".join(str(n) for n in lost)))
    for number, names in dupes.items():
        print("同一章号有多个文件：第 {} 章（{}）".format(number, " / ".join(names)))
    if dupes:
        orphans = [n for n in orphans if n not in dupes]
        print("重复章号不会登记，请先手动整理。")

    if not args.apply:
        print()
        print("这是预演，没有改动。加 --apply 登记未登记的章节文件。")
        return 0
    if args.status not in ("pending", "locked"):
        refuse("--status 只能是 pending（导入为待写）或 locked（导入为已锁定）。")
    if args.status == "locked" and not args.confirm:
        refuse("把导入的章直接登记为已锁定，等于作者确认它们是定稿：请加 --confirm。")

    added = 0
    for number in orphans:
        for path in files[number]:
            parsed = booklib.parse_chapter_name(path.name)
            entry = new_entry(number, parsed[1], book.rel(path))
            if args.status == "locked":
                entry["status"] = "locked"
                entry["locked_at"] = now_stamp()
                entry["locked_by"] = args.by
                add_history(entry, "", "locked", args.note or "导入既有正文，作者确认直接登记为已锁定",
                            args.by, "import-locked")
            else:
                add_history(entry, "", "pending", args.note, args.by, "import-pending")
            state["chapters"].append(entry)
            added += 1
    if added:
        state["chapters"].sort(key=lambda c: c["number"])
        save_state(book, state)
    print()
    print("已登记 {} 章，状态：{}。".format(added, label(args.status)))
    return 0


DISPATCH = {
    "list": cmd_list,
    "show": cmd_show,
    "add": cmd_add,
    "start": cmd_start,
    "submit": cmd_submit,
    "revise": cmd_revise,
    "lock": cmd_lock,
    "unlock": cmd_unlock,
    "withdraw": cmd_withdraw,
    "set": cmd_set,
    "sync": cmd_sync,
}


def run(argv=None):
    parser = argparse.ArgumentParser(description="章节状态机：登记章节、推进状态、显式锁定。")
    parser.add_argument("--book", required=True, help="书目录（含 book.json）")
    sub = parser.add_subparsers(dest="cmd", metavar="命令")
    sub.required = True

    p = sub.add_parser("list", help="列出各章状态与字数")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("show", help="查看一章的完整记录")
    p.add_argument("number", type=int)

    p = sub.add_parser("add", help="登记新章（待写）")
    p.add_argument("number", type=int)
    p.add_argument("--title", default="", help="章节标题")
    p.add_argument("--file", help="正文文件相对路径；默认按「第XXX章_标题.md」生成")

    p = sub.add_parser("start", help="开始写 / 中断后继续写 → 写作中")
    _number(p)
    _common(p, allow_parallel=True)

    p = sub.add_parser("submit", help="跑校验并提交待审")
    _number(p)
    _common(p)
    p.add_argument("--force", action="store_true", help="作者接受校验未过时强行提交，须配 --note")

    p = sub.add_parser("revise", help="待审 → 写作中（按作者意见修改）")
    _number(p)
    _common(p, need_note=True)

    p = sub.add_parser("lock", help="作者确认并锁定（必须 --confirm）")
    _number(p)
    _common(p)
    p.add_argument("--confirm", action="store_true", help="作者明确确认")

    p = sub.add_parser("unlock", help="解锁改稿（必须 --confirm 和 --reason）")
    _number(p)
    _common(p)
    p.add_argument("--confirm", action="store_true", help="作者明确确认")
    p.add_argument("--reason", default="", help="为什么要改锁定章")

    p = sub.add_parser("withdraw", help="退回待写")
    _number(p)
    _common(p, need_note=True)

    p = sub.add_parser("set", help="set 章号 状态；跳转规则与各命令相同")
    p.add_argument("number", type=int)
    p.add_argument("status", help="pending / in_progress / pending_review / locked")
    _common(p, allow_parallel=True)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--reason", default="")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("sync", help="核对正文目录与状态文件；--apply 登记未登记的章")
    p.add_argument("--apply", action="store_true", help="真的写入；不加只预演")
    p.add_argument("--status", default="pending", choices=("pending", "locked"),
                   help="导入时的状态；locked 需要 --confirm")
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--note", default="")
    p.add_argument("--by", default="作者")

    args = parser.parse_args(argv)
    book = open_book(args.book)
    return DISPATCH[args.cmd](book, args)


def _number(parser):
    parser.add_argument("number", type=int, help="章号")


def _common(parser, allow_parallel=False, need_note=False):
    parser.add_argument("--by", default="作者", help="谁做的这个动作")
    parser.add_argument("--note", default="", required=need_note, help="备注；改锁定章时写原因")
    if allow_parallel:
        parser.add_argument("--allow-parallel", action="store_true",
                            help="确要并行写多章时才加；默认逐章串行")


if __name__ == "__main__":
    sys.exit(run())
