#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""烟雾测试：在仓库内的 .selftest/ 临时目录里造一部测试书，
把每个脚本都跑一遍（包括应当被拒绝的状态跳转），结束后清理。

    python3 scripts/selftest.py

测试正文是程序生成的重复句子，不是小说，也不会留在仓库里。
另有两项不改任何文件的核对：脚本只 import 标准库；示例书的状态、字数与「示例，非正典」
标记和文档里引用的一致。
退出码 0 表示全部通过；1 表示有项目未通过。
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import shutil
import site
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
SCRATCH = ROOT / ".selftest"
EXAMPLE = ROOT / "examples" / "暮港秤星"
SCORE = [0, 0]  # 通过数, 总数

FILLER = "潮水退到第二级石阶，林衡把秤盘擦干，等第一位客人上门。\n"
LONG_TEXT = "# 第001章 测试\n\n" + FILLER * 100  # 约 2700 字，超过默认下限 2000
SHORT_TEXT = "# 第001章 测试\n\n这一段故意写得很短。\n"


def run(args, expect=0, has_text=None):
    """跑一个脚本，核对退出码；has_text 不为空时还要求输出里含有这段文字。"""
    proc = subprocess.run([sys.executable] + [str(a) for a in args], capture_output=True, text=True)
    output = proc.stdout + proc.stderr
    good = proc.returncode == expect and (has_text is None or has_text in output)
    SCORE[1] += 1
    if good:
        SCORE[0] += 1
    shown = " ".join(str(a) for a in args[1:]).replace(str(ROOT) + os.sep, "")
    print("[{}] 退出码应为 {}：{}".format("通过" if good else "未过", expect, shown))
    if not good:
        print("    实际退出码：{}".format(proc.returncode))
        for line in output.replace(str(ROOT) + os.sep, "").splitlines():
            print("    | " + line)
    return proc


def check(name, cond):
    SCORE[1] += 1
    if cond:
        SCORE[0] += 1
    print("[{}] {}".format("通过" if cond else "未过", name))


def json_output(proc):
    """解析脚本输出里的 JSON；解析不了时记为未通过并返回空结构。"""
    try:
        return json.loads(proc.stdout)
    except ValueError:
        check("输出应该是合法 JSON", False)
        return {}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def test_new_book(book):
    print("\n== 新建书目录 ==")
    run([SCRIPTS / "new_book.py", book, "--title", "测试书", "--author", "测试者"], 0, "新书目录已建好")
    cfg = read_json(book / "book.json")
    check("book.json 写好了书名", cfg["title"] == "测试书" and cfg["author"] == "测试者")
    check("禁忌词表已复制到书目录", (book / "config" / "style-forbidden.txt").is_file())
    check("状态文件已生成且为空", read_json(book / "chapter-state.json")["chapters"] == [])
    check("正文与摘要目录已建好", (book / "09_正式正文").is_dir() and (book / "10_章节摘要与场景索引").is_dir())
    check("模板文件齐全", all((book / name).is_file() for name in (
        "00_全书创作总纲.md", "01_作者决策与变更日志.md", "02_世界观与地理.md",
        "03_力量体系与战力账本.md", "04_人物档案与关系.md", "05_时间线.md", "06_伏笔账本.md",
        "07_读者已知与角色知识.md", "11_物品经济伤病状态.md", "12_近期续写交接包.md",
        "13_文风与审稿规范.md", "14_主笔接手摘要.md", "15_续写工作流.md")))
    check("（书名）占位已替换", "《测试书》" in (book / "00_全书创作总纲.md").read_text(encoding="utf-8"))
    run([SCRIPTS / "new_book.py", book, "--title", "测试书"], 2, "不是空目录")


def test_count_and_style():
    print("\n== 字数与禁忌词 ==")
    sample = SCRATCH / "样张"
    sample.mkdir()
    words = ROOT / "config" / "style-forbidden.example.txt"
    (sample / "短.md").write_text(SHORT_TEXT, encoding="utf-8")
    (sample / "长.md").write_text(LONG_TEXT, encoding="utf-8")
    (sample / "带禁忌词.md").write_text(LONG_TEXT + "综上所述，这一句只是用来测试禁忌词扫描。\n", encoding="utf-8")
    (sample / "注释.md").write_text("<!-- 综上所述：这一行在注释里 -->\n" + LONG_TEXT, encoding="utf-8")
    run([SCRIPTS / "count_words.py", "--file", sample / "短.md", "--min", "2000"], 1, "不达标")
    proc = run([SCRIPTS / "count_words.py", "--file", sample / "长.md", "--min", "2000", "--json"], 0)
    data = json_output(proc)
    check("长文达标且 JSON 可解析", bool(data) and data[0]["ok"] is True and data[0]["chars"] >= 2000)
    proc = run([SCRIPTS / "count_words.py", "--file", sample / "短.md", "--json"], 0)
    data = json_output(proc)
    check("章名与标记不计入字数", bool(data) and data[0]["chars"] == len("这一段故意写得很短。"))
    run([SCRIPTS / "style_check.py", "--file", sample / "带禁忌词.md", "--words", words], 1, "综上所述")
    run([SCRIPTS / "style_check.py", "--file", sample / "长.md", "--words", words], 0, "命中 0 处")
    run([SCRIPTS / "style_check.py", "--file", sample / "注释.md", "--words", words], 0, "命中 0 处")


def test_state(book):
    print("\n== 章节状态机 ==")
    st = [SCRIPTS / "chapter_state.py", "--book", book]
    text_dir = book / "09_正式正文"
    ch1 = text_dir / "第001章_起.md"
    ch2 = text_dir / "第002章_承.md"
    run(st + ["list"], 0, "还没有登记任何章节")
    run(st + ["lock", "1", "--confirm"], 2, "还没有登记")
    for number, title in ((1, "起"), (2, "承"), (3, "转")):
        run(st + ["add", str(number), "--title", title], 0, "待写")
    check("登记的正文路径带目录前缀",
          read_json(book / "chapter-state.json")["chapters"][0]["file"] == "09_正式正文/第001章_起.md")
    run(st + ["add", "1", "--title", "重复"], 2, "已经登记过")
    run(st + ["list"], 0, "共 3 章")

    print("-- 非法跳转一律被拒绝 --")
    run(st + ["lock", "1", "--confirm"], 2, "不能跳过")
    run(st + ["set", "1", "locked", "--confirm"], 2)
    run(st + ["set", "1", "pending_review"], 2)
    run(st + ["submit", "1"], 2, "只有写作中的章")
    run(st + ["unlock", "1", "--confirm", "--reason", "测试"], 2, "不是锁定章")
    run(st + ["withdraw", "1", "--note", "测试"], 2, "不能退回待写")

    print("-- 串行默认与合法流转 --")
    run(st + ["start", "1"], 0, "写作中")
    run(st + ["start", "2"], 2, "默认逐章串行")
    run(st + ["start", "2", "--allow-parallel"], 0, "并行")
    run(st + ["withdraw", "2", "--note", "测试：退回"], 0, "待写")
    run(st + ["submit", "1"], 2, "不能进入待审")
    ch1.write_text(SHORT_TEXT, encoding="utf-8")
    run(st + ["submit", "1"], 2, "不能进入待审")
    ch1.write_text(LONG_TEXT + "综上所述，测试。\n", encoding="utf-8")
    run(st + ["submit", "1"], 2, "不能进入待审")
    ch1.write_text(LONG_TEXT, encoding="utf-8")
    run(st + ["start", "1"], 0, "继续写作中")
    run(st + ["submit", "1"], 0, "待审")
    run(st + ["start", "1"], 2, "不能开始写")
    run(st + ["lock", "1"], 2, "必须由作者显式确认")
    run(st + ["lock", "1", "--confirm"], 0, "已锁定")
    run(st + ["start", "1"], 2)
    run(st + ["unlock", "1", "--confirm"], 2, "必须写明原因")
    run(st + ["unlock", "1", "--confirm", "--reason", "测试：改锁定章"], 0, "已解锁")
    run(st + ["submit", "1"], 0)
    run(st + ["lock", "1", "--confirm"], 0, "已锁定")
    record = json_output(run(st + ["show", "1"], 0))
    check("解锁原因写进了 revisions", len(record.get("revisions", [])) == 1)
    check("历史保留了每一次流转", [h["to"] for h in record["history"]] == [
        "in_progress", "in_progress", "pending_review", "locked", "in_progress", "pending_review", "locked"])

    ch2.write_text(LONG_TEXT, encoding="utf-8")
    run(st + ["start", "2"], 0)
    run(st + ["submit", "2"], 0)
    run(st + ["revise", "2"], 2)
    run(st + ["revise", "2", "--note", "作者：结尾太赶"], 0, "按作者意见修改")
    run(st + ["withdraw", "2", "--note", "测试：整章重写"], 0, "待写")

    print("-- sync：正文目录与状态文件对账 --")
    (text_dir / "第004章_孤儿.md").write_text(SHORT_TEXT, encoding="utf-8")
    run(st + ["sync"], 0, "有文件但未登记")
    check("预演不写入", 4 not in [c["number"] for c in read_json(book / "chapter-state.json")["chapters"]])
    run(st + ["sync", "--apply"], 0, "已登记 1 章")
    check("未登记的文件按 pending 登记", read_json(book / "chapter-state.json")["chapters"][3]["status"] == "pending")
    (text_dir / "第005章_又一篇.md").write_text(LONG_TEXT, encoding="utf-8")
    run(st + ["sync", "--apply", "--status", "locked"], 2, "请加 --confirm")
    run(st + ["sync", "--apply", "--status", "locked", "--confirm"], 0, "已登记 1 章")
    data = json_output(run(st + ["list", "--json"], 0))
    check("list --json 的状态与预期一致", {c["number"]: c["status"] for c in data.get("chapters", [])} == {
        1: "locked", 2: "pending", 3: "pending", 4: "pending", 5: "locked"})
    run(st + ["list"], 0, "下一步")


def test_check(book):
    print("\n== 写后校验 ==")
    ck = [SCRIPTS / "check_chapter.py", "--book", book]
    run(ck + ["--chapter", "3"], 1, "找不到第 3 章的正文文件")
    run(ck + ["--chapter", "4"], 1, "下限 2000")
    run(ck + ["--chapter", "2", "--quiet"], 0, "可以提交待审")
    data = json_output(run(ck + ["--chapter", "1", "--json"], 0))
    check("硬性检查全过", data.get("hard_ok") is True)
    check("带出人工核对清单",
          len(data.get("manual", {}).get("coherence", [])) == 9 and len(data.get("manual", {}).get("knowledge", [])) == 4)
    run(ck + ["--chapter", "1", "--quiet"], 0, "可以提交待审")
    run(ck + ["--all"], 1, "全书体检")
    run(ck, 2)
    run([SCRIPTS / "check_chapter.py", "--book", SCRATCH / "不存在", "--chapter", "1"], 2, "找不到书目配置")

    print("-- --record 只记录校验结果，不改状态 --")
    other = SCRATCH / "另一部书"
    run([SCRIPTS / "new_book.py", other, "--title", "另一部书"], 0)
    run([SCRIPTS / "chapter_state.py", "--book", other, "add", "1", "--title", "试"], 0)
    run([SCRIPTS / "chapter_state.py", "--book", other, "start", "1"], 0)
    (other / "09_正式正文" / "第001章_试.md").write_text(LONG_TEXT, encoding="utf-8")
    ck2 = [SCRIPTS / "check_chapter.py", "--book", other]
    run(ck2 + ["--chapter", "1", "--record"], 0, "章节状态没有变")
    entry = read_json(other / "chapter-state.json")["chapters"][0]
    recorded = entry.get("checks") or {}
    check("checks 字段写入、状态仍是 in_progress",
          entry["status"] == "in_progress" and recorded.get("ok") is True)
    (other / "09_正式正文" / "第001章_试.md").write_text(SHORT_TEXT, encoding="utf-8")
    run(ck2 + ["--chapter", "1", "--record", "--quiet"], 1)
    entry = read_json(other / "chapter-state.json")["chapters"][0]
    recorded = entry.get("checks") or {}
    check("校验未过时记下 problems，状态不变",
          entry["status"] == "in_progress" and recorded.get("ok") is False and recorded.get("problems"))
    run([SCRIPTS / "chapter_state.py", "--book", other, "submit", "1", "--force"], 2, "必须用 --note")
    run([SCRIPTS / "chapter_state.py", "--book", other, "submit", "1", "--force",
         "--note", "作者：这是刻意的短序章"], 0, "待审")
    run([SCRIPTS / "count_words.py", "--book", other, "--all"], 1)
    run([SCRIPTS / "count_words.py", "--book", other, "--chapter", "1"], 1, "不达标")
    run([SCRIPTS / "style_check.py", "--book", other, "--all"], 0)


def test_study(book):
    print("\n== 只读书房 ==")
    sys.path.insert(0, str(SCRIPTS))
    import study_server

    summary = study_server.build_summary(book)
    check("摘要统计与状态一致", summary["tally"] == {
        "pending": 3, "in_progress": 0, "pending_review": 0, "locked": 2})
    check("账本存在性已读出", summary["ledgers"] and all(item["exists"] for item in summary["ledgers"]))
    check("交接包标题已读出", len(summary["handoff"]["headings"]) > 0)

    handler = study_server.make_handler(book)
    handler.log_message = lambda *unused: None  # 测试时不打印访问日志
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:{}/".format(httpd.server_address[1])

    def get(path, method="GET"):
        request = urllib.request.Request(base + path, data=(b"x" if method != "GET" else None), method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            return error.code, ""
        except (urllib.error.URLError, OSError) as error:
            return 0, str(error)

    try:
        code, body = get("api/book")
        payload = {}
        try:
            payload = json.loads(body)
        except ValueError:
            payload = {}
        check("GET /api/book 返回 200 且是 JSON", code == 200 and payload.get("total") == 5)
        code, body = get("")
        check("GET / 返回页面", code == 200 and "只读" in body)
        code, _ = get("app.js")
        check("静态脚本可取", code == 200)
        check("POST 被拒（只读）", get("api/book", "POST")[0] == 405)
        check("DELETE 被拒（只读）", get("api/book", "DELETE")[0] == 405)
        check("越界路径拿不到书稿", get("../book.json")[0] == 404)
        check("不存在的文件是 404", get("nope.txt")[0] == 404)
    finally:
        httpd.shutdown()
        httpd.server_close()


def imported_top_level(path):
    """解析一个脚本，返回它 import 的顶层模块名。"""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), str(path))):
        if isinstance(node, ast.Import):
            names.update(alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.partition(".")[0])
    return names


def in_stdlib(name):
    """这个顶层模块是不是标准库的一部分。"""
    known = getattr(sys, "stdlib_module_names", None)
    if known is not None:
        return name in known
    spec = importlib.util.find_spec(name)  # 3.9 没有上面那份名单，改看模块文件放在哪
    if spec is None:
        return False
    if spec.origin is None:  # 内建模块没有对应文件
        return True
    origin = Path(spec.origin).resolve()
    installed = [Path(folder).resolve()
                 for folder in site.getsitepackages() + [site.getusersitepackages()]]
    return not any(folder == origin or folder in origin.parents for folder in installed)


def test_stdlib_only():
    print("\n== 只用标准库 ==")
    local = {path.stem for path in SCRIPTS.glob("*.py")}
    names = set()
    for path in sorted(SCRIPTS.glob("*.py")):
        names |= imported_top_level(path)
    names -= local
    foreign = sorted(name for name in names if not in_stdlib(name))
    check("脚本只 import 标准库模块（{} 个{}）".format(
        len(names), "" if not foreign else "；不在标准库：" + "、".join(foreign)), not foreign)


def test_example():
    """示例书本身只读不改；要试会被拒绝的命令，先复制一份到临时目录。"""
    print("\n== 示例书 ==")
    st = [SCRIPTS / "chapter_state.py", "--book", EXAMPLE]
    data = json_output(run(st + ["list", "--json"], 0))
    status = {c["number"]: c["status"] for c in data.get("chapters", [])}
    check("状态：第 1 章已锁定、第 2 章写作中、第 3 章待写",
          status == {1: "locked", 2: "in_progress", 3: "pending"})
    rows = json_output(run([SCRIPTS / "count_words.py", "--book", EXAMPLE, "--all", "--json"], 1))
    counts = {int(row["label"].split(" ")[1]): row["chars"] for row in rows if "chars" in row}
    check("有效字数：第 1 章 191、第 2 章 88", counts == {1: 191, 2: 88})
    run([SCRIPTS / "check_chapter.py", "--book", EXAMPLE, "--all"], 1, "未过：有效字数")

    copy = SCRATCH / "示例书副本"
    shutil.copytree(EXAMPLE, copy)
    cp = [SCRIPTS / "chapter_state.py", "--book", copy]
    print("-- 在示例书的副本上：一章一确认是默认 --")
    run(cp + ["start", "3"], 2, "默认逐章串行")
    run(cp + ["lock", "2", "--confirm"], 2, "只有待审的章才能锁定")

    marked = list((EXAMPLE / "09_正式正文").glob("第*章_*.md"))
    marked += list((EXAMPLE / "10_章节摘要与场景索引").glob("第*章_*_摘要.md"))
    marked += [EXAMPLE / name for name in (
        "README.md", "12_近期续写交接包.md", "13_文风与审稿规范.md", "14_主笔接手摘要.md")]
    marked.append(ROOT / "templates" / "book" / "13_文风与审稿规范.md")
    unmarked = sorted(path.relative_to(ROOT).as_posix() for path in marked
                      if "示例，非正典" not in path.read_text(encoding="utf-8"))
    check("示例内容都标明「示例，非正典」（{} 份文件）".format(len(marked)),
          len(marked) == 8 and not unmarked)
    cfg = read_json(EXAMPLE / "book.json")
    note = str(cfg.get("note", ""))
    check("示例书的演示下限 150 写明不可用于正式书",
          cfg.get("min_chars") == 150 and "150" in note and "不可用于正式书" in note)


def go():
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    SCRATCH.mkdir()
    book = SCRATCH / "测试书"
    try:
        test_new_book(book)
        test_count_and_style()
        test_state(book)
        test_check(book)
        test_study(book)
        test_stdlib_only()
        test_example()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print("自检结束：{} / {} 项通过。".format(SCORE[0], SCORE[1]))
    return 0 if SCORE[0] == SCORE[1] else 1


if __name__ == "__main__":
    sys.exit(go())
