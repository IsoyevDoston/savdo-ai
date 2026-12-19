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

## Honest limits

- Birbir currently blocks automated requests (HTTP 403); OLX and
  Telegram channels carry the search until that changes.
- `haggle_simulate` is a simulation against a modeled seller. Real
  negotiations run in the Savdo Telegram bot on the buyer's own
  Telegram account once `TELEGRAM_SESSION_STRING` is configured.
- Prices convert at the configured `UZS_PER_USD` rate, not a live FX feed.
