# 文件一览

仓库根目录下的主要文件。带「/」的是目录，表里的路径都可以点击。从 [README](README.md) 开始读。

| 路径 | 作用 |
|---|---|
| [README.md](README.md) | 从这里开始：这是什么、怎么运行、章节状态机、写后校验、真实运行记录 |
| [LICENSE](LICENSE) | MIT License |
| [NOTICE](NOTICE) | 致谢、上游版权声明的保留与摘录、关于本仓库的说明 |
| [FILE_LIST.md](FILE_LIST.md) | 本文件 |
| [.gitignore](.gitignore) | 忽略系统垃圾、缓存、自检临时目录、书稿目录 |

## [docs/](docs/README.md)　写作约定与流程

| 文件 | 作用 |
|---|---|
| [docs/README.md](docs/README.md) | 文档索引与阅读顺序 |
| [docs/01_写作约定.md](docs/01_写作约定.md) | 体系先于奇遇、只认落了地的、开篇跟人走、用主角的选择推进、信息层次底线 |
| [docs/02_正典与权威层级.md](docs/02_正典与权威层级.md) | 什么是正典、五级权威层级、一章一锁定、怎么改锁定章、决策日志 |
| [docs/03_章节状态机.md](docs/03_章节状态机.md) | 四个状态、状态图、合法与非法跳转、串行默认、命令一览、导入旧稿 |
| [docs/04_写前清单与写后校验.md](docs/04_写前清单与写后校验.md) | 写前十步（为什么原文必须最后读）、自动与人工校验、交付格式 |
| [docs/05_中断续写与交接包.md](docs/05_中断续写与交接包.md) | 恢复顺序、交接包字段与写法、换人接手 |
| [docs/06_账本维护与每章收尾.md](docs/06_账本维护与每章收尾.md) | 账本清单、每章必更范围、长篇幅下的维护习惯、伏笔状态流、信息层次 |
| [docs/07_脚本与书房使用说明.md](docs/07_脚本与书房使用说明.md) | 每个脚本的用法、退出码、常见情况 |
| [docs/开发自检.md](docs/开发自检.md) | 自检的命令、覆盖范围与结果，发布前做过的其他核对 |
| [docs/images/study-example.png](docs/images/study-example.png) | 只读书房的截图，画面是示例书（示例，非正典） |

## [templates/book/](templates/book/README.md)　书稿模板

`scripts/new_book.py` 复制的对象。每个文件都是空表或字段说明，带「示例，非正典」的短占位。

| 文件 | 作用 |
|---|---|
| [templates/book/README.md](templates/book/README.md) | 目录地图与三条使用规则 |
| [templates/book/book.json](templates/book/book.json) | 书目配置：字数下限、目录位置、账本清单 |
| [templates/book/00_全书创作总纲.md](templates/book/00_全书创作总纲.md) | 全书级规则、主角欲求、分卷规划 |
| [templates/book/01_作者决策与变更日志.md](templates/book/01_作者决策与变更日志.md) | 作者拍板的每一个决定 |
| [templates/book/02_世界观与地理.md](templates/book/02_世界观与地理.md) | 世界、地理（含路程时长）、制度、势力、术语 |
| [templates/book/03_力量体系与战力账本.md](templates/book/03_力量体系与战力账本.md) | 境界、破境条件、代价、战力、伤势约束 |
| [templates/book/04_人物档案与关系.md](templates/book/04_人物档案与关系.md) | 人物卡：性格、欲求、秘密、谁知道什么、说话风格、当前处境、上一次出场 |
| [templates/book/05_时间线.md](templates/book/05_时间线.md) | 故事内时间，已落地与未落地分开；数字事实登记 |
| [templates/book/06_伏笔账本.md](templates/book/06_伏笔账本.md) | planned → planted → developed → paid / retired |
| [templates/book/07_读者已知与角色知识.md](templates/book/07_读者已知与角色知识.md) | 读者已知、各角色知识与误信、信息差清单 |
| [templates/book/08_分卷和小篇细纲/](templates/book/08_分卷和小篇细纲/README.md) | 规划目录：卷细纲模板、小篇细纲模板；全部默认未落地 |
| [templates/book/09_正式正文/](templates/book/09_正式正文/README.md) | 正文目录约定与文件名规则；不放完整正文 |
| [templates/book/10_章节摘要与场景索引/](templates/book/10_章节摘要与场景索引/README.md) | 摘要目录约定与摘要模板 |
| [templates/book/11_物品经济伤病状态.md](templates/book/11_物品经济伤病状态.md) | 物品、经济、伤病、其他持续状态 |
| [templates/book/12_近期续写交接包.md](templates/book/12_近期续写交接包.md) | 下一章目标、约束、出场人物、时间地点、伤病物件、信息层次、钩子、中断位置 |
| [templates/book/13_文风与审稿规范.md](templates/book/13_文风与审稿规范.md) | 文风要点、文风范例、禁忌词表说明、审稿清单 |
| [templates/book/14_主笔接手摘要.md](templates/book/14_主笔接手摘要.md) | 给新主笔的一页纸 |
| [templates/book/15_续写工作流.md](templates/book/15_续写工作流.md) | 写一章的固定顺序（第 0 步到第 7 步） |

## [scripts/](scripts/)　脚本（只用 Python 标准库）

| 文件 | 作用 |
|---|---|
| [scripts/new_book.py](scripts/new_book.py) | 从模板新建一部书的目录 |
| [scripts/chapter_state.py](scripts/chapter_state.py) | 章节状态机：登记、推进、显式锁定、拒绝非法跳转、与正文目录对账 |
| [scripts/count_words.py](scripts/count_words.py) | 有效字数与汉字数，检查下限，支持 `--json` |
| [scripts/style_check.py](scripts/style_check.py) | 按可配置词表扫描文风禁忌词，报告命中行 |
| [scripts/check_chapter.py](scripts/check_chapter.py) | 一章写完后的总检查，并打印人工核对清单 |
| [scripts/study_server.py](scripts/study_server.py) | 本地只读书房的服务端 |
| [scripts/booklib.py](scripts/booklib.py) | 以上脚本共用的读写函数 |
| [scripts/selftest.py](scripts/selftest.py) | 自检 |

## 其他

| 路径 | 作用 |
|---|---|
| [config/style-forbidden.example.txt](config/style-forbidden.example.txt) | 示例禁忌词表：套话、说明书腔、同义复述 |
| [examples/README.md](examples/README.md) | 示例书是什么、可以试哪些命令、演示用下限的说明 |
| [examples/暮港秤星/](examples/暮港秤星/README.md) | 示例书（示例，非正典）：第 1 章已锁定、第 2 章写到一半、第 3 章待写 |
| [study/README.md](study/README.md) | 书房的边界与启动方式 |
| [study/index.html](study/index.html)、[study/app.js](study/app.js)、[study/style.css](study/style.css) | 书房页面；只读，不外连 |
