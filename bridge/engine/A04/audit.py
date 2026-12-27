"""Offline XLSX checks and a minimal numeric source editor."""

import argparse
import io
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import shutil
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent
LIMIT = 8 * 1024 * 1024
DEFAULT = "城市标准!C6=450:500"


def local(name):
    return name.rsplit("}", 1)[-1]


def pack(e, depth=0):
    if depth > 64:
        raise ValueError("XML 层级过深。")
    return [
        local(e.tag),
        {local(k): v for k, v in e.attrib.items()},
        e.text or "",
        [pack(child, depth + 1) for child in e],
    ]


def read(path):
    if path.suffix.lower() != ".xlsx" or path.stat().st_size > LIMIT:
        raise ValueError("请选择 8 MiB 以内的 .xlsx。")
    payload = path.read_bytes()
    model = {}
    with zipfile.ZipFile(io.BytesIO(payload)) as src:
        files = src.infolist()
        if len(files) > 512 or sum(x.file_size for x in files) > 2 * LIMIT:
            raise ValueError("文件展开后超过 16 MiB 或超过 512 项。")
        for entry in files:
            name = entry.filename
            if name in model or ".." in name.split("/") or entry.flag_bits & 1:
                raise ValueError("内部路径重复、异常或已加密。")
            model[name] = None
            if name.lower().endswith((".xml", ".rels")):
                raw = src.read(entry)
                if b"\0" in raw or re.search(rb"<!DOCTYPE|<!ENTITY", raw, re.I):
                    raise ValueError("不支持此 XML 编码或文档声明。")
                model[name] = pack(ET.fromstring(raw))
    return payload, model


def node(files, **options):
    try:
        p = subprocess.run(
            ["node", ROOT / "run.cjs"],
            input=json.dumps(dict(files=files, **options)),
            text=True,
            encoding="utf8",
            capture_output=True,
            timeout=20,
        )
    except FileNotFoundError:
        raise ValueError("缺少 Node.js。请使用 Node 22+ 或双击 index.html。") from None
    if p.returncode:
        raise ValueError(p.stderr.strip()[:250] or "核对失败，请检查文件大小。")
    return json.loads(p.stdout)


def updated(raw, cells):
    # Preserve prefixes, namespaces, chart parts, styles and all unrelated bytes.
    done = set()

    def rewrite(match):
        key = match["ref"].decode()
        if key not in cells:
            return match[0]
        done.add(key)
        body, count = re.subn(
            rb"(<(?:\w+:)?v>)[^<]*(</(?:\w+:)?v>)",
            lambda m: m[1] + str(cells[key]).encode() + m[2],
            match[0],
        )
        if count != 1:
            raise ValueError("缺少现有数字节点。请先在表格软件里重算并保存。")
        return body

    data = re.sub(
        rb'<(?:\w+:)?c\b(?=[^>]*\br="(?P<ref>[A-Z]+\d+)")[^>]*(?<!/)>'
        rb".*?</(?:\w+:)?c>",
        rewrite,
        raw,
        flags=re.S,
    )
    if done != set(cells):
        raise ValueError("不支持当前 XML 写法，未保存。")
    return data


def edit(src, out, changes):
    if out.suffix.lower() != ".xlsx":
        raise ValueError("副本扩展名须为 .xlsx。")
    raw, model = read(src)
    patch = node([model], edits=changes)
    result = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as orig, zipfile.ZipFile(result, "w") as copy:
        for item in orig.infolist():
            data = orig.read(item)
            if item.filename in patch:
                data = updated(data, patch[item.filename])
            copy.writestr(item, data)
    with out.open("xb") as dest:
        dest.write(result.getvalue())


def compare(src, dst, rule=DEFAULT, disabled=False, amounts=None):
    addr, num = rule.rsplit("=", 1)
    before, after = num.split(":")
    if amounts and any(not math.isfinite(x) or x < 0 for x in amounts):
        raise ValueError("试算金额须为非负数。")
    return node(
        [read(src)[1], read(dst)[1]],
        rule=[addr, before, after],
        options=dict(disabled=disabled, amounts=amounts),
    )


def wrap_report(text):
    columns = max(44, min(120, shutil.get_terminal_size((80, 24)).columns))
    result = []
    for line in text.splitlines():
        width = 0
        span = ""
        for c in line:
            if unicodedata.category(c) == "Cc":
                c = " "
            size = 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
            if width + size > columns:
                result.append(span)
                span, width = "  ", 2
            width += size
            span += c
        result.append(span)
    return "\n".join(result)


def main():
    parser = argparse.ArgumentParser(description="只改这一处 · 离线核对两份工作簿")
    modes = parser.add_subparsers(dest="action", required=True)
    a = modes.add_parser("edit", help="按 JSON 中的数值更改生成新副本")
    a.add_argument("source", type=Path)
    a.add_argument("output", type=Path)
    a.add_argument("--edits", required=True, type=Path)
    d = modes.add_parser("diff", help="核对原表和一份或多份修改表")
    d.add_argument("source", type=Path)
    d.add_argument("copies", nargs="+", type=Path)
    d.add_argument("--rule", default=DEFAULT, help=DEFAULT)
    d.add_argument(
        "--amount", action="append", type=float, help="按指定金额试算，可重复"
    )
    d.add_argument("--json", action="store_true")
    d.add_argument("--no-recalc", action="store_true", help="仅比较结构，重算状态未知")
    d.add_argument("--out", type=Path, help="另存到新文件，默认输出到终端")
    args = parser.parse_args()
    if args.action == "edit":
        edits = json.loads(args.edits.read_text(encoding="utf8"))
        if not isinstance(edits, list):
            raise ValueError("请提供 JSON 数组。")
        edit(args.source, args.output, edits)
        print("已生成副本，原表未写入。")
        return 0
    checks = [
        compare(args.source, file, args.rule, args.no_recalc, args.amount)
        for file in args.copies
    ]
    results = [x["data"] for x in checks]
    if args.json:
        data = json.dumps(
            results if len(results) > 1 else results[0], ensure_ascii=False, indent=2
        )
    else:
        data = "\n".join(
            ("第 " + str(i + 1) + " 份\n" if len(checks) > 1 else "") + x["text"]
            for i, x in enumerate(checks)
        )
    if args.out:
        with args.out.open("x", encoding="utf8") as file:
            file.write(data + "\n")
    else:
        print(data if args.json else wrap_report(data))
    outcomes = [r["outcome"] for r in results]
    return 1 if "fail" in outcomes else 3 if "unknown" in outcomes else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except FileExistsError:
        print("文件已存在，请换一个新文件名。", file=sys.stderr)
    except (
        OSError,
        zipfile.BadZipFile,
        ET.ParseError,
        subprocess.TimeoutExpired,
        RuntimeError,
    ):
        print("无法读取或保存文件。请检查路径、文件格式和写入权限。", file=sys.stderr)
    except ValueError as exc:
        print("未完成。请检查规则、文件与输入。", exc, file=sys.stderr)
    raise SystemExit(2)
