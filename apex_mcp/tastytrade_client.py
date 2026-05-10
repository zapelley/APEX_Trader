"""
Tastytrade client wrapper.

Owns:
- Authentication (loading credentials, creating Session)
- Data-fetching helpers (get_quote, get_balance, etc.)
- Environment switching (prod vs sandbox via TASTYTRADE_USE_SANDBOX)
"""

import os
import asyncio
from typing import Optional
from dotenv import load_dotenv
from tastytrade import Session, DXLinkStreamer, Account
from tastytrade.metrics import get_market_metrics
from tastytrade.dxfeed import Quote

load_dotenv()

_session: Optional[Session] = None


def _is_sandbox() -> bool:
    """True only if TASTYTRADE_USE_SANDBOX is set to 'true' (case-insensitive)."""
    return os.environ.get("TASTYTRADE_USE_SANDBOX", "false").lower() == "true"


def get_session() -> Session:
    """
    Return a cached, authenticated Tastytrade Session.
    Routes to sandbox or production based on TASTYTRADE_USE_SANDBOX.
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
                f"{token_var} in your .env file."
            )
        _session = Session(client_secret, refresh_token, is_test=sandbox)
    return _session


async def get_quote(ticker: str, timeout_seconds: float = 5.0) -> dict:
    """Fetch a real-time quote (or 15-min delayed in sandbox)."""
    ticker = ticker.upper().strip()
    session = get_session()
    async with DXLinkStreamer(session) as streamer:
        await streamer.subscribe(Quote, [ticker])
        quote = await asyncio.wait_for(
            streamer.get_event(Quote), timeout=timeout_seconds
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


async def get_balance() -> dict:
    """
    Fetch current account balance: cash, buying power, NLV.
    
    For users with multiple accounts, this returns the first one. v1
    doesn't support account selection — out of scope.
    """
    session = get_session()
    accounts = await Account.get(session)
    if not accounts:
        raise RuntimeError("No accounts found for this session.")
    account = accounts[0]
    balance = await account.get_balances(session)
    return {
        "account_number": account.account_number,
        "cash_balance": float(balance.cash_balance),
        "net_liquidating_value": float(balance.net_liquidating_value),
        "equity_buying_power": float(balance.equity_buying_power),
        "derivative_buying_power": float(balance.derivative_buying_power),
        "maintenance_requirement": float(balance.maintenance_requirement),
    }
async def get_positions() -> dict:
    """
    Fetch all open positions in the account.
    
    Returns:
        dict with:
            account_number: the account these positions belong to
            position_count: number of open positions
            positions: list of position dicts, each with:
                symbol, instrument_type, quantity, quantity_direction,
                average_open_price, close_price, unrealized_day_gain,
                multiplier
    """
    session = get_session()
    accounts = await Account.get(session)
    if not accounts:
        raise RuntimeError("No accounts found for this session.")
    account = accounts[0]
    raw_positions = await account.get_positions(session)
    
    positions = []
    for p in raw_positions:
        positions.append({
            "symbol": p.symbol,
            "instrument_type": str(p.instrument_type.value) if p.instrument_type else None,
            "underlying_symbol": p.underlying_symbol,
            "quantity": float(p.quantity),
            "quantity_direction": p.quantity_direction,
            "average_open_price": float(p.average_open_price) if p.average_open_price else None,
            "close_price": float(p.close_price) if p.close_price else None,
            "multiplier": p.multiplier,
            "realized_day_gain": float(p.realized_day_gain) if p.realized_day_gain else 0.0,
        })
    
    return {
        "account_number": account.account_number,
        "position_count": len(positions),
        "positions": positions,
    }

async def get_iv_rank(ticker: str) -> dict:
    """
    Fetch implied volatility rank and percentile for a ticker.
    
    All values are returned on a 0-100 scale (e.g., iv_rank=38.4 means
    current IV is at the 38th percentile of the past 52 weeks).
    
    IV rank uses the TOS methodology (the primary one Tastytrade exposes
    in their UI). High IV rank (>50) means options are expensive relative
    to recent history (favors selling premium). Low IV rank (<30) means
    options are cheap (favors buying).
    
    Args:
        ticker: stock symbol (e.g. "SPY", "AAPL"). Case-insensitive.
    
    Returns:
        dict with: ticker, iv_rank, iv_percentile, implied_volatility,
        liquidity_rank, beta
    """
    ticker = ticker.upper().strip()
    session = get_session()
    metrics = await get_market_metrics(session, [ticker])
    if not metrics:
        return {
            "ticker": ticker,
            "error": "No market metrics found for this ticker.",
        }
    m = metrics[0]
    return {
        "ticker": ticker,
        "iv_rank": float(m.tos_implied_volatility_index_rank) * 100 if m.tos_implied_volatility_index_rank is not None else None,
        "iv_percentile": float(m.implied_volatility_percentile) * 100 if m.implied_volatility_percentile is not None else None,
        "implied_volatility": float(m.implied_volatility_index) * 100 if m.implied_volatility_index is not None else None,
        "liquidity_rank": float(m.liquidity_rank) if m.liquidity_rank is not None else None,
        "beta": float(m.beta) if m.beta is not None else None,
    }
