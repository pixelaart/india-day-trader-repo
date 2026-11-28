# Dhan and Angel One setup

Paper trade first. Keys live in environment variables or the Claude Desktop config,
never in chat. Set every order tool to "Needs approval" (Claude Desktop >
Customize > Connectors > tool permissions), never "Always allow".

## Order file for `risk` and `ticket` (`$TRADER_DIR/order.json`)
```json
{"symbol":"NIFTY-FUT","segment":"index_future","side":"buy","qty":75,"lot_size":75,
 "entry":24500,"stop":24440,"target":24620,"margin":120000}
```
`segment`: equity | index_future | stock_future | option. Add `"max_loss":5250,
"defined_risk":true` for option spreads or long options. Add `"closing":true` to an exit
(exits are never blocked by day limits).

## Dhan
- Create the access token in Dhan web: Profile > DhanHQ Trading APIs; note the Client ID.
- An official Dhan MCP server (Node 18+) and community Python ones exist. Run the one you
  trust, locally, with DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN in its `env`. Review its code
  first; it can trade your account. Example Claude Desktop entry:
```json
{"mcpServers":{"dhan":{"command":"node","args":["/path/to/dhan-mcp-server/dist/index.js"],
 "env":{"DHAN_ACCESS_TOKEN":"<set locally>","DHAN_CLIENT_ID":"<set locally>"}}}}
```
- Ticket fields used: transactionType, exchangeSegment (NSE_EQ / NSE_FNO), productType
  INTRADAY, orderType, validity, securityId (from `api-scrip-master.csv`), quantity,
  price, triggerPrice; the super-order variant adds targetPrice, stopLossPrice, trailingJump.
- Tokens expire; renew as Dhan documents.

## Angel One (SmartAPI)
- Needs a SmartAPI app (API key, client code, PIN, TOTP). There is no one-click MCP here;
  use a SmartAPI MCP wrapper you have reviewed, or place the ticket manually in the app.
- Ticket fields: variety, tradingsymbol, symboltoken (from `OpenAPIScripMaster.json`),
  transactiontype, exchange (NSE / NFO), ordertype, producttype INTRADAY, duration,
  price, quantity. The stop and target are separate orders placed after the entry fills.

Field names follow each broker's docs as last checked; confirm against the current docs.
