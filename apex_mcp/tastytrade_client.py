"""
Tastytrade client wrapper.

Owns:
- Authentication (loading credentials, creating Session)
- Data-fetching helpers (get_quote, etc.)
- Environment switching (prod vs sandbox via TASTYTRADE_USE_SANDBOX)

Does NOT know about:
- MCP protocol
- How tools are exposed to Claude
"""

import os
import asyncio
from typing import Optional
from dotenv import load_dotenv
from tastytrade import Session, DXLinkStreamer
from tastytrade.dxfeed import Quote

load_dotenv()

# Module-level cache for the Session
_session: Optional[Session] = None


def _is_sandbox() -> bool:
    """Read TASTYTRADE_USE_SANDBOX env var. Returns True only for explicit 'true'."""
    return os.environ.get("TASTYTRADE_USE_SANDBOX", "false").lower() == "true"


def get_session() -> Session:
    """
    Return a cached, authenticated Tastytrade Session.
    
    Reads TASTYTRADE_USE_SANDBOX to decide which credentials to use.
    When sandbox=true, also passes is_test=True to the SDK so it routes
    requests to api.cert.tastyworks.com instead of the production endpoint.
    """
    global _session
    if _session is None:
        sandbox = _is_sandbox()
        prefix = "TASTYTRADE_SANDBOX_" if sandbox else "TASTYTRADE_PROD_"
        secret_var = f"{prefix}CLIENT_SECRET"
        token_var = f"{prefix}REFRESH_TOKEN"
        
        try:
            client_secret = os.environ[secret_var]
            refresh_token = os.environ[token_var]
        except KeyError as e:
            env_label = "sandbox" if sandbox else "production"
            raise KeyError(
                f"Missing required environment variable: {e}. "
                f"Running in {env_label} mode — set {secret_var} and "
                f"{token_var} in your .env file or shell environment."
            )
        
        _session = Session(
            client_secret,
            refresh_token,
            is_test=sandbox,
        )
    return _session


async def get_quote(ticker: str, timeout_seconds: float = 5.0) -> dict:
    """
    Fetch a real-time quote for a single ticker.
    
    Note: in sandbox mode, quotes are 15-minute delayed (per Tastytrade).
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
