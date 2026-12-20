# Savdo AI MCP server

Savdo AI exposes its marketplace search and haggle engine as an MCP
(Model Context Protocol) server, so Claude, ChatGPT, Grok, and any
other MCP client can search Uzbekistan marketplaces and simulate
negotiations on a buyer's behalf.

## Tools

| Tool | What it does |
|---|---|
| `search_listings` | Buyer query + budget (USD) → ranked listings from OLX, Birbir, and Telegram market channels, with price (USD + UZS), condition notes (display/camera/case damage, battery %), location, source, buy link, and a one-line reason. |
| `haggle_simulate` | Simulated negotiation for one listing (Uzbek / Russian / English). Returns the transcript and outcome. The engine never offers above the buyer's max. **Simulation only**: live haggling with a real seller needs the Telegram user session connected in the Savdo bot. |
| `buyer_request_search` | Full deck pipeline for a structured buyer request (car: year/mileage/gearbox/fuel/paint; phone: storage/battery/repair; rent: rooms; budget in UZS). Searches marketplaces, filters by characteristics, clarifies missing data with a simulated seller, haggles (never above budget), and returns real funnel counts (seen → text match → confirmed → agreed) plus result cards with savings and 10% commission. Seller contacts stay gated until payment. Haggle is a labeled simulation until the Telegram session connects. |
| `listing_condition` | Extracts condition flags from listing text in Uzbek, Russian, or English: display/camera/case damage, Face ID issues, iCloud bypass risk, battery %, storage, warranty, box. |
| `price_floor` | Item query (+ optional budget) → the credible market floor: the cheapest realistic price across current listings, with accessories, damaged listings and too-cheap bait excluded. With a budget, returns the gap between budget and floor so the assistant can say honestly whether the budget can work. |
| `risk_check` | Listing fields → buyer-trust risk score 0–100 (low/medium/high) with reason codes (`too_cheap_vs_floor`, `price_far_below_pool_median`, `prepayment_language`, `no_photos_or_stock_photos`, `vague_description`, `new_seller_signals`, `flagged_condition`), plain-language explanations and scam warnings in uz/ru/en. Reasons are only raised from fields actually provided. |
| `commission_quote` | Listing price + agreed price → savings and Savdo's fee (10% of savings, 0 when there are no savings, pay only on success). Demo quote only: no payment is taken through MCP. |

## Remote (hosted on Railway)

Once the Savdo service is deployed, the MCP endpoint is:

```
https://<savdo-service>.up.railway.app/mcp
```

It speaks JSON-RPC 2.0 over HTTP POST (`initialize`, `tools/list`,
`tools/call`, `ping`). The same Railway URL also serves the website:
`/` (search page), `/search?q=...&budget=500`, `/api/search`, `/haggle`, `/health`.

### ChatGPT

Settings → Connectors → Add MCP server (developer mode / custom
connector), URL:

```
https://<savdo-service>.up.railway.app/mcp
```

Then ask: "Find me an iPhone 15 Pro Max under $500 in Tashkent."

### Grok

Add a custom MCP server with the same URL:

```
https://<savdo-service>.up.railway.app/mcp
```

### Claude (remote)

Claude supports remote MCP servers in connectors/settings. Add the
same URL:

```
https://<savdo-service>.up.railway.app/mcp
```

## Local (stdio)

Run the server locally over stdio:

```bash
cd savdo-ai
python3 mcp_server.py
```

### Claude Desktop

Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "savdo-ai": {
      "command": "python3",
      "args": ["/path/to/savdo-ai/mcp_server.py"]
    }
  }
}
```

Restart Claude Desktop, then ask it to search listings or simulate a
haggle. No API keys are needed for search or simulation. Optional
env vars: `UZS_PER_USD` (default 12800), `SAVDO_TG_CHANNELS`
(comma-separated Telegram channel usernames to search),
`GEMINI_API_KEY` (nicer result summaries in the bot flow).

## Example calls

Search:

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_listings","arguments":{"query":"iPhone 15 Pro Max","budget_usd":500,"location":"Tashkent"}}}
```

Run the full structured-request pipeline (Cobalt, deck example):

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"buyer_request_search","arguments":{"category":"car","make":"Chevrolet","model":"Cobalt","year_min":2019,"year_max":2022,"max_mileage_km":80000,"transmission":"automatic","paint":"any","city":"Tashkent","budget_uzs":130000000,"lang":"uz"}}}
```

Simulate a haggle (never offers above $500):

```json
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"haggle_simulate","arguments":{"listing_title":"iPhone 15 Pro Max 256GB","seller_price_usd":530,"max_price_usd":500,"language":"uz"}}}
```

Extract condition from listing text:

```json
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"listing_condition","arguments":{"text":"iPhone 13, ekran singan, battery 84%, quti bor"}}}
```

Response `structuredContent`:

```json
{"damage_flags": ["display"], "condition_notes": ["Display damage", "Battery 84%", "Box and documents"], "battery_pct": 84, "storage_gb": null}
```

Market floor + budget gap:

```json
{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"price_floor","arguments":{"query":"iPhone 15 Pro Max","budget_usd":400,"location":"Tashkent"}}}
```

Response `structuredContent`:

```json
{"query": "iPhone 15 Pro Max", "budget_usd": 400, "budget_uzs": 5120000, "floor_usd": 470.0, "floor_uzs": 6016000, "median_usd": 520.0, "pool_size": 6, "sources": {"olx": 6}, "results_checked": 6, "gap_usd": 70.0, "gap_uzs": 896000, "within_budget": false, "note": "Budget is below the cheapest credible listing by the gap shown; haggling may close part of it, but no credible listing sits at the budget today."}
```

Risk-check one listing:

```json
{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"risk_check","arguments":{"title":"iPhone 15 Pro Max arzon","description":"Oldindan to'lov kerak, karta orqali yuboring","price_usd":180,"floor_usd":450,"median_usd":520,"pool_size":12,"lang":"en"}}}
```

Response `structuredContent`:

```json
{"risk": {"score": 95, "level": "high", "reasons": ["too_cheap_vs_floor", "price_far_below_pool_median", "prepayment_language"]}, "score": 95, "level": "high", "reasons": ["too_cheap_vs_floor", "price_far_below_pool_median", "prepayment_language"], "explanations": ["The price is well below the cheapest credible market price. This is often an installment post or bait: confirm the full price with the seller.", "The price is less than half the median of similar listings. Treat offers this cheap with extra care.", "The seller asks for prepayment. Do not send money before you see and check the item."], "warnings": ["Warning: the seller asks for prepayment. Do not send money until the item is in your hands.", "Warning: the price is far below market. It may be an installment post or bait: confirm the full price."], "damage_flags": [], "condition_notes": ["No damage mentioned"], "battery_pct": null, "storage_gb": null, "price_usd": 180.0, "lang": "en", "note": "Risk is a triage signal from the fields provided, not a verdict on the seller. Reasons are only raised from fields actually present."}
```

Quote the commission on a deal:

```json
{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"commission_quote","arguments":{"listing_price":6400000,"agreed_price":6000000,"currency":"uzs"}}}
```

Response `structuredContent`:

```json
{"currency_in": "uzs", "listing_price_uzs": 6400000, "agreed_price_uzs": 6000000, "savings_uzs": 400000, "commission_uzs": 40000, "savings_usd": 31.25, "commission_usd": 3.12, "commission_rate": 0.1, "buyer_total_uzs": 6040000, "note": "Demo quote: Savdo's fee is 10% of savings, pay only on success; 0 when there are no savings. No payment is taken through MCP."}
```

`commission_quote` also accepts `listing_price_uzs`/`agreed_price_uzs` or
`listing_price_usd`/`agreed_price_usd` instead of the `currency` pair.

## Error shapes

Invalid tool input (missing required field, negative price, non-numeric
value) returns a normal `tools/call` result with `isError: true`, a
human-readable text content, and a structured error object:

```json
{"jsonrpc": "2.0", "id": 6, "result": {"content": [{"type": "text", "text": "Error: title or description is required"}], "structuredContent": {"error": {"code": "invalid_input", "message": "title or description is required", "tool": "risk_check"}}, "isError": true}}
```

Error codes: `invalid_input` (the caller's arguments are wrong),
`tool_error` (the tool failed internally). Unknown tool names and
unknown JSON-RPC methods return JSON-RPC errors instead
(`-32602` / `-32601`).

## Honest limits

- Birbir currently blocks automated requests (HTTP 403); OLX and
  Telegram channels carry the search until that changes.
- `haggle_simulate` is a simulation against a modeled seller. Real
  negotiations run in the Savdo Telegram bot on the buyer's own
  Telegram account once `TELEGRAM_SESSION_STRING` is configured.
- Prices convert at the configured `UZS_PER_USD` rate, not a live FX feed.
