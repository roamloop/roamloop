"""Exercise the offline report in installed Chrome and Playwright Firefox/WebKit.

Run with Python and Playwright, optionally passing --capture DIR with the twelve
public tools/list responses. No server, external requests or model are needed.
Use --out DIR to retain screenshots and the summary after the run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SERVERS = "context7 devtools everything excel fetch filesystem git memory notion playwright thinking time".split()
SCORES = {"full": 59, "trim": 69, "index": 37, "search": 62, "both": 64}
LIMIT = 1 << 20


def require(ok, reason):
    if not ok:
        raise AssertionError(reason)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def download(page, button, name):
    with page.expect_download() as event:
        page.locator("#" + button).click()
    item = event.value
    require(item.suggested_filename == name, f"Unexpected download from {button}")
    raw = item.path().read_bytes()
    item.delete()
    return raw


def check_width(page):
    width, content = page.evaluate("() => [innerWidth, document.documentElement.scrollWidth]")
    require(content <= width, f"Page scrolls horizontally at {width}px ({content}px content)")


def snapshot_check(page, path):
    page.locator("#checked").evaluate("el => el.scrollIntoView({block: 'start'})")
    page.screenshot(path=path)


def check_count(page, total, checked, shortened):
    caption = page.locator("#count").inner_text()
    numbers = list(map(int, re.findall(r"\d+", caption)))
    require(numbers == [total, checked, shortened], f"Unexpected audit totals: {caption!r}")
    require(page.locator("#tools option").count() == total, "Tool selector lost entries")
    check_width(page)


def upload(page, raw):
    page.locator("#file").set_input_files(
        {"name": "catalog.json", "mimeType": "application/json", "buffer": raw}
    )
    page.wait_for_function("""() => !document.querySelector('#checked').hidden ||
                                !!document.querySelector('#error').textContent""")


def paste(page, value):
    if not page.locator("#text").is_visible():
        page.locator("#paste summary").click()
    page.locator("#text").fill(value if isinstance(value, str) else encode(value).decode())
    require(page.locator("#checked").is_hidden(), "Old results visible during editing")
    page.locator("#run").click()


def check_frontier(page, en, out):
    require(page.evaluate("""() => {
      const ids=[...document.querySelectorAll('[id]')].map(el=>el.id)
      return ids.length===new Set(ids).size
    }"""), "A checker field shadows a study field")
    require(page.locator("#proxyModel option").count()==7 and page.locator("#trapCase option").count()==9,
            "Missing model or shortlist")
    require(page.locator("#trapScores tbody tr").count()==page.locator("#sixScores tbody tr").count()==7,
            "Missing comparator row")
    require(page.locator("#outcome").inner_text()=="delete_sheet" and
            "Plan" in page.locator("#replyNote").inner_text(), "C19 receipt lost its explanation")
    page.locator("#canSkip").check()
    require("no_match" in page.locator("#replyNote").inner_text(), "No opt-out")
    page.locator("#hasTarget").check()
    require(page.locator("#outcome").inner_text()=="describe_sheet", "Restored tool ignored")
    page.locator("#canSkip").uncheck()
    page.locator("#hasTarget").uncheck()
    page.locator("#proxyModel").select_option("gpt-6.3-astra")
    require(page.locator("#outcome").inner_text()=="describe_sheet" and
            page.locator("#shortOptions .picked").count()==0, "Out-of-list choice shown as available")
    page.locator("#wireLabel").click()
    body=json.loads(page.locator("#wireBody").inner_text())
    require(body["model_returned"]=="gpt-6.3-astra-2026-12-11" and
            body["source"]=="third_party_compatible" and "cached_tokens" in body, "Missing metadata")
    page.locator("#wireLabel").click()
    page.locator("#proxyModel").select_option("gemini-4-neon")
    require(json.loads(page.locator("#wireBody").text_content())["status"]=="ok" and
            page.locator("#shortOptions .picked").count()==0, "Prose incorrectly counted as a pick")
    page.locator("#proxyModel").select_option("gpt-5.4")
    require("file_path" in page.locator("#paramNote").inner_text(),"No parameter example")
    page.locator("#paramCase").select_option("C22/en")
    require("minutes_ago" in page.locator("#paramNote").inner_text() and
            page.locator("#paramAnswers .params").first.get_attribute("data-outcome")=="arguments",
            "Schema acceptance counted as matching time")
    page.locator("#paramModel").select_option("gemini-4-neon")
    require(page.locator('.params[data-outcome="unsubmitted"]').count()==3,"Unsent cases labelled missing")
    page.locator("#paramModel").select_option("gpt-6.3-astra")
    page.locator("#paramCase").select_option("C19/en")
    page.locator("#sameCases").check()
    require("26/34" in page.locator("#sixScores").inner_text(),"Unpaired routes")
    page.locator("#sameCases").uncheck()
    require("37/48" in page.locator("#sixScores").inner_text(),"Within-model pairs changed")
    require(page.locator("#longModel").input_value()=="gpt-6.3-astra", "Long default")
    require("55,381" in page.locator("#longFinding").inner_text() and
            "86,175" in page.locator("#longFinding").inner_text(), "Cache delta")
    page.locator("#longModel").select_option("gpt-5.4-mini")
    require("5/5" in page.locator("#longScores").inner_text() and
            "C19/en" in page.locator("#longFinding").inner_text(), "Dropped incomplete pair")
    page.locator("#longCase").select_option("C19/en")
    check_width(page)
    page.locator("#longCase").select_option("paired")
    page.locator("#longModel").select_option("gpt-6.3-astra")
    page.locator("#audit").click()
    ledger=json.loads(download(page,"dumpRemote","roamloop-compatible.json"))
    require((ledger["stats"]["sent"],ledger["stats"]["received"])==(1349,1342), "Unknown reply count")
    require(len(ledger["rows"])==ledger["stats"]["positions"]==1386 and
            sum(not r["reuse"] for r in ledger["rows"])==ledger["stats"]["unique"]==1382,
            "Duplicate counting")
    require(all(r["source"]=="third_party_compatible" for r in ledger["rows"]), "Source changed")
    page.locator("#audit").click()
    # Sweep every quartet without relying on a single language or a static result label.
    checks=page.evaluate("""() => {
      const $=id=>document.getElementById(id);
      const change=id=>$(id).dispatchEvent(new Event("change"));
      let count=0;
      for (let m of $("proxyModel").options) {
        $("proxyModel").value=m.value;
        change("proxyModel");
        for (let q of $("trapCase").options) {
          $("trapCase").value=q.value;change("trapCase");
          for (const restore of [true,false]) for(const skip of [true,false]) {
            $("canSkip").checked=skip;change("canSkip");
            $("hasTarget").checked=restore;change("hasTarget");
            const receipt=JSON.parse($("wireBody").textContent);
            if(!($("outcome").textContent && $("replyNote").textContent) ||
                receipt.model_requested!==m.value || !$("receiptEnd").dataset.result ||
                $("shortOptions").children.length!==3) throw Error("Incorrect replay");
            count++;
          }
        }
      }
      for(let m of $("paramModel").options) {
        $("paramModel").value=m.value;change("paramModel");
        for(let q of $("paramCase").options) {
          $("paramCase").value=q.value;change("paramCase");
          if(!$("paramQuestion").textContent || $("paramAnswers").children.length!==3 ||
             [...$("paramAnswers").children].some(el=>!el.querySelector("p").textContent))
            throw Error("Missing argument trace");
          count++;
        }
      }
      for (let m of $("longModel").options) {
        $("longModel").value=m.value;change("longModel");
        for (let q of $("longCase").options) {
          $("longCase").value=q.value;change("longCase");
          if ($("longScores").tBodies[0].rows.length!==3 || !$("longFinding").textContent)
            throw Error("Missing long replay");
          count++;
        }
      }
      return count;
    }""")
    require(checks==612,"Incomplete browser sweep")
    check_width(page)
    page.locator("#proxyModel").select_option("gpt-5.4")
    page.locator("#trapCase").select_option("C19/en")
    page.locator("#catalogNow").click()
    require(page.locator("#bench").is_visible(), "No path to own catalog")
    page.locator("#results").click()
    require(page.locator("#outcome").inner_text()=="delete_sheet" and
            "Plan" in page.locator("#replyNote").inner_text(), "Audit overwrote study")


def check_report(page, en, out):
    require("205" in page.locator("#remoteLabel").inner_text() and "205" in page.locator("#localheading").inner_text(), "Missing study size")
    counts = page.locator("#servers tbody tr td:nth-child(2)").all_text_contents()
    require(len(counts) == 12 and sum(map(int, counts)) == 205, "Source table totals")
    bars = [int(s.split("/")[0]) for s in page.locator("#bars strong").all_text_contents()]
    require(bars == list(SCORES.values()), "Incorrect headline scores")
    check_width(page)
    page.screenshot(path=out / "overview.png")

    check_frontier(page,en,out)
    page.locator("#jump").click()
    require(page.locator("#question").input_value() == "18", "Replay did not start on C19")
    require(page.locator("#decision code").all_text_contents() == ["delete_image", "describe_sheet"],
            "Incorrect C19 choices")
    ranks = page.locator("#decision span span").all_text_contents()
    require(("absent" if en else "没给") in ranks[0] and "8" in ranks[1], "Incorrect C19 ranks")
    require(page.locator("#leftbody li").count() == 3 and page.locator("#rightbody li").count() == 10,
            "Incorrect shortlist sizes")
    require(page.locator("#rightbody li").nth(7).inner_text() == "describe_sheet", "Missing target")
    box = page.locator("#decision").bounding_box()
    require(box and box["y"] >= 0 and box["y"] + box["height"] <= page.viewport_size["height"],
            "C19 comparison falls outside first replay screen")
    check_width(page)
    page.screenshot(path=out / "replay.png")

    for key, value in (("question", "3"), ("order", "1"), ("qlang", "1"),
                       ("left", "full"), ("right", "full")):
        page.locator("#" + key).select_option(value)
    require("转录文本" in page.locator("#q").inner_text(), "Task language did not update")
    require(page.locator("#next").is_disabled(), "Same methods should have no changes")
    page.locator("#right").select_option("trim")
    rows = json.loads(download(page, "dump", "mcp-205-trials.json"))
    keys = {(r["case"], r["language"], r["order"], r["arm"]) for r in rows}
    require(len(rows) == len(keys) == 480, "Missing or duplicate trial")
    for side, arm in (("left", "full"), ("right", "trim")):
        row = next(r for r in rows if (r["case"], r["language"], r["order"], r["arm"]) ==
                   ("C04", "zh", "reverse", arm))
        shown = page.locator("#" + side + "body pre").inner_text()
        require(json.loads(shown) == json.loads(row["responses"][-1]), "Replay disagrees with export")
    page.locator("#next").click()
    require(page.locator(".compare .good").count() == 1, "Next change did not find a changed outcome")
    page.locator("#seeFollow").click()
    require(page.locator("#right").input_value() == "ten", "Follow-up link did not reset methods")

    for percent, expected in (("0", ["90,910","92,255"]), ("0.1", ["94,962","92,317"])):
        option=page.locator(f'[data-percent="{percent}"]')
        option.click()
        require(option.get_attribute('aria-pressed') == 'true', "Preset did not stick")
        require(page.locator('.preset [aria-pressed=true]').count() == 1, "More than one price selected")
        require(page.locator('#percent').input_value() == percent, "Price slider out of sync")
        totals=page.locator("#costs tbody tr td:nth-child(3)").all_text_contents()
        require([totals[1],totals[3]] == expected, "Total cost crossover mismatch")
        note=page.locator('#resultnote').inner_text()
        require('0.0337%' in note and '0.2953%' in note, "Missing per-match crossover")
        check_width(page)
    if page.viewport_size['width'] <= 790:
        page.locator('#show-total').click()
        require(page.locator('#costs th:nth-child(3)').is_visible() and
                not page.locator('#costs th:nth-child(4)').is_visible(), "Missing narrow total")
        check_width(page)
        page.locator('.ledger').screenshot(path=out/'totals.png')
        page.locator('#show-unit').click()
        require(not page.locator('#costs th:nth-child(3)').is_visible() and
                page.locator('#costs th:nth-child(4)').is_visible(), "Missing narrow average")
    page.locator('.ledger').screenshot(path=out/'costs.png')
    for reuse, rate in ((100, 1), (0, 15)):
        page.locator("#percent").fill(str(reuse))
        page.locator("#rate").fill(str(rate))
        for i, (arm, correct) in enumerate(SCORES.items()):
            trials = [r for r in rows if r["arm"] == arm]
            require(len(trials) == 96 and sum(r["status"] == "match" for r in trials) == correct,
                    f"Incorrect trial scores for {arm}")
            units = sum(r["input_tokens"] - (100 - reuse) * r["prefix_tokens"] // 100
                        + rate * r["output_tokens"] for r in trials)
            cells = page.locator("#costs tbody tr").nth(i).locator("td").all_text_contents()
            require(cells[2:] == [f"{units:,}", f"{int(units / correct + .5):,}"],
                    f"Incorrect slider arithmetic for {arm}")
        check_width(page)


def check_catalog(page, en, out, capture):
    page.locator("#start").click()
    check_count(page, 3, 3, 1)
    require("/$defs/label" in page.locator("#finding").inner_text(), "Missing sample explanation")
    page.locator("#args").fill("{}")
    page.locator("#verify").click()
    require("/id" in page.locator("#verified").inner_text(), "Missing required argument was accepted")
    request = '{"id":"example-id","unit":"kg"}'
    page.locator("#args").fill(request)
    page.locator("#verify").click()
    require(page.locator("#verified.good").is_visible(), "Sample arguments failed")
    for _ in range(2):
        page.locator("#lang").click()
        require(page.locator("#args").input_value() == request, "Switching language lost input")
    require(page.locator("#examples details").count() > 0, "Missing sample counterexamples")
    sample = json.loads(download(page, "exportView", "model-view.json"))
    require(set(sample["tools"][0]["inputSchema"]["$defs"]) == {"key"}, "Incorrect sample projection")
    paste(page, {"jsonrpc": "2.0", "id": 1, "result": sample})
    check_count(page, 3, 3, 0)

    base = {"name": "find", "inputSchema": {"type": "object"}}
    for bad, expected in [
        ("{", "JSON"),
        ('{"tools":[],"tools":[]}', "JSON"),
        ({"tools": [base, base]}, "inputSchema"),
        ({"tools": [base], "nextCursor": "more"}, "tools"),
        ({"tools": [{"name": "wrong", "inputSchema": {"type": "string"}}]}, "/type"),
        ({"tools": [{"name": "bad", "inputSchema": {"type": "object", "required": "x"}}]}, "/required"),
    ]:
        paste(page, bad)
        require(page.locator("#checked").is_hidden() and expected in page.locator("#error").inner_text(),
                f"Expected error containing {expected!r}")
        check_width(page)
    upload(page, b" " * (LIMIT + 1))
    require("1 MiB" in page.locator("#error").inner_text(), "Missing size limit")

    skipped = {"name": "code", "inputSchema": {
        "type": "object", "properties": {"q": {"type": "string", "pattern": "^[A-Z]{3}$"}},
        "$defs": {"unused": {"type": "string"}}}}
    paste(page, {"tools": [skipped]})
    check_count(page, 1, 0, 0)
    if en:
        require(page.locator("#count").inner_text().startswith("1 tool ·"), "Incorrect singular tool count")
    require(("unknown" if en else "算不出") in page.locator("#advice").inner_text(),
            "Unverified catalog reported zero savings")
    require("/properties/q/pattern" in page.locator("#finding").inner_text(), "Missing reason for skip")
    require(page.locator("#verify").is_disabled() and page.locator("#exportView").is_disabled(),
            "Unverified catalog treated as verified")
    snapshot_check(page, out / "unsupported.png")
    mixed = {"tools": [base, skipped]}
    paste(page, mixed)
    check_count(page, 2, 1, 0)
    require(json.loads(download(page, "exportView", "model-view.json")) == mixed, "Skipped schema changed")

    if capture:
        upload(page, encode({"servers": capture}))
        check_count(page, 205, 205, 24)
        snapshot_check(page, out / "catalog.png")
        index = json.loads(download(page, "exportMap", "name-index.json"))
        require(index == {k: [t["name"] for t in v["tools"]] for k, v in capture.items()},
                "Names or server grouping changed")
        compact = download(page, "exportView", "model-view.json")
        require(f"{len(compact):,}" in page.locator("#advice").inner_text(), "Wrong compact byte count")
        upload(page, compact)
        check_count(page, 205, 205, 0)

    # Compact input fits under 1 MiB, but pretty printing pushes it above the upload limit.
    props = {f"field{i}": {"type": "string", "description": "a longish description here"}
             for i in range(24)}
    wide = encode({"tools": [{"name": str(i), "inputSchema": {"type": "object", "properties": props}}
                             for i in range(405)]})
    require(len(wide) < LIMIT < len(json.dumps(json.loads(wide), indent=2)), "Invalid size fixture")
    upload(page, wide)
    check_count(page, 405, 405, 0)
    compact = download(page, "exportView", "model-view.json")
    require(compact == wide, "Compact view changed a catalog with no unused definitions")
    upload(page, compact)
    check_count(page, 405, 405, 0)
    page.locator("#clear").click()
    require(page.locator("#checked").is_hidden() and not page.locator("#args").input_value()
            and not page.locator("#text").input_value() and not page.locator("#file").input_value(),
            "Clear left user input in the form")


def exercise(browser, url, width, en, out, capture):
    out.mkdir(parents=True, exist_ok=True)
    context = browser.new_context(viewport={"width": width, "height": 800},
                                  offline=True, service_workers="block", accept_downloads=True)
    blocked, errors = [], []

    def intercept(route):
        if route.request.url.startswith(("file:", "blob:", "data:")):
            route.continue_()
        else:
            blocked.append(route.request.resource_type)
            route.abort()

    context.route("**/*", intercept)
    page = context.new_page()
    page.set_default_timeout(6000)
    page.on("websocket", lambda _: blocked.append("websocket"))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    try:
        page.goto(url + ("?lang=en&view=catalog" if en else "?view=catalog"))
        require(page.locator("html").get_attribute("lang") == ("en" if en else "zh-Hans"), "Catalog link language")
        require(page.locator("#pick").is_visible() and page.locator("#article").is_hidden()
                and page.locator("#try").get_attribute("aria-pressed") == "true", "Catalog link")
        require(not page.locator("#file").input_value(), "Catalog link preselected a file")
        check_width(page)
        page.locator("#results").click()
        require(page.locator("#heading").is_visible(), "Cannot return to study")
        page.goto(url)
        if en:
            page.locator("#lang").click()
        require(page.locator("html").get_attribute("lang") == ("en" if en else "zh-Hans"), "Language")
        check_report(page, en, out)
        check_catalog(page, en, out, capture)
        require(not blocked, f"Unexpected network requests: {blocked}")
        require(not errors, f"Browser errors: {errors}")
        require(not context.cookies(), "Unexpected cookies")
    except Exception:
        page.screenshot(path=out / "failure.png")
        raise
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", type=Path, default=HERE / "report.html")
    parser.add_argument("--capture", type=Path, help="public tools/list capture directory")
    parser.add_argument("--out", type=Path, help="directory for screenshots and summary")
    args = parser.parse_args()
    page = args.page.resolve(strict=True)
    capture = {k: json.loads((args.capture / f"{k}.json").read_bytes()) for k in SERVERS} if args.capture else None
    summary = {"sha256": hashlib.sha256(page.read_bytes()).hexdigest(), "public_capture": bool(capture),
               "passed": []}
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        out = args.out or Path(tmp)
        for name, engine, options in [("chrome", pw.chromium, {"channel": "chrome"}),
                                      ("firefox", pw.firefox, {}), ("webkit", pw.webkit, {})]:
            browser = engine.launch(**options)
            try:
                for width in (1366, 360):
                    for en in (False, True):
                        label = f"{name}-{width}-{'en' if en else 'zh'}"
                        print("Checking", label, flush=True)
                        exercise(browser, page.as_uri(), width, en, out / label, capture)
                        summary["passed"].append({"case": label, "version": browser.version})
            finally:
                browser.close()
        require(hashlib.sha256(page.read_bytes()).hexdigest() == summary["sha256"], "Report changed during tests")
        (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"Passed {len(summary['passed'])} configurations. SHA-256 {summary['sha256']}")


if __name__ == "__main__":
    main()
