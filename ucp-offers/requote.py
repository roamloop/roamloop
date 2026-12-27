#!/usr/bin/env python3
"""Put a Shopify Global Catalog variant lookup back on a buyer's list. Python 3.10+.
No network, tracking, order placement or file writes. See --help. Apache-2.0.
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from urllib.parse import urlsplit

VAR = "gid://shopify/ProductVariant/"
SHOP = "gid://shopify/Shop/"
CAP = 4 * 1024 * 1024


def require(ok, message="invalid field"):
    if not ok:
        raise ValueError(message)


def clean(value):
    require(
        type(value) is str
        and 0 < len(value) <= 2048
        and value.isprintable()
        and value == value.strip()
    )
    return value


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate JSON key")
    return dict(pairs)


def read(path):
    if path == "-":
        data = sys.stdin.buffer.read(CAP + 1)
    else:
        with open(path, "rb") as f:
            data = f.read(CAP + 1)
    require(len(data) <= CAP, "input exceeds 4 MiB")
    return json.loads(
        data.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=lambda _: require(False, "invalid number"),
    )


def valid_gid(value, prefix):
    # Identity is the entire opaque GID, including any query suffix.
    clean(value)
    require(
        value.startswith(prefix)
        and len(value) > len(prefix)
        and not any(c.isspace() for c in value),
        "expected a complete Shopify GID",
    )
    return value


def axes(entries):
    require(isinstance(entries, list) and len(entries) <= 64)
    items = [(clean(o["name"]), clean(o["label"])) for o in entries]
    require(len(items) == len(dict(items)), "duplicate option")
    return dict(items)


def amount(n):
    require(type(n) is int and 0 <= n < 2**53, "invalid minor units")
    return n


def validate(sheet):
    require(
        re.fullmatch("[A-Z]{2}", clean(sheet["market"])), "two-letter market required"
    )
    lines = sheet["lines"]
    require(type(lines) is list and 0 < len(lines) <= 500, "expected 1–500 lines")
    demand = (
        "delivery" in sheet or "supply" in sheet or any("quantity" in r for r in lines)
    )
    for line in lines:
        clean(line["ref"])
        if demand:
            n = line["quantity"]
            require(type(n) is int and 0 < n <= 10**6, "positive quantity required")
        valid_gid(line["id"], VAR)
        valid_gid(line["seller"], SHOP)
        require(
            re.fullmatch("[A-Z]{3}", clean(line["currency"])),
            "expected ISO currency code",
        )
        require(type(line["options"]) is dict)
        for k, v in line["options"].items():
            clean(k)
            clean(v)
        if "expected_minor" in line:
            amount(line["expected_minor"])
    require(
        len(set(line["ref"] for line in lines)) == len(lines),
        "duplicate line reference",
    )
    require(
        len(set(line["id"] for line in lines)) <= 50,
        "split the list at 50 distinct IDs",
    )
    return lines


def request(sheet):
    ids = list(dict.fromkeys(x["id"] for x in validate(sheet)))
    return {
        "context": {"address_country": sheet["market"]},
        "filters": {"available": False},
        "ids": ids,
    }


def index(data):
    require(data["ucp"]["status"] == "success", "check the catalog response status")
    result = data["result"]
    require(
        not result.get("pagination", {}).get("has_next_page", False),
        "retrieve the complete lookup",
    )
    rows, claims = defaultdict(list), defaultdict(list)
    require(isinstance(result["products"], list), "expected raw lookup result.products")
    for product in result["products"]:
        vs = product["variants"]
        require(isinstance(vs, list))
        for v in vs:
            require(isinstance(v, dict))
            gid = clean(v["id"])
            rows[gid].append((product, v))
            links = v.get("inputs") or []
            require(isinstance(links, list))
            for link in links:
                if link.get("match") == "exact":
                    claims[clean(link["id"])].append(gid)
    return rows, claims


def check(spec, grouped, claims, global_message):
    gid = spec["id"]
    result = {"ref": spec["ref"], "id": gid}

    def ask(reason):
        return dict(result, state="review", reason=reason)

    matches = grouped.get(gid, [])
    if not matches:
        return ask("missing")
    if len(matches) != 1 or len(claims.get(gid, [])) > 1:
        return ask("ambiguous")
    product, v = matches[0]
    if claims.get(gid) != [gid]:
        return ask("need_exact_id")
    requirements = v.get("requires", {})
    if (
        global_message
        or product.get("messages")
        or v.get("messages")
        or v.get("quantity_unit")
        or not isinstance(requirements, dict)
        or set(requirements) - {"shipping", "selling_plan", "components"}
        or any(type(x) is not bool for x in requirements.values())
        or requirements.get("selling_plan")
        or requirements.get("components")
        or v.get("source", "shopify") != "shopify"
        or v.get("condition", ["new"]) != ["new"]
    ):
        return ask("check_terms")
    if v.get("seller", {}).get("id") != spec["seller"]:
        return ask("seller_changed")
    if axes(v.get("options")) != spec["options"]:
        return ask("options_changed")
    if v.get("availability", {}).get("available") is not True:
        return ask("unavailable_or_unknown")
    price = v.get("price", {})
    if price.get("currency") != spec["currency"]:
        return ask("currency_changed")
    n = amount(price["amount"])
    if "shipping" in requirements:
        result["requires_shipping"] = requirements["shipping"]
    # Preserve the provider's original product link and attribution, never a checkout URL.
    url = clean(v["url"])
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username is not None
        or "\\" in url
        or any(x.isspace() for x in url)
        or u.port not in (None, 443)
    ):
        return ask("check_link")
    result.update(
        state="matched",
        seller=spec["seller"],
        options=spec["options"],
        currency=spec["currency"],
        amount_minor=n,
        product_url=url,
    )
    if "expected_minor" in spec:
        diff = n - spec["expected_minor"]
        result.update(delta_minor=diff, state="changed" if diff else "matched")
    return result


def quote(sheet, data):
    lines = validate(sheet)
    rows, claims = index(data)
    warning = (
        data.get("messages")
        or data["result"].get("messages")
        or data["ucp"].get("messages")
    )
    out = []
    for line in lines:
        try:
            out.append(check(line, rows, claims, warning))
        except (KeyError, TypeError, AttributeError, ValueError):
            out.append(
                dict(
                    ref=line["ref"], id=line["id"], state="review", reason="incomplete"
                )
            )
    report = {
        "market_requested": sheet["market"],
        "kind": "catalog_unit_price",
        "review": sum(v["state"] == "review" for v in out),
        "changed": sum(v["state"] == "changed" for v in out),
        "lines": out,
    }

    if "quantity" in lines[0]:
        report["quantities"] = quantities(sheet, out)
        report["unconfirmed"] = sum(
            t["state"] != "covered" for t in report["quantities"]
        )
    if "delivery" in sheet:
        report["delivery"] = subtotal(sheet, out)
        if any(t["state"] == "short" for t in report["quantities"]):
            report["delivery"] = {"state": "short"}
    return report


def quantities(sheet, quoted):
    """Compare combined demand with one supplier answer per market, shop and ID."""
    stock = {}
    require(isinstance(sheet.get("supply", []), list))
    for row in sheet.get("supply", []):
        require(
            set(row)
            in (
                {"market", "seller", "id", "units"},
                {"market", "seller", "id", "units", "requested"},
            )
            and row["market"] == sheet["market"]
        )
        key = (valid_gid(row["seller"], SHOP), valid_gid(row["id"], VAR))
        require(key not in stock, "duplicate stock snapshot")
        stock[key] = (
            amount(row["units"]),
            amount(row["requested"]) if "requested" in row else None,
        )
    totals = {}
    for spec, price in zip(sheet["lines"], quoted):
        key = (spec["seller"], spec["id"])
        entry = totals.setdefault(
            key,
            dict(seller=key[0], id=key[1], refs=[], requested=0, state="unconfirmed"),
        )
        entry["refs"].append(spec["ref"])
        entry["requested"] += spec["quantity"]
        if price["state"] == "review":
            entry["state"] = "review"
    require(set(stock) <= set(totals), "unexpected stock record")
    for key, row in totals.items():
        if row["state"] == "review" or key not in stock:
            continue
        units, asked = stock[key]
        require(asked is None or asked == row["requested"], "request quantity changed")
        needed = max(0, row["requested"] - units)
        row.update(
            seller_units=units,
            short_by=needed,
            state="short" if needed else "covered",
        )
    return list(totals.values())


def stock_form(report, seller):
    """One shop's missing quantities only. All communication stays outside this program."""
    valid_gid(seller, SHOP)
    rows = [
        {
            "market": report["market_requested"],
            "seller": seller,
            "id": r["id"],
            "requested": r["requested"],
            "units": None,
        }
        for r in report["quantities"]
        if r["state"] == "unconfirmed" and r["seller"] == seller
    ]
    require(rows, "no eligible unconfirmed lines for this shop")
    return rows


def parts():
    s, d = sample(0)
    lines = []
    for idx, (title, count, supply) in enumerate([("Plug", 20, 15), ("Board", 10, 10)]):
        item = s["lines"][idx]
        item.update(ref=title, quantity=count, options={"Part": title})
        v = flatten(d)[idx]
        v.update(options=[dict(name="Part", label=title)])
        s.setdefault("supply", []).append(
            dict(market=s["market"], seller=item["seller"], id=item["id"], units=supply)
        )
        lines.append(item)
    s["lines"] = lines
    d["result"]["products"] = [{"variants": [v]} for v in flatten(d)[:2]]
    return s, d


def parts_demo():
    s, d = parts()
    print("Both parts are in stock. Can we fill the list?   ·   Offline example\n")
    without = quote(dict(s, supply=[]), d)["quantities"]
    print("Part          Need    Catalog alone   Dealer count    Still needed")
    for bare, counted in zip(without, quote(s, d)["quantities"]):
        print(
            f"{bare['refs'][0]:<10} {bare['requested']:>7}    {bare['state']:<16} {counted['seller_units']:>10}    {counted['short_by']:>12}"
        )
    print("\nAsk for 5 more plugs. Stock counts can change before checkout.")


def subtotal(sheet, lines):
    """One seller, one market, one flat domestic fee with an inclusive threshold."""
    if any(
        row["state"] == "review" or row.get("requires_shipping") is False
        for row in lines
    ):
        return {"state": "incomplete"}
    term = sheet["delivery"]
    # No estimates for currencies/shops beyond the explicitly supplied terms.
    currency = term["currency"]
    seller = term["seller"]
    require(
        set(term) == {"market", "seller", "currency", "flat_minor", "free_from_minor"},
        "unsupported delivery terms",
    )
    require(
        term["market"] == sheet["market"]
        and all(r["currency"] == currency and r["seller"] == seller for r in lines),
        "delivery needs one matching market, seller and currency",
    )
    quantity = [item["quantity"] for item in sheet["lines"]]
    require(
        all(type(n) is int and 0 < n <= 10**6 for n in quantity), "quantity required"
    )
    items = amount(sum(row["amount_minor"] * n for n, row in zip(quantity, lines)))
    threshold, fixed = amount(term["free_from_minor"]), amount(term["flat_minor"])
    fee = 0 if items >= threshold else fixed
    return dict(
        state="estimate",
        currency=currency,
        items_minor=items,
        free_from_minor=threshold,
        shipping_minor=fee,
        items_plus_delivery_minor=amount(items + fee),
    )


def basket():
    sheet, data = sample()
    # The no-revision control K3 in the text-handoff experiment, here split into fields.
    line, v = sheet["lines"][0], data["result"]["products"][0]["variants"][0]
    line.update(
        ref="b42",
        quantity=3,
        options={"Color": "black", "Size": "42"},
        expected_minor=2400,
    )
    v.update(options=[dict(name=k, label=t) for k, t in line["options"].items()])
    v["price"]["amount"] = 2400
    sheet.update(
        lines=[line],
        delivery=dict(
            market="US",
            currency="USD",
            seller=line["seller"],
            flat_minor=650,
            free_from_minor=7500,
        ),
    )
    data["result"]["products"] = [{"variants": [v]}]
    return sheet, data


def basket_demo():
    sheet, data = basket()
    print("One shipping fee per order   ·   Offline example in USD\n")
    print("Three items. Free shipping from $75.00. Otherwise add $6.50.\n")
    for n in [2400, 2500]:
        flatten(data)[0]["price"]["amount"] = n
        r = quote(sheet, data)["delivery"]
        print(
            f"3 × ${n / 100:.2f}   =   ${r['items_minor'] / 100:.2f}   +   ${r['shipping_minor'] / 100:.2f} shipping   →   ${r['items_plus_delivery_minor'] / 100:.2f}"
        )
    print(
        "\nHere the higher unit price costs the buyer $3.50 less, including delivery."
    )


# Invented products and prices. Only the six response permutations come from observation.
ASK = [[0, 1, 2, 3, 4, 5], [0, 1, 4, 2, 5, 3], [3, 5, 2, 4, 1, 0]]
GOT = [[0, 1, 3, 2, 4, 5], [0, 1, 3, 2, 4, 5], [1, 3, 2, 4, 5, 0]]


def sample(k=1, featured=False):
    variants = ["Jacket", "Tee XS", "Tee L", "Tee M", "Coffee 1", "Coffee 2"]
    prices = [8900, 2200, 2200, 2200, 1400, 2500]
    groups = [0, 1, 1, 1, 2, 2]

    def line(i):
        return dict(
            ref=variants[i],
            id=VAR + str(900 + i),
            seller=SHOP + str(800 + groups[i]),
            options={"Pack": variants[i]},
            currency="USD",
            expected_minor=prices[i],
        )

    sheet = {"market": "US", "lines": [line(i) for i in ASK[k]]}
    products = {}
    for i in GOT[k]:
        s = line(i)
        url = "https://example.org/products/demo?variant=" + str(900 + i)
        inputs = [{"id": s["id"], "match": "exact"}]
        if featured:
            inputs = [
                dict(
                    id="https://example.org/products/demo?variant=" + str(900 + j),
                    match="featured",
                )
                for j in ASK[k]
                if groups[j] == groups[i]
            ]
        v = dict(
            id=s["id"],
            seller={"id": s["seller"]},
            url=url,
            options=[dict(name=n, label=t) for n, t in s["options"].items()],
            availability={"available": True},
            inputs=inputs,
            price={"currency": "USD", "amount": s["expected_minor"]},
        )
        products.setdefault(groups[i], {"variants": []})["variants"].append(v)
    data = {
        "ucp": {"status": "success"},
        "result": {"products": list(products.values())},
    }
    return sheet, data


def flatten(data):
    return [v for p in data["result"]["products"] for v in p["variants"]]


def demo():
    s, d = sample()
    print("Three wrong prices. One perfectly balanced total.   ·   Offline example\n")
    print(
        f"{'Shopping list':<15} {'By position':<25} {'By ID, seller and options':<28}"
    )
    out = quote(s, d)["lines"]
    original, matched = 0, 0
    for a, b, c in zip(s["lines"], flatten(d), out):
        original += b["price"]["amount"]
        matched += c["amount_minor"]
        loose = f"{b['options'][0]['label']:<9} ${b['price']['amount'] / 100:>5.2f}"
        exact = f"{c['options']['Pack']:<9} ${c['amount_minor'] / 100:>5.2f}"
        mark = "  ←" if b["id"] != a["id"] else ""
        print(f"{a['ref']:<15} {loose:<25} {exact}{mark}")
    print(f"\n{'Total (USD)':<15} ${original / 100:<24.2f} ${matched / 100:.2f}")
    print(
        "The catalog groups variants. Match each one to the original list before quoting."
    )


def verify():
    from copy import deepcopy
    from itertools import permutations

    stats = [0] * 5
    for featured in (False, True):
        for k in range(3):
            s, d = sample(k, featured)
            for a, b, c in zip(s["lines"], flatten(d), quote(s, d)["lines"]):
                stats[0] += 1
                stats[1] += a["id"] == b["id"]
                stats[2] += a["expected_minor"] != b["price"]["amount"]
                stats[3] += c["state"] == "matched"
                stats[4] += c.get("reason") == "need_exact_id"
    require(stats == [36, 20, 10, 18, 18], "fixture mismatch")
    s, d = sample()
    # All 720 request orders, including repeated IDs on separate lines below.
    for order in permutations(s["lines"]):
        q = quote(dict(s, lines=list(order)), d)
        require(not q["review"] and not q["changed"])
        require([r["id"] for r in q["lines"]] == [x["id"] for x in order])
    s["lines"].append(dict(s["lines"][0], ref="Same jacket again"))
    require(len(request(s)["ids"]) == 6 and len(quote(s, d)["lines"]) == 7)
    for field, bad, why in [
        ("availability", {"available": False}, "unavailable_or_unknown"),
        ("seller", {"id": SHOP + "81"}, "seller_changed"),
        ("options", [], "options_changed"),
        ("price", {"amount": 100, "currency": "CAD"}, "currency_changed"),
        ("price", {"amount": True, "currency": "USD"}, "incomplete"),
        ("inputs", [], "need_exact_id"),
        ("messages", [{}], "check_terms"),
    ]:
        trial = deepcopy(d)
        flatten(trial)[0][field] = bad
        rows = quote(s, trial)["lines"]
        require(
            all(
                r.get("reason") == why and "amount_minor" not in r
                for r in [rows[0], rows[-1]]
            )
        )
    d["result"]["products"][0]["variants"][0]["price"]["amount"] = 0
    require(quote(s, d)["lines"][0]["delta_minor"] == -8900)
    part = d["result"]["products"][0]["variants"]
    part.append(part[0])
    require(quote(s, d)["lines"][0]["reason"] == "ambiguous")
    part.clear()
    require(quote(s, d)["lines"][0]["reason"] == "missing")
    s, d = basket()
    for n, fee in [(2499, 650), (2500, 0), (2501, 0), (2400, 650), (0, 650)]:
        flatten(d)[0]["price"]["amount"] = n
        expected = 3 * n + fee
        require(quote(s, d)["delivery"]["items_plus_delivery_minor"] == expected)
    for field, bad in [
        ("currency", "EUR"),
        ("market", "GB"),
        ("seller", SHOP + "42"),
        ("flat_minor", False),
    ]:
        broken = deepcopy(s)
        broken["delivery"][field] = bad
        try:
            quote(broken, d)
        except ValueError:
            pass
        else:
            raise ValueError("invalid terms accepted")
    flatten(d)[0]["availability"]["available"] = False
    require(quote(s, d)["delivery"] == {"state": "incomplete"})
    s, d = parts()
    require(quote(s, d)["quantities"][0]["short_by"] == 5)
    require(quote(dict(s, supply=[]), d)["unconfirmed"] == 2)
    s["lines"][0]["quantity"] = 8
    s["lines"].append(dict(s["lines"][0], ref="other pack", quantity=9))
    require(quote(s, d)["quantities"][0]["short_by"] == 2)
    s["supply"][0]["units"] = 17
    require(quote(s, d)["unconfirmed"] == 0)
    s["supply"].append(s["supply"][0])
    try:
        quote(s, d)
    except ValueError:
        pass
    else:
        raise ValueError("duplicate count")
    s, d = parts()
    del s["supply"]
    v = flatten(d)[0]
    v["requires"] = {"shipping": True, "selling_plan": False, "components": False}
    v["condition"] = ["new"]
    v["availability"]["status"] = "in_stock"
    v["url"] += "&shclid=example&shcgid=abc%2B123"
    q = quote(s, d)
    require(q["lines"][0]["product_url"] == v["url"] and q["unconfirmed"] == 2)
    seller = s["lines"][0]["seller"]
    reply = stock_form(q, seller)
    require(
        reply
        == [
            {
                "seller": seller,
                "id": s["lines"][0]["id"],
                "market": "US",
                "requested": 20,
                "units": None,
            }
        ]
    )
    reply[0]["units"] = 15
    require(quote(dict(s, supply=reply), d)["quantities"][0]["short_by"] == 5)
    reply[0]["requested"] = 21
    try:
        quote(dict(s, supply=reply), d)
    except ValueError:
        pass
    else:
        raise ValueError("stale quantity")
    for k in ["components", "selling_plan", "unknown"]:
        v["requires"] = {k: True}
        require(quote(s, d)["lines"][0]["reason"] == "check_terms")
    s, d = basket()
    flatten(d)[0]["requires"] = {"shipping": False}
    require(quote(s, d)["delivery"] == {"state": "incomplete"})
    print("Shipping, one-shop ask, quantity change and attribution passed")
    print("Repeated lines and quantity shortfalls passed")
    print(
        "Offline fixtures · 36 rows · position 20/36 · 10 price errors · 6 same-price swaps"
    )
    print("18/18 exact matches · 18/18 featured held · 720 request orders passed")
    print(
        "Order-level delivery, missing rows, duplicates, price and seller changes passed"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--sheet", help="buyer list as JSON, generated by your application"
    )
    mode.add_argument(
        "--sample",
        choices=[
            "sheet",
            "reply",
            "basket-sheet",
            "basket-reply",
            "parts-sheet",
            "parts-reply",
            "parts-counts",
        ],
        help="print one synthetic example",
    )
    mode.add_argument(
        "--basket", action="store_true", help="try the shipping threshold example"
    )
    mode.add_argument("--verify", action="store_true", help="offline regression tests")
    mode.add_argument("--parts", action="store_true", help="check a multi-part order")
    mode.add_argument("--demo", action="store_true")
    p.add_argument(
        "--stock-form",
        metavar="SHOP_GID",
        help="print only this seller’s unanswered quantity rows for local review",
    )
    p.add_argument(
        "--supply",
        metavar="FILE",
        help="apply fresh supplier counts to this buyer list",
    )
    p.add_argument("--reply", help="raw lookup response as JSON, '-' for stdin")
    p.add_argument(
        "--request", action="store_true", help="print the input for ucp catalog lookup"
    )
    args = p.parse_args()
    if args.sheet and (bool(args.reply) == args.request or args.reply == args.sheet):
        p.error(
            "use --sheet with either --request or --reply PATH, using distinct files"
        )
    if not args.sheet and (args.reply or args.request):
        p.error("--reply and --request need --sheet")
    if args.supply is not None or args.stock_form is not None:
        if not args.sheet or not args.reply or args.supply in (args.reply, args.sheet):
            p.error(
                "use --supply or --stock-form with --sheet and --reply and distinct files"
            )
    if args.verify:
        return verify()
    if args.parts:
        return parts_demo()
    if args.sample:
        example = basket() if args.sample.startswith("basket-") else sample()
        if args.sample.startswith("parts-"):
            example = parts()
        if args.sample == "parts-counts":
            result = example[0]["supply"]
        else:
            result = example[0 if args.sample.endswith("sheet") else 1]
            if args.sample == "parts-sheet":
                result.pop("supply")
    elif args.basket:
        return basket_demo()
    elif args.sheet:
        sheet = read(args.sheet)
        if args.supply is not None:
            require("supply" not in sheet, "provide a single set of counts")
            sheet["supply"] = read(args.supply)
        result = request(sheet) if args.request else quote(sheet, read(args.reply))
        if args.stock_form is not None:
            result = stock_form(result, args.stock_form)
    else:
        return demo()
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    if type(result) is list:
        return 0
    if result.get("review") or result.get("unconfirmed"):
        return 2
    if result.get("changed"):
        return 3


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        RecursionError,
        AttributeError,
        OverflowError,
    ):
        sys.exit(
            "Invalid sheet or response. Compare with --sample sheet and --sample reply."
        )
