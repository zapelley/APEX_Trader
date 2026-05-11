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
    get_positions as fetch_positions,
    get_iv_rank as fetch_iv_rank,
    get_expirations as fetch_expirations,
    get_options_chain as fetch_options_chain,
    get_option_quote as fetch_option_quote,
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

@mcp.tool()
async def get_positions() -> dict:
    """
    Get all currently open positions in the account.
    
    Use this to verify what positions exist before recommending changes,
    to cross-reference against the APEX Tracker (which can drift if a
    trade was logged in one place but not the other), or to assess
    current exposure when sizing new trades.
    
    Returns:
        dict with account_number, position_count, and a list of positions.
        Each position includes symbol, instrument_type (Equity/Equity Option/
        Future/etc.), underlying_symbol, quantity, quantity_direction (Long/
        Short), average_open_price, close_price, multiplier, and realized_day_gain.
    """
    try:
        return await fetch_positions()
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
async def get_iv_rank(ticker: str) -> dict:
    """
    Get implied volatility rank and percentile for a ticker.
    
    All values returned on a 0-100 scale. IV rank scales current IV against
    the past 52-week range. High IV rank (>50) means options are expensive
    relative to recent history (favors selling premium / credit strategies).
    Low IV rank (<30) means options are cheap (favors buying / debit strategies).
    
    Use this when sizing options trades, deciding between debit/credit
    strategies, or cross-referencing against NB5's sector IV thresholds.
    
    Args:
        ticker: stock or ETF symbol (e.g. "SPY", "NVDA")
    
    Returns:
        dict with iv_rank, iv_percentile, implied_volatility (all 0-100),
        liquidity_rank, beta
    """
    try:
        return await fetch_iv_rank(ticker)
    except Exception as e:
        return {"error": str(e), "ticker": ticker.upper().strip()}

@mcp.tool()
async def get_expirations(ticker: str) -> dict:
    """
    Get available options expirations for a ticker.
    
    Use this BEFORE get_options_chain to pick which expiry to query.
    Returns expiry date, days to expiration, type (Weekly/Regular/Quarterly),
    and number of available strikes for each expiration.
    
    For most APEX trades, you want a regular monthly expiration 30-60 days
    out (favors theta), or a weekly expiration if trading a specific catalyst.
    
    Args:
        ticker: stock or ETF symbol (e.g. "SPY", "NVDA")
    
    Returns:
        dict with ticker, shares_per_contract, and a sorted list of expirations
        (soonest first) each containing date, DTE, type, and strike count.
    """
    try:
        return await fetch_expirations(ticker)
    except Exception as e:
        return {"error": str(e), "ticker": ticker.upper().strip()}

@mcp.tool()
async def get_expirations(ticker: str) -> dict:
    """
    Get available options expirations for a ticker.
    
    Use this BEFORE get_options_chain to pick which expiry to query.
    Returns expiry date, days to expiration, type (Weekly/Regular/Quarterly),
    and number of available strikes for each expiration.
    
    For most APEX trades, prefer a Regular monthly expiration 30-60 days
    out (favors theta capture), or a Weekly expiration if trading a specific
    catalyst window. Avoid 0-3 DTE expirations unless explicitly day-trading.
    
    Args:
        ticker: stock or ETF symbol (e.g. "SPY", "NVDA")
    
    Returns:
        dict with ticker, shares_per_contract, and a sorted list of expirations
        (soonest first) each with date, DTE, type, and strike count.
    """
    try:
        return await fetch_expirations(ticker)
    except Exception as e:
        return {"error": str(e), "ticker": ticker.upper().strip()}


@mcp.tool()
async def get_options_chain(
    ticker: str,
    expiry: str,
    strike_count: int = 20,
    moneyness_range: float = 0.20,
) -> dict:
    """
    Get the options chain for one ticker and expiry with live quotes and Greeks.
    
    Returns the N strikes nearest to spot, filtered to within +/- moneyness_range
    of spot price. Each strike includes call and put bid/ask/volatility/delta.
    Strikes without quotes within the timeout return None for missing fields.
    
    Call get_expirations FIRST to pick a valid expiry, then call this with
    that expiry's ISO date string.
    
    Args:
        ticker: stock or ETF symbol (e.g. "SPY")
        expiry: ISO date string (e.g. "2026-06-19"). Must match an actual
            expiration from get_expirations().
        strike_count: number of strikes to return, centered on spot.
            Default 20 (10 above, 10 below).
        moneyness_range: filter strikes to within this fraction of spot.
            Default 0.20 (+/- 20%). Increase for more strikes; decrease for
            tighter ATM view.
    
    Returns:
        dict with ticker, expiry, days_to_expiration, spot_price, strike_count,
        and strikes list. Each strike has strike_price, call dict, put dict.
        Each call/put dict has bid, ask, volatility (IV as 0-1 fraction), delta.
    """
    try:
        return await fetch_options_chain(
            ticker, expiry,
            strike_count=strike_count,
            moneyness_range=moneyness_range,
        )
    except Exception as e:
        return {
            "error": str(e),
            "ticker": ticker.upper().strip(),
            "expiry": expiry,
        }

@mcp.tool()
async def get_option_quote(
    ticker: str,
    expiry: str,
    strike: float,
    option_type: str,
) -> dict:
    """
    Get a quote for a single specific options contract.
    
    Use when you already know the exact contract you want to query — for
    example, verifying current premium on an existing position before
    a stop-loss exit, or checking a specific strike Claude recommended
    earlier. For exploring multiple strikes, use get_options_chain.
    
    Args:
        ticker: underlying symbol (e.g. "NVDA")
        expiry: ISO date string (e.g. "2026-06-19"). Must match a real expiry.
        strike: strike price as a number (e.g. 180 for the $180 strike)
        option_type: "call" or "put" (case-insensitive)
    
    Returns:
        dict with ticker, expiry, strike, option_type, bid, ask, mid, spread,
        volatility (IV as 0-1 fraction), delta. Any field may be None if
        quotes weren't available within the timeout.
    """
    try:
        return await fetch_option_quote(ticker, expiry, strike, option_type)
    except Exception as e:
        return {
            "error": str(e),
            "ticker": ticker.upper().strip(),
            "expiry": expiry,
            "strike": strike,
            "option_type": option_type,
        }

if __name__ == "__main__":
    mcp.run()
