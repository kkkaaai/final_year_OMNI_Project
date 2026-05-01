# mcp-weather — example MCP server for OMNI

A 30-line MCP server with one canned tool. Serves as:
- A connection target for smoke-testing the OMNI integrations flow
- A reference for devs writing their own OMNI integrations

## Run

```bash
cd examples/mcp-weather
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python server.py               # listens on http://127.0.0.1:9000/mcp
```

## Connect in OMNI

In the OMNI dashboard (`dashboard/`, on `http://localhost:3000`):

1. Log in
2. Open **Integrations** → **Add integration**
3. Name: `Weather demo` · URL: `http://127.0.0.1:9000/mcp` · Auth: `none`
4. Save — status flips to **active** with 1 tool discovered

Now ask your OMNI "what's the weather in berlin?" — Claude calls the tool,
gets the canned answer, and replies in the chat.

## Build your own

Replace `get_current_weather` with anything — a `list_linear_tickets` that
queries Linear's API, a `send_email` that drafts via Gmail, a
`search_my_notes` over a personal vector store. The MCP server is whatever
you want. Claude only sees the names, descriptions, and input schemas.
