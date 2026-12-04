/* 书房面板：只读渲染。数据来自 /api/book，每次刷新都由服务端重新读盘。 */
(function () {
  "use strict";

  var REFRESH_MS = 30000;
  var SHOW_LATEST = 60;
  var LABELS = { pending: "待写", in_progress: "写作中", pending_review: "待审", locked: "已锁定" };
  var ORDER = ["in_progress", "pending_review", "locked", "pending"];
  var timer = null;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) {
      node.className = cls;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  function byId(id) {
    return document.getElementById(id);
  }

  function fetchBook() {
    return fetch("/api/book", { cache: "no-store" }).then(function (response) {
      if (!response.ok) {
        throw new Error("读取书目录出错（HTTP " + response.status + "）");
      }
      return response.json();
    });
  }

  function nextStep(data) {
    var writing = [];
    var reviewing = [];
    data.chapters.forEach(function (chapter) {
      if (chapter.status === "in_progress") {
        writing.push(chapter.number);
      }
      if (chapter.status === "pending_review") {
        reviewing.push(chapter.number);
      }
    });
    if (writing.length) {
      return "第 " + writing.join("、") + " 章写作中：读交接包和本章已写片段，接着写；写完跑 check_chapter.py，再 submit。";
    }
    if (reviewing.length) {
      return "第 " + reviewing.join("、") + " 章待审：等作者确认；确认后由作者执行 lock。确认之前不要开下一章。";
    }
    var pending = data.chapters.filter(function (chapter) {
      return chapter.status === "pending";
    });
    if (pending.length) {
      return "第 " + pending[0].number + " 章待写：填好细纲和交接包，再 start。";
    }
    if (data.chapters.length) {
      var last = data.chapters[data.chapters.length - 1].number;
      return "最后一章（第 " + last + " 章）已锁定。下一步：add " + (last + 1) + " 登记新章。";
    }
    return "还没有登记任何章节。";
  }

  function renderCards(data) {
    var box = byId("status-cards");
    box.textContent = "";
    ORDER.forEach(function (status) {
      var card = el("div", "card st-" + status);
      card.appendChild(el("div", "num", data.tally[status] || 0));
      card.appendChild(el("div", "lbl", LABELS[status]));
      box.appendChild(card);
    });
    var card = el("div", "card total");
    card.appendChild(el("div", "num", data.total));
    card.appendChild(el("div", "lbl", "已登记章节"));
    box.appendChild(card);
  }

  function renderHandoff(data) {
    var list = byId("handoff-list");
    list.textContent = "";
    var meta = byId("handoff-meta");
    if (!data.handoff.exists) {
      meta.textContent = "（找不到交接包文件）";
      list.appendChild(el("li", "muted", "书目录里没有 " + data.handoff.file));
      return;
    }
    meta.textContent = data.handoff.updated_at ? "更新于 " + data.handoff.updated_at : "";
    if (!data.handoff.headings.length) {
      list.appendChild(el("li", "muted", "交接包里还没有任何标题。"));
      return;
    }
    data.handoff.headings.forEach(function (heading) {
      var item = el("li", "lv" + Math.min(heading[0], 3));
      item.textContent = heading[1];
      list.appendChild(item);
    });
  }

  function renderLedgers(data) {
    var body = byId("ledger-body");
    body.textContent = "";
    var missing = 0;
    data.ledgers.forEach(function (ledger) {
      var row = el("li");
      row.appendChild(el("span", "", ledger.file));
      row.appendChild(el("span", ledger.exists ? "ok" : "bad", ledger.exists ? "在" : "缺"));
      if (!ledger.exists) {
        missing += 1;
      }
      body.appendChild(row);
    });
    var notice = byId("notice");
    if (missing) {
      notice.textContent = "有 " + missing + " 份账本文件不在书目录里，跑一下 check_chapter.py 看具体是哪几份。";
      notice.hidden = false;
    } else {
      notice.hidden = true;
    }
  }

  function renderChapters(data) {
    var body = byId("chapter-body");
    body.textContent = "";
    var rows = [];
    var length = data.chapters.length;
    data.chapters.forEach(function (chapter, index) {
      var unlocked = chapter.status !== "locked";
      if (unlocked || index >= length - SHOW_LATEST) {
        rows.push(chapter);
      }
    });
    byId("chapter-meta").textContent = "下限 " + data.min_chars + " 有效字数 · 共 " + length + " 章，此处显示 " + rows.length + " 章";
    rows.forEach(function (chapter) {
      var row = document.createElement("tr");
      row.className = "st-" + chapter.status;
      row.appendChild(el("td", "num", chapter.number));
      row.appendChild(el("td", "st", LABELS[chapter.status] || chapter.status));
      row.appendChild(el("td", "", chapter.title || "（未命名）"));
      row.appendChild(el("td", "num" + (chapter.enough ? "" : " low"), chapter.file_exists ? chapter.chars : "—"));
      row.appendChild(el("td", chapter.summary ? "ok" : "bad", chapter.summary ? "有" : "缺"));
      var checkText = chapter.checks_ok === true ? "通过" : (chapter.checks_ok === false ? "未过" : "—");
      row.appendChild(el("td", chapter.checks_ok === false ? "bad" : "", checkText));
      row.appendChild(el("td", "lastline", chapter.last_line || ""));
      body.appendChild(row);
    });
    if (!rows.length) {
      var row = document.createElement("tr");
      var cell = el("td", "muted", "还没有登记任何章节。");
      cell.colSpan = 7;
      row.appendChild(cell);
      body.appendChild(row);
    }
    var orphans = byId("orphans");
    if (data.orphans.length) {
      orphans.textContent = "正文目录里有文件但没有登记：" + data.orphans.join("、") + "。运行 chapter_state.py sync 查看并登记。";
      orphans.hidden = false;
    } else {
      orphans.hidden = true;
    }
  }

  function render(data) {
    byId("book-title").textContent = "《" + data.book + "》书房";
    renderCards(data);
    byId("next-step").textContent = nextStep(data);
    renderHandoff(data);
    renderLedgers(data);
    renderChapters(data);
  }

  function refresh() {
    fetchBook().then(function (data) {
      render(data);
    }).catch(function (error) {
      var notice = byId("notice");
      notice.textContent = error.message + "。确认服务还在运行，并且 --book 指向一个带 book.json 的书目录。";
      notice.hidden = false;
    });
  }

  function schedule() {
    if (timer) {
      window.clearInterval(timer);
      timer = null;
    }
    if (byId("auto-refresh").checked) {
      timer = window.setInterval(refresh, REFRESH_MS);
    }
  }

  byId("refresh").addEventListener("click", refresh);
  byId("auto-refresh").addEventListener("change", schedule);
  refresh();
  schedule();
})();
