# Use the buyer's submitted options, not the selection the server relaxed.
# Required: --arg id "$ID" --argjson ask "$ASK". Optional: --arg seller "$SELLER".
def text_ok: type == "string" and length > 0;
def quoted:
  (.variant | text_ok) and (.seller_id | text_ok) and (.domain | text_ok)
  and (.currency | text_ok and test("^[A-Z]{3}$"))
  and (.amount_minor | type == "number" and . >= 0 and floor == .)
  and (.product_page | text_ok and startswith("https://"));
def missing($selection):
  (.options // []) as $got
  | [$selection[] as $q
     | select(([$got[] | select(.name == $q.name) | .label] != [$q.label]))
     | $q.name];
($ARGS.named.seller // null) as $seller
| $ask.selected as $want
| if (($id | text_ok) and ($want | type == "array" and length > 0)
     and all($want[]; (.name | text_ok) and (.label | text_ok))
     and (($want | unique_by(.name) | length) == ($want | length))) | not
  then error("Supply a Catalog product ID and unique option names with their labels")
  elif .ucp.status != "success" or (.result.products | length) != 1 or .result.products[0].product != $id
  then error("No confirmed product. Check the full Catalog response.")
  else . end
| . as $page
| .result.products[0] as $p
| [ $p.offers[]?
    | . + {unmet: (missing($want) + (if $seller and .seller_id != $seller then ["seller"] else [] end))}
  ] as $rows
| {
    requested: $want, resolved: $p.selected,
    messages: [ $page.messages[]?, $page.result.messages[]?, $p.messages[]? ],
    exact: [$rows[] | select(.unmet == [] and .available == true and quoted)
      | {variant, options, domain, seller_id, amount_minor, currency, unit, requires, product_page, messages}],
    check_details: [$rows[] | select(.unmet == [] and (.available != true or (quoted|not)))
      | {variant, options, domain, available, status, messages}],
    ask_first: [$rows[] | select(.unmet != [])
      | {unmet, options, domain, available, messages}]
  }
