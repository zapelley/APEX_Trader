"""
APEX Tastytrade MCP Server.

Exposes Tastytrade market data as MCP tools that Claude can call.

Run locally for development:
    mcp dev apex_mcp/server.py

Run as a standalone process:
    python -m apex_mcp.server
"""

from mcp.server.fastmcp import FastMCP
from apex_mcp.tastytrade_client import (
    get_quote as fetch_quote,
    get_balance as fetch_balance,
)


# Create the MCP server. The name appears in Claude's UI when the
# connector is enabled.
mcp = FastMCP("apex-trading")


@mcp.tool()
async def get_quote(ticker: str) -> dict:
    """
    Fetch a real-time quote for a stock or ETF ticker.
    
    Returns bid, ask, mid (midpoint), and spread (ask - bid).
    Use this when you need current pricing for a position you're
    considering, or to verify a price before recommending a trade.
    
    Args:
        ticker: Stock or ETF symbol (e.g. "SPY", "NVDA", "AAPL").
                Case-insensitive.
    
    Returns:
        dict with keys:
            ticker: the symbol queried (uppercased)
            bid: highest current buy price
            ask: lowest current sell price
            mid: midpoint of bid and ask
            spread: ask minus bid (lower = more liquid)
    """
    try:
        return await fetch_quote(ticker)
    except Exception as e:
        # Return a structured error rather than raising — Claude can
        # then decide what to do (retry, ask the user, give up).
        return {
            "error": str(e),
            "ticker": ticker.upper().strip(),
        }

@mcp.tool()
async def get_balance() -> dict:
    """
    Get the current account balance: cash, buying power, and net liquidating value.
    
    Use this to know how much capital is available before recommending a trade,
    and to verify the account state matches the APEX Tracker. Returns the first
    account on the user's session — multi-account selection is not supported in v1.
    
    Returns:
        dict with: account_number, cash_balance, net_liquidating_value,
        equity_buying_power, derivative_buying_power, maintenance_requirement
    """
    try:
        return await fetch_balance()
    except Exception as e:
        return {"error": str(e)}

if __name__ == "__main__":
    mcp.run()
