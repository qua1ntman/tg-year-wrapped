"""Cross-language tests verifying client-side JS streaming filter and ZIP builder via Node.js."""

from __future__ import annotations

import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.sources.telegram_export import inspect_export_metadata, iter_telegram_export

_JS_MODULE = Path(__file__).resolve().parent.parent / "src" / "tg_wrapped" / "webapp" / "static" / "export_processor.js"


def _run_node_processor(input_json_path: Path, output_zip_path: Path, target_year: int | None) -> dict:
    script = f"""
const fs = require("fs");
const proc = require({json.dumps(str(_JS_MODULE))});

(async () => {{
  const buf = fs.readFileSync({json.dumps(str(input_json_path))});
  // Feed in tiny 64-byte chunks to stress-test UTF-8 Cyrillic & JSON token boundary splitting
  const chunks = [];
  for (let i = 0; i < buf.length; i += 64) {{
    chunks.push(buf.subarray(i, i + 64));
  }}
  const {{ filteredJson, stats }} = await proc.filterTelegramExportStream(
    chunks,
    {{
      targetYear: {json.dumps(target_year)},
      excludeChannelsBots: true,
      slimMode: true,
      totalBytes: buf.length,
    }}
  );
  const jsonBytes = new TextEncoder().encode(filteredJson);
  const {{ zipBytes, method }} = await proc.buildZipArchive("result.json", jsonBytes);
  fs.writeFileSync({json.dumps(str(output_zip_path))}, Buffer.from(zipBytes));
  console.log(JSON.stringify({{ stats, method }}));
}})().catch((err) => {{
  console.error(err);
  process.exit(1);
}});
"""
    completed = subprocess.run(
        ["node", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(completed.stdout.strip())


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for JS processor tests")
def test_js_streaming_filter_and_zip_roundtrip_full_export(tmp_path: Path) -> None:
    raw_export = {
        "about": "Telegram Desktop export with extra metadata",
        "personal_information": {
            "user_id": 1001,
            "first_name": "Иван",
            "last_name": "Иванов",
        },
        "chats": {
            "about": "List of chats",
            "list": [
                {
                    "name": "Катя \"Про\" {тест}",
                    "type": "personal_chat",
                    "id": 2002,
                    "messages": [
                        {
                            "id": 1,
                            "type": "message",
                            "date": "2024-05-01T10:00:00",
                            "from": "Иван Иванов",
                            "from_id": "user1001",
                            "text": "Старое сообщение за 2024 год",
                        },
                        {
                            "id": 2,
                            "type": "message",
                            "date": "2025-09-12T18:30:00",
                            "from": "Катя",
                            "from_id": "user2002",
                            "text": "Сообщение за 2025 год",
                        },
                        {
                            "id": 3,
                            "type": "message",
                            "date": "2026-03-14T21:15:00",
                            "from": "Иван Иванов",
                            "from_id": "user1001",
                            "text": "Проверка \"кавычек\" и скобок {a: 1, b: [2, 3]} с кофе!",
                            "width": 1920,
                            "height": 1080,
                            "thumbnail": "heavy_unused_field",
                        },
                        {
                            "id": 4,
                            "type": "message",
                            "date": "2026-03-14T21:17:00",
                            "from": "Катя",
                            "from_id": "user2002",
                            "media_type": "voice_message",
                            "duration_seconds": 55,
                            "text": ["Слушай ", {"type": "text_link", "text": "ссылку", "href": "https://habr.com/ru/1/"}],
                            "reactions": [{"emoji": "🔥", "count": 2}],
                        },
                    ],
                },
                {
                    "name": "Новостной канал",
                    "type": "public_channel",
                    "id": 3003,
                    "messages": [
                        {
                            "id": 10,
                            "type": "message",
                            "date": "2026-04-01T12:00:00",
                            "from": "Новостной канал",
                            "from_id": "channel3003",
                            "text": "Пост из канала — должен быть исключён",
                        }
                    ],
                },
                {
                    "name": None,
                    "type": "personal_chat",
                    "id": 4004,
                    "messages": [
                        {
                            "id": 20,
                            "type": "message",
                            "date": "2024-01-01T00:00:00",
                            "from": None,
                            "from_id": "user4004",
                            "text": "Только старый год — чат не должен попасть",
                        }
                    ],
                },
            ],
        },
        "contacts": {"list": [{"first_name": "Should be skipped"}]},
    }

    in_json = tmp_path / "result.json"
    out_zip = tmp_path / "filtered_2026.zip"
    in_json.write_text(json.dumps(raw_export, ensure_ascii=False, indent=2), encoding="utf-8")

    js_res = _run_node_processor(in_json, out_zip, target_year=2026)
    stats = js_res["stats"]
    assert stats["isFullExport"] is True
    assert stats["chatsKept"] == 1
    assert stats["messagesKept"] == 2
    assert stats["yearCounts"]["2024"] == 2
    assert stats["yearCounts"]["2025"] == 1
    assert stats["yearCounts"]["2026"] == 2

    # Verify ZIP integrity in Python
    with zipfile.ZipFile(out_zip, "r") as zf:
        assert zf.testzip() is None
        assert zf.namelist() == ["result.json"]
        parsed_inner = json.loads(zf.read("result.json").decode("utf-8"))
        # Slim mode stripped heavy unused keys
        first_msg = parsed_inner["chats"]["list"][0]["messages"][0]
        assert "thumbnail" not in first_msg
        assert "width" not in first_msg

    # Verify full Python pipeline compatibility
    preview = inspect_export_metadata(out_zip)
    assert preview.is_full_export is True
    assert preview.owner_id == "user1001"
    assert preview.owner_name == "Иван Иванов"

    report_res = analyze_stream(iter_telegram_export(out_zip))
    assert list(report_res.reports.keys()) == [2026]
    r26 = report_res.reports[2026]
    assert r26.my_messages == 1
    assert r26.incoming_messages == 1
    assert r26.channel_messages_skipped == 0
    assert r26.top_chat_by_me is not None
    assert r26.top_chat_by_me.title == 'Катя "Про" {тест}'


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for JS processor tests")
def test_js_streaming_filter_single_chat_and_candidates(tmp_path: Path) -> None:
    single_export = {
        "name": "Дима",
        "type": "personal_chat",
        "id": 999,
        "messages": [
            {"id": 1, "type": "message", "date": "2025-11-01T12:00:00", "from": "Дима", "from_id": "user999", "text": "старое"},
            {"id": 2, "type": "message", "date": "2026-02-01T12:00:00", "from": "Дима", "from_id": "user999", "text": "привет"},
            {"id": 3, "type": "message", "date": "2026-02-01T12:01:00", "from": "Оля", "from_id": "user555", "text": "привет, как дела?"},
            {"id": 4, "type": "message", "date": "2026-02-01T12:02:00", "from": "Оля", "from_id": "user555", "text": "погнали в кино"},
        ],
    }

    in_json = tmp_path / "single.json"
    out_zip = tmp_path / "single_2026.zip"
    in_json.write_text(json.dumps(single_export, ensure_ascii=False), encoding="utf-8")

    js_res = _run_node_processor(in_json, out_zip, target_year=2026)
    stats = js_res["stats"]
    assert stats["isFullExport"] is False
    assert stats["messagesKept"] == 3
    assert stats["candidateSenders"][0]["id"] == "user555"
    assert stats["candidateSenders"][0]["count"] == 2

    with zipfile.ZipFile(out_zip, "r") as zf:
        assert zf.testzip() is None
    preview = inspect_export_metadata(out_zip)
    assert preview.is_full_export is False
    assert preview.chat_title == "Дима"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for app.js DOM test")
def test_app_js_select_and_analyze_json_no_runtime_errors(tmp_path: Path) -> None:
    """Execute real app.js + export_processor.js + analytics_engine.js in a minimal DOM mock."""
    static_dir = _JS_MODULE.parent
    sample_export = {
        "personal_information": {"user_id": 1001, "first_name": "Алексей"},
        "chats": {
            "list": [
                {
                    "name": "Маша",
                    "type": "personal_chat",
                    "id": 2002,
                    "messages": [
                        {
                            "id": 1,
                            "type": "message",
                            "date": "2026-05-10T20:15:00",
                            "from": "Алексей",
                            "from_id": "user1001",
                            "text": "Привет! Погнали на кофе сегодня",
                        },
                        {
                            "id": 2,
                            "type": "message",
                            "date": "2026-05-10T20:16:00",
                            "from": "Маша",
                            "from_id": "user2002",
                            "text": "Давай, кофе звучит отлично!",
                        },
                    ],
                }
            ]
        },
    }
    sample_json = json.dumps(sample_export, ensure_ascii=False)
    sample_path = tmp_path / "result.json"
    sample_path.write_text(sample_json, encoding="utf-8")

    runner_js = f"""
const fs = require("fs");
const vm = require("vm");

function makeClassList(initial) {{
  const set = new Set(initial || []);
  return {{
    add: (...c) => c.forEach((x) => set.add(x)),
    remove: (...c) => c.forEach((x) => set.delete(x)),
    contains: (x) => set.has(x),
  }};
}}

function makeEl(id, hidden) {{
  const listeners = new Map();
  return {{
    id,
    textContent: "",
    innerHTML: "",
    value: "",
    disabled: false,
    dataset: {{}},
    files: [],
    options: [],
    style: {{}},
    classList: makeClassList(hidden ? ["hidden"] : []),
    addEventListener(type, fn) {{
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    }},
    async dispatch(type, ev) {{
      const list = listeners.get(type) || [];
      for (const fn of list) await fn(ev || {{ preventDefault() {{}} }});
    }},
    appendChild(child) {{
      if (id === "yearSelect" || id === "activeYearSelect" || id === "ownerSelect") {{
        this.options.push(child);
      }}
      return child;
    }},
    insertBefore(child) {{ return child; }},
    click() {{ return this.dispatch("click"); }},
  }};
}}

const els = new Map();
const hiddenIds = new Set([
  "progressWrap", "errorBox", "ownerCard", "resultsSection",
  "activeYearSelect", "emptyYearBox", "sendReportBtn", "closeAppBtn",
  "successBox", "openBrowserBtn", "openBrowserTopBtn", "panel-cards", "panel-chats"
]);
function getEl(id) {{
  if (!els.has(id)) els.set(id, makeEl(id, hiddenIds.has(id)));
  return els.get(id);
}}

// Seed yearSelect default option
const ys = getEl("yearSelect");
ys.value = "2026";
ys.options = [{{ value: "2026" }}, {{ value: "2025" }}, {{ value: "" }}];

const winListeners = new Map();
const runtimeErrors = [];
const sandbox = {{
  console,
  setTimeout,
  clearTimeout,
  URL,
  URLSearchParams,
  TextDecoder,
  TextEncoder,
  Uint8Array,
  DataView,
  Blob,
  Headers,
  fetch: async () => ({{ ok: false, status: 404, text: async () => "" }}),
  window: null,
  document: {{
    getElementById: getEl,
    querySelectorAll: () => [],
    createElement: (tag) => makeEl(tag, false),
    body: {{ appendChild() {{}} }},
  }},
}};
sandbox.window = sandbox;
sandbox.window.location = {{ hostname: "qua1ntman.github.io", search: "", href: "https://qua1ntman.github.io/tg-year-wrapped/" }};
sandbox.window.Telegram = {{ WebApp: {{ initData: "user=%7B%22id%22%3A1001%7D", initDataUnsafe: {{ user: {{ id: 1001 }} }}, ready() {{}}, expand() {{}}, openLink() {{}}, close() {{}} }} }};
sandbox.window.TG_WRAPPED_CONFIG = {{ apiBaseUrl: "", defaultYear: 2026 }};
sandbox.window.addEventListener = (t, fn) => {{
  if (!winListeners.has(t)) winListeners.set(t, []);
  winListeners.get(t).push(fn);
}};

// Load real browser scripts in exact index.html order
for (const fname of ["export_processor.js", "analytics_engine.js", "canvas_cards.js", "app.js"]) {{
  const code = fs.readFileSync({json.dumps(str(static_dir))} + "/" + fname, "utf8");
  vm.runInNewContext(code, sandbox, {{ filename: fname }});
}}

(async () => {{
  const rawBuf = fs.readFileSync({json.dumps(str(sample_path))});
  const blob = new Blob([rawBuf], {{ type: "application/json" }});
  const fakeFile = {{
    name: "result.json",
    size: rawBuf.byteLength,
    slice: (a, b) => blob.slice(a, b),
    stream: () => blob.stream(),
  }};

  const fi = getEl("fileInput");
  fi.files = [fakeFile];
  await fi.dispatch("change");

  const hint = getEl("dropHint").textContent;
  const analyzeBtn = getEl("analyzeBtn");
  const errText = getEl("errorBox").textContent;
  if (errText) runtimeErrors.push(errText);
  if (analyzeBtn.disabled) throw new Error("analyzeBtn stayed disabled! err=" + errText);
  if (!hint.includes("Б")) throw new Error("dropHint missing formatted size: " + hint);

  await analyzeBtn.dispatch("click");
  // Wait a tick for async slice().arrayBuffer() + setTimeout(0)
  await new Promise((r) => setTimeout(r, 80));

  const resHidden = getEl("resultsSection").classList.contains("hidden");
  const slideHtml = getEl("slideContent").innerHTML;
  const errAfter = getEl("errorBox").textContent;
  if (errAfter) runtimeErrors.push(errAfter);
  if (resHidden) throw new Error("resultsSection stayed hidden! err=" + errAfter);
  if (!slideHtml.includes("2026")) throw new Error("slideContent missing year 2026: " + slideHtml);

  console.log(JSON.stringify({{ ok: true, hint, errors: runtimeErrors, resTitle: getEl("resTitle").textContent }}));
}})().catch((err) => {{
  console.error(err);
  process.exit(1);
}});
"""
    completed = subprocess.run(
        ["node", "-e", runner_js],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    out = json.loads(completed.stdout.strip())
    assert out["ok"] is True
    assert out["errors"] == []
    assert "2026" in out["resTitle"]
