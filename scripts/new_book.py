#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 templates/book 复制出一部新书的骨架。

    python3 scripts/new_book.py books/我的书 --title "我的书" --author "笔名"
    python3 scripts/new_book.py books/我的书 --title "我的书" --min-chars 3000 --chapter-pad 4

会做这些事：
  1. 复制 templates/book/ 到目标目录（目标已存在且非空时拒绝，免得盖掉旧稿）；
  2. 写好 book.json（书名、笔名、字数下限、章号位数）；
  3. 把仓库的示例禁忌词表复制成 书目录/config/style-forbidden.txt；
  4. 生成空的 chapter-state.json；
  5. 把模板里的（书名）（笔名）占位替换成真实值。

退出码：0 成功；2 目标目录非空或参数有误。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from booklib import DEFAULT_FORBIDDEN, TEMPLATE_DIR  # noqa: E402


def run(argv=None):
    parser = argparse.ArgumentParser(description="从模板新建一部书的目录骨架。")
    parser.add_argument("dest", help="新书目录，例如 books/我的书")
    parser.add_argument("--title", required=True, help="书名")
    parser.add_argument("--author", default="（笔名）", help="笔名")
    parser.add_argument("--min-chars", type=int, default=2000, help="每章有效字数下限，默认 2000")
    parser.add_argument("--chapter-pad", type=int, default=3,
                        help="章号位数，默认 3；打算写超过 999 章就填 4")
    parser.add_argument("--template", default=str(TEMPLATE_DIR), help="模板目录，一般不用改")
    args = parser.parse_args(argv)

    dest = Path(args.dest)
    if not dest.is_absolute():
        dest = Path.cwd() / dest
    if dest.exists() and not dest.is_dir():
        print("错误：{} 已经存在，而且不是目录。".format(dest), file=sys.stderr)
        return 2
    if dest.is_dir() and any(dest.iterdir()):
        print("错误：{} 不是空目录。为了不盖掉已有书稿，这里拒绝写入。".format(dest), file=sys.stderr)
        print("如果要把这个目录纳入管理：放一份 book.json，再运行 chapter_state.py sync --apply。", file=sys.stderr)
        return 2
    template = Path(args.template)
    if not template.is_dir():
        print("错误：找不到模板目录 {}。".format(template), file=sys.stderr)
        return 2

    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(template, dest, dirs_exist_ok=True)

    cfg_path = dest / "book.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    cfg.update({
        "title": args.title,
        "author": args.author,
        "min_chars": args.min_chars,
        "chapter_pad": args.chapter_pad,
    })
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    (dest / "config").mkdir(exist_ok=True)
    if DEFAULT_FORBIDDEN.is_file():
        shutil.copyfile(DEFAULT_FORBIDDEN, dest / "config" / "style-forbidden.txt")

    state_path = dest / cfg.get("state_file", "chapter-state.json")
    state_path.write_text(json.dumps({"schema": 1, "chapters": []}, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")

    for md in dest.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        text = text.replace("（书名）", args.title).replace("（笔名）", args.author)
        md.write_text(text, encoding="utf-8")

    print("新书目录已建好：{}".format(dest))
    print("  书名《{}》  每章下限 {} 有效字数  章号 {} 位".format(args.title, args.min_chars, args.chapter_pad))
    print()
    print("接下来：")
    print("  1. 先填 00_全书创作总纲.md、02、03、04、13（规则、世界、力量、人物、文风）")
    print("  2. 写第一卷细纲，放进 08_分卷和小篇细纲/，请作者批准")
    print("  3. 登记第一章：python3 scripts/chapter_state.py --book {} add 1 --title 标题".format(args.dest))
    print("  4. 开始写：    python3 scripts/chapter_state.py --book {} start 1".format(args.dest))
    return 0


if __name__ == "__main__":
    sys.exit(run())
