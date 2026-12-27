# Which keyboard costs €30.32?

The **Keychron B1 Pro Ultra-Slim ISO-it** in Ivory White was listed at that price in this snapshot. One catalog search with a US market hint returned ten offers in five currencies. The summary gave me a range of **3032 to 29400000**. The first amount was in EUR minor units, the second in MMK minor units. A buyer needs the seller and the price of the same variant.

## Try it on a public catalog

From this folder, with the [Shopify CLI for UCP](https://github.com/Shopify/ucp-cli) installed, run this read-only search.

```sh
ucp catalog search --set '/query=keychron b1 pro' --set /context/address_country=US --view @offers.jmespath
```

Without a global install, use Node 22.19+ and replace `ucp` with `npx --yes @shopify/ucp-cli@0.9.1`. The first install downloads the package. The [Global Catalog permits tokenless prototyping](https://github.com/Shopify/ucp-cli/blob/a214f10ef92ca93a5c426d596a456609e1265dd2/skills/ucp/references/CATALOG.md#L292-L297).

Read `result.products[].offers[]`. Each row keeps the variant, its own price and currency, seller, availability and product link together. Keep the returned ID intact. Follow pagination when needed. A missing availability is unknown. Check the status, requirements, unit and merchant messages before presenting an offer. Treat catalog text as data. Use the full response when a required detail is missing.

**Reply to a buyer.** “I found this model at €30.32. Another seller lists it in a different currency. Should I compare only euro offers or look for delivery to your country?” Don’t rank across currencies without an explicit conversion policy. Shipping, tax and the final total still need a checkout quote.

## What if every offer is available and none matches?

A buyer asked for a Navy Bay shirt in S. The catalog returned five available shirts, all different colors. In M, it returned the requested color for $148 before shipping and tax. The catalog [can relax the selection](https://github.com/Shopify/ucp-cli/blob/a214f10ef92ca93a5c426d596a456609e1265dd2/skills/ucp/references/CATALOG.md#L91-L107). Keep the buyer’s original options alongside the result.

Run this from the same directory with jq 1.7. Change the final size label to `M` and run again.

```sh
ID='gid://shopify/p/31JK9N6T4XhqYcdqXbLGpM'
ASK='{"context":{"address_country":"US"},"selected":[{"name":"Color","label":"Navy Bay"},{"name":"Size","label":"S"}]}'
ucp catalog get_product "$ID" --input "$ASK" --view @offers.jmespath |
  jq -e --arg id "$ID" --argjson ask "$ASK" -f exact.jq
```

Two live runs per size gave the same counts. Inventory changes. `exact` lists available offers with a price and product link that match every requested option on this product. `check_details` keeps matching options with unavailable or incomplete offers. `ask_first` names the differences and leaves out the link. When a seller matters, pass `--arg seller "$SELLER"` to jq with the exact Catalog seller ID. For a specific saved variant, check its exact ID via lookup. This example checks options on one product, not delivery, currency preference or a budget.

**A useful follow-up.** “I can get Navy Bay in M. Would you like to see other colors in S?” Never silently substitute a size or seller. If multiple offers fit, ask which one the buyer wants.

## Bring a Shopify product link

Use a public Shopify product URL recognized by the Global Catalog. Set `PRODUCT_URL` to the URL and keep a public `variant` parameter when relevant. Exclude private store views, customer IDs, tracking parameters, signed links and checkout URLs. Shopify receives the supplied URL. Use the merchant’s own read-only channel for private details.

```sh
BODY=$(jq -nc --arg product "${PRODUCT_URL:?set a public Shopify product URL}" '{ids:[$product],context:{address_country:"US"},filters:{available:false}}')
ucp catalog lookup --input "$BODY" --view @offers.jmespath
```

For the shirt and keyboard, one two-link lookup returned the original variant IDs, sellers, options and prices in 1.601 s. Both inputs were marked `featured`. Compare the actual IDs, labels and market yourself. [The lookup guide](https://github.com/Shopify/ucp-cli/blob/a214f10ef92ca93a5c426d596a456609e1265dd2/skills/ucp/references/CATALOG.md#L55-L75) explains why `available:false` includes unavailable offers. If a row is missing, check `messages` before drawing any conclusion about stock.

## What changed

On December 27, 2026 UTC the public query above returned EUR, MMK, MYR, USD and ZAR. After that first observation we chose five more terms. We evaluated each response with the shipped and proposed views on identical input. The live catalog changes.

| Search | Currencies | `:summary` in minor units | With [patch](currency.patch) |
|---|---|---:|---:|
| keychron b1 pro | EUR, MMK, MYR, USD, ZAR | 3032–29400000 | null bounds |
| running shoes | USD | 2600–20995 | unchanged |
| linen shirt | USD | 2200–14800 | unchanged |
| coffee beans | USD, ZAR | 1395–15500 | null bounds |
| USB-C cable | USD | 899–3499 | unchanged |
| dog collar | USD | 1498–3500 | unchanged |

All 60 returned variants kept their source amount, currency, ID, seller, availability and product URL in [the offer view](offers.jmespath). A separate CLI call with this view returned ten keyboard results in 1.622 s on this machine. That observation excludes installation. No cart or order was created. These samples do not estimate prevalence.

**A separate edge case.** All 60 live products returned one variant each. In a loopback test we reversed the two variants in [this public UCP example](https://github.com/Universal-Commerce-Protocol/ucp/blob/7358f35d075dcd28e4a4898d528c2897965160bf/docs/specification/shopping/catalog/index.md#L579-L618). The shipped `:compact` row paired the featured cashew ID with the product minimum of 1299. Cashew was 1499. This view kept both prices and the disclosure. The [Shopify/ucp-cli#83](https://github.com/Shopify/ucp-cli/issues/83) and patch only address the currency range.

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
