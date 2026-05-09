"""
Tastytrade client wrapper.

Owns:
- Authentication (loading credentials, creating Session)
- Data-fetching helpers (get_quote, etc.)

Does NOT know about:
- MCP protocol
- How tools are exposed to Claude

This separation lets us swap data sources later without touching tool code.
"""

import os
import asyncio
from typing import Optional
from dotenv import load_dotenv
from tastytrade import Session, DXLinkStreamer
from tastytrade.dxfeed import Quote

# Load environment variables from .env file at import time
load_dotenv()

# Module-level cache for the Session — we only want to create one per
# process. Tastytrade auth has rate limits and the Session manages its own
# token refresh internally, so reusing one is the right pattern.
_session: Optional[Session] = None


def get_session() -> Session:
    """
    Return a cached, authenticated Tastytrade Session.
    Creates the session on first call; returns the same instance on subsequent calls.
    
    Raises KeyError if required env vars aren't set, with a helpful message.
    """
    global _session
    if _session is None:
        try:
            client_secret = os.environ["TASTYTRADE_CLIENT_SECRET"]
            refresh_token = os.environ["TASTYTRADE_REFRESH_TOKEN"]
        except KeyError as e:
            raise KeyError(
                f"Missing required environment variable: {e}. "
                "Set TASTYTRADE_CLIENT_SECRET and TASTYTRADE_REFRESH_TOKEN "
                "in your .env file or shell environment."
            )
        _session = Session(client_secret, refresh_token)
    return _session


async def get_quote(ticker: str, timeout_seconds: float = 5.0) -> dict:
    """
    Fetch a real-time quote for a single ticker.
    
    Args:
        ticker: Symbol to quote (e.g. "SPY", "NVDA"). Case-insensitive.
        timeout_seconds: How long to wait for the quote before giving up.
    
    Returns:
        dict with keys: ticker, bid, ask, mid (computed), spread (computed)
    
    Raises:
        asyncio.TimeoutError: if no quote arrives within the timeout
        Exception: any underlying Tastytrade SDK error is propagated
    """
    ticker = ticker.upper().strip()
    session = get_session()
    
    async with DXLinkStreamer(session) as streamer:
        await streamer.subscribe(Quote, [ticker])
        quote = await asyncio.wait_for(
            streamer.get_event(Quote),
            timeout=timeout_seconds,
        )
    
    bid = float(quote.bid_price) if quote.bid_price else None
    ask = float(quote.ask_price) if quote.ask_price else None
    mid = (bid + ask) / 2 if bid and ask else None
    spread = (ask - bid) if bid and ask else None
    
    return {
        "ticker": ticker,
        "bid": bid,
        "ask": ask,
        "mid": mid,
        "spread": spread,
    }
