# examples：示例书《暮港秤星》

> **示例，非正典。** 这里的全部内容都是虚构占位，只用来说明「一部书写到一半时长什么样」。它不是任何正式作品，也没有要往下写成一个故事的意思。

## 这是什么

一部用 `scripts/new_book.py` 从模板生成、然后填了几处的示例书。它故意停在一个「不太整齐」的状态，方便你看脚本在各种情况下怎么表现：

| 章 | 状态 | 正文 | 用来说明 |
|---|---|---|---|
| 第 1 章 秤星初亮 | 已锁定 | 一段不到 200 字的文风片段 | 达到下限、校验通过、作者确认后锁定 |
| 第 2 章 潮衡未定 | 写作中 | 只写了第一段，低于下限 | 中断续写：状态保持写作中，校验报字数不足 |
| 第 3 章 港刻 | 待写 | 没有文件 | 已登记、还没动笔 |

这本书把字数下限调到了 150，是为了让一段不到 200 字的片段能达标。正式的书请不要这么做。

## 可以试的命令

在仓库根目录运行：

    python3 scripts/chapter_state.py --book examples/暮港秤星 list
    python3 scripts/count_words.py --book examples/暮港秤星 --all
    python3 scripts/style_check.py --book examples/暮港秤星 --all
    python3 scripts/check_chapter.py --book examples/暮港秤星 --all
    python3 scripts/study_server.py --book examples/暮港秤星

预期结果：

- `list`：1 章已锁定、1 章写作中、1 章待写，并提示「写作中：第 2 章，读交接包接着写」。
- `count_words.py --all`：第 1 章 191 字达标，第 2 章 88 字不达标，退出码 1。
- `style_check.py --all`：命中 0 处，退出码 0。
- `check_chapter.py --all`：第 2 章字数不足、第 3 章没有正文，退出码 1。

想在它身上练状态流转，先复制一份再动手，别把示例改乱了：

    cp -r examples/暮港秤星 books/练习书
    python3 scripts/chapter_state.py --book books/练习书 start 2

## 示例设定（全是占位）

- 书名：《暮港秤星》
- 主角：林衡，暮港活秤铺学徒
- 相关名：港务司、秤行、潮灯社
- 力量意象：秤星 / 潮衡 / 港刻
- 其余人物：秦六两（师父）、阿棠（潮灯社灯手）

## 文件

除 `README.md` 外，这个目录的结构与 `templates/book/` 完全一致。被填过的文件：

- `book.json`、`chapter-state.json`
- `09_正式正文/` 里的两段片段
- `10_章节摘要与场景索引/第001章_秤星初亮_摘要.md`
- `12_近期续写交接包.md`、`14_主笔接手摘要.md`
- `04`、`05`、`06`、`07`、`11` 里的几行账
