# Keep each price on the right line

Six items total $194, even with three prices on the wrong lines. Run the example in this directory with Python 3.10+. No setup, account or API calls.

```sh
python3 -IB requote.py
```

[Bring a buyer's list](REQUOTING.md) · [Try a shipping threshold](REQUOTING.md) · [Tell us which field you still have to check](https://github.com/roamloop/roamloop/discussions/1)

The catalog can group variants by product. Pairing response rows to request rows by position can mix up prices. [UCP allows this ordering](https://github.com/Universal-Commerce-Protocol/ucp/blob/main/docs/specification/shopping/catalog/lookup.md#client-correlation). Pass the complete variant IDs. Keep the seller, options and currency attached. If a buyer needs 20 parts, `python3 -IB requote.py --parts` shows what to ask the supplier.

## Find a variant

For a current shopper request, use the [Shopify UCP CLI](https://github.com/Shopify/ucp-cli) and its [catalog guide](https://github.com/Shopify/ucp-cli/blob/a214f10ef92ca93a5c426d596a456609e1265dd2/skills/ucp/references/CATALOG.md). Use the buyer's actual query and market. The following commands send them to Shopify. In these examples set `QUERY` and `MARKET` in your shell, then use the returned product ID with the buyer's desired option labels.

```sh
ucp catalog search --set "/query=${QUERY:?set query}" --set "/context/address_country=${MARKET:?set country}" --view @offers.jmespath
```

The [offer view](offers.jmespath) keeps each variant together with its seller, price in minor units, currency, availability and product link. Preserve attribution and show results only to the shopper. Read [Shopify’s catalog usage guidelines](https://shopify.dev/docs/agents/catalog#usage-guidelines). Use the full response to check merchant messages and terms.

A product picker can relax a selection. If the buyer asks for blue in S, an available blue M still needs a decision. With jq 1.7 and `PRODUCT_ID` set to the actual product ID, adapt the option names and labels below.

```sh
ASK=$(jq -nc --arg country "${MARKET:?set country}" '{context:{address_country:$country},selected:[{name:"Color",label:"Blue"},{name:"Size",label:"S"}]}')
ucp catalog get_product "${PRODUCT_ID:?set product ID}" --input "$ASK" --view @offers.jmespath |
  jq -e --arg id "$PRODUCT_ID" --argjson ask "$ASK" -f exact.jq
```

`exact` requires an available match on all requested options. Add `--arg seller "$SELLER_ID"` to jq when a particular shop matters. A `featured` result alone cannot confirm a buyer’s variant. Ask before substituting.

## Keep currencies separate

In [Shopify CLI issue 83](https://github.com/Shopify/ucp-cli/issues/83), the minimum and maximum in one summary come from different currencies. The [candidate change](currency.patch) drops both bounds in ambiguous cases. It targets CLI 0.9.1. A buyer can also choose to compare offers in a single currency. The issue is separate from lookup order.

## Merchant check

A merchant with approved Shopify Admin read access can run [variant.graphql](variant.graphql) inside their own GraphiQL environment. Set `variant` and `location` to known shop-local Admin GIDs and `country` to a market code such as `US`. Check the mapping from Catalog IDs to Admin IDs first. Avoid matching on SKU alone.

* Compare the [market price](https://shopify.dev/docs/api/admin-graphql/latest/objects/ProductVariant) as a decimal against the catalog integer using that currency’s minor-unit exponent. Keep the same variant, seller, market and selling unit.
* Use [tracked inventory at the chosen location](https://shopify.dev/docs/api/admin-graphql/latest/objects/InventoryLevel). Request only `read_products` and `read_inventory`. Stop on API errors, missing or inactive levels, untracked inventory or an ambiguous mapping. A zero quantity, a missing quantity and overselling enabled mean different things.
* An available quantity at one location does not guarantee shipping to a buyer. Check channel eligibility and fulfillment separately. Keep tokens, store identifiers and raw responses inside the shop.

Validated against Shopify’s public 2026-10 Admin schema and eight local resolver cases. Merchant access and sales impact remain untested.

<details>
<summary>Shopify CLI license for upstream source in the patch</summary>

Copyright 2026-present, Shopify Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

</details>
