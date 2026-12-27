# Six lines. Both totals say $194. Three prices are wrong.

Run this in `ucp-offers/` with Python 3.10 or later. It works offline.

```sh
python3 -IB requote.py
python3 -IB requote.py --basket
python3 -IB requote.py --parts
```

A buyer interleaved clothing and coffee on a list. The catalog grouped the sizes of one shirt together. A client that pairs rows by position puts a shirt’s $22 price on a $14 bag of coffee. Every item still appears once, so a total check passes.

The second example asks which offer costs less for three identical items. A $24 unit price leads to $78.50 with delivery. A $25 unit price reaches the free-shipping threshold, so the order costs $75. The parts example asks whether two in-stock items will cover a build. The buyer needs 20 plugs. The supplier has 15. All products, terms and prices in these examples are invented.

### When a buyer needs more than one

If you include `quantity`, supply a positive integer for every line. Quantities for the same seller and variant add up across the list. A catalog availability flag does not confirm enough units. With no matching supplier count the quantity stays `unconfirmed`. Inspect `--sample parts-sheet` and `--sample parts-reply`. The sheet can include `supply`, one merchant-confirmed count for this market, seller and variant at the time of the check. The request omits counts, references and commercial terms. A shortage appears as `short_by` and suppresses the delivery estimate. Counts don’t reserve units. Check pack size, volume breaks, company terms and delivery eligibility with the seller separately.

### Get one seller’s answer

Keep the source list private. Try the next commands in a scratch copy with no existing `build.json`, `lookup.json` or `counts.json`. The first seller should see a request for 20 plugs and nothing about the boards. The second command group uses two invented supplier replies. It exits with code 2 because five plugs are missing.

```sh
python3 -IB requote.py --sample parts-sheet > build.json
python3 -IB requote.py --sample parts-reply > lookup.json
python3 -IB requote.py --sheet build.json --reply lookup.json --stock-form gid://shopify/Shop/800

python3 -IB requote.py --sample parts-counts > counts.json
python3 -IB requote.py --sheet build.json --reply lookup.json --supply counts.json
```

For a real order, pipe a fresh reply to `--reply -`. Keep the form local until you have confirmed the supplier, market, item mapping and permission to share. The program never contacts anyone. It returns only unanswered quantities on matching items for that shop. A seller can cap their answer at the amount requested. No need to disclose a full stock ledger.

> Can you supply 20 units of this exact variant for this market now? Please fill in `units` with the count you can offer, up to 20. No reservation or purchase.

For `--supply`, combine the filled rows in a single JSON array. Preserve `requested` to detect a changed quantity. If an answer is unknown, omit that row. Use a new answer if the shop, market, options, quantity or availability changes. Each count is a current seller statement. The program cannot establish when, how or by whom the statement was made. A Catalog GID may differ from a shop’s own Admin ID. Confirm the mapping before relying on a supplier answer.

For shipping, `requires.shipping: true` asks for a delivery address at checkout. It does not block a unit-price read. A subscription, bundle, unfamiliar requirement, explicit non-new condition or external offer needs separate review. [Shopify's variant fields](https://shopify.dev/docs/agents/catalog/global-catalog-extension#variant-fields) explain what the flags mean. Check product disclosures, condition and current checkout terms separately.


## Return prices in the buyer’s order

Generate two examples to inspect the wire format. Only the shell writes files.

```sh
python3 -IB requote.py --sample sheet > example-list.json
python3 -IB requote.py --sample reply |
  python3 -IB requote.py --sheet example-list.json --reply -
python3 -IB requote.py --verify
```

Use one unique `ref` per line, even if a variant repeats. Supply a two-letter market, the entire variant GID, the seller’s shop GID, **all** selected option names and labels, and the expected currency. `expected_minor` is optional and comes from the buyer’s brief or the merchant’s own price sheet. Use `--sample basket-sheet` and `--sample basket-reply` for the optional per-order fee rule.

For a shopper request, start with the buyer’s actual choices in `list.json`. Example IDs are fictitious. The following command needs an installed [Shopify UCP CLI](https://github.com/Shopify/ucp-cli) (tested interface 0.9.1). Only `ucp` uses the network. It sends the variant IDs, the market and an availability filter. The local reader consumes the **raw lookup response** for that request. Supply the reply immediately. It cannot attest to its freshness, caller, or market.

```sh
body=$(python3 -IB requote.py --sheet list.json --request) &&
  ucp catalog lookup --input "$body" --format json |
  python3 -IB requote.py --sheet list.json --reply -
```

- Each output line keeps the original `ref` and ID. `matched` gives a unit price in minor units. `changed` also shows the signed difference from the buyer-supplied reference. Display the returned product link with its original attribution to the buyer.
- `review` leaves out the price. Look at `reason`. For `need_exact_id`, get the buyer’s choice of variant first and use its complete GID, including any suffix. A featured variant by itself cannot settle a selection. Supplier messages or special terms also need a look at the original response.
- `delivery` only estimates items plus one flat fee from **explicit** terms for one seller, currency and market. Enter a positive integer quantity for every line. Free shipping starts at the inclusive merchandise threshold. Missing lines suppress the estimate. Taxes, duties, negotiated prices, coupons and checkout are outside this calculation. An estimate marked `unconfirmed` at the quantity level is only a what-if calculation. Prices and stock can change.
- A generated request, sample or stock form exits with 0. For a price report, exit codes are 0 for a match, 3 for a price change, 2 for review, unconfirmed quantity (including a shortage) or command syntax, and 1 for unreadable data. Parse JSON only when present. Review takes priority over a price change. At most 50 distinct GIDs and 500 lines per list. Each input is limited to 4 MiB.

[UCP lookup](https://github.com/Universal-Commerce-Protocol/ucp/blob/main/docs/specification/shopping/catalog/lookup.md#client-correlation) allows grouped, reordered results. Joining by ID alone already fixes a pure permutation. This client also checks the exact input link, seller, options, currency and availability. The public Catalog is for current shopping. [Follow Shopify’s usage guidelines](https://shopify.dev/docs/agents/catalog#usage-guidelines). Don’t log, redistribute or build a price history from these replies.

**中文**　在本目录运行 `python3 -IB requote.py` 查看三处串价，运行 `python3 -IB requote.py --basket` 试算包邮门槛。`--parts` 演示怎样区分「有货」和「够买 20 件」。用 `--stock-form` 按店生成缺量询问单，用 `--supply` 读回商家当前愿意提供的数量。不会代发消息。示例均为虚构。实用时提供自有选品单，保留完整规格 ID、商家、全部选项与币种，用当次原始响应逐行回填。价格变化看 `delta_minor`，缺货、需人工确认的行不出价。

[Which field made you open the store again?](https://github.com/roamloop/roamloop/discussions/1) Share the field name and a made-up example only. Keep order history, customer details, product links and raw replies private.

