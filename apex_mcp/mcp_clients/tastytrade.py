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
from tastytrade.instruments import NestedOptionChain
from tastytrade.metrics import get_market_metrics
from tastytrade.dxfeed import Quote, Greeks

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
async def get_expirations(ticker: str) -> dict:
    """
    Fetch all available options expirations for a ticker.
    
    Returns expiry metadata Claude can use to pick the right expiry
    before calling get_options_chain.
    
    Args:
        ticker: stock or ETF symbol (e.g. "SPY", "NVDA"). Case-insensitive.
    
    Returns:
        dict with:
            ticker
            underlying_symbol: same as ticker (verified canonical form)
            shares_per_contract: usually 100, sometimes different for special cases
            expirations: list of dicts with:
                expiration_date (ISO date string)
                days_to_expiration
                expiration_type (Regular / Weekly / Quarterly)
                settlement_type
                strike_count: how many strikes available at this expiry
    """
    ticker = ticker.upper().strip()
    session = get_session()
    chains = await NestedOptionChain.get(session, ticker)
    if not chains:
        return {
            "ticker": ticker,
            "error": f"No options chain found for {ticker}. Ticker may not have listed options.",
        }
    chain = chains[0]
    expirations = []
    for exp in chain.expirations:
        expirations.append({
            "expiration_date": exp.expiration_date.isoformat(),
            "days_to_expiration": exp.days_to_expiration,
            "expiration_type": exp.expiration_type,
            "settlement_type": exp.settlement_type,
            "strike_count": len(exp.strikes),
        })
    expirations.sort(key=lambda e: e["days_to_expiration"])
    return {
        "ticker": ticker,
        "underlying_symbol": chain.underlying_symbol,
        "shares_per_contract": chain.shares_per_contract,
        "expirations": expirations,
    }
async def get_options_chain(
    ticker: str,
    expiry: str,
    strike_count: int = 20,
    moneyness_range: float = 0.20,
    timeout_seconds: float = 8.0,
) -> dict:
    """
    Fetch the options chain for one ticker and expiry, with live quotes
    and Greeks for strikes near the money.
    
    Args:
        ticker: stock or ETF symbol (e.g. "SPY"). Case-insensitive.
        expiry: ISO date string (e.g. "2026-06-19"). Must be a valid
            expiry from get_expirations(); won't auto-fallback.
        strike_count: max number of strikes to return, centered on spot.
            Default 20 (10 above, 10 below). Set higher for wide views.
        moneyness_range: filter strikes to within +/- this fraction of spot.
            Default 0.20 = within +/-20% of spot. Cuts noise from deep OTM/ITM
            strikes that rarely matter.
        timeout_seconds: max time to wait for all quotes to arrive.
            Default 8s. Strikes without quotes by timeout return None values.
    
    Returns:
        dict with:
            ticker, expiry, days_to_expiration
            spot_price: current underlying price (mid of bid/ask)
            strike_count: how many strikes actually returned
            strikes: list of strike dicts, each with:
                strike_price
                call: {bid, ask, volatility, delta} (any may be None)
                put:  {bid, ask, volatility, delta} (any may be None)
    """
    from datetime import date
    ticker = ticker.upper().strip()
    
    # Parse expiry input
    try:
        target_expiry = date.fromisoformat(expiry)
    except ValueError:
        return {
            "ticker": ticker,
            "error": f"Invalid expiry format: {expiry!r}. Use ISO date like '2026-06-19'.",
        }
    
    session = get_session()
    
    # Step 1: get current spot price
    spot_quote = await get_quote(ticker)
    if spot_quote.get("mid") is None:
        return {
            "ticker": ticker,
            "error": f"Could not get spot price for {ticker}.",
        }
    spot = spot_quote["mid"]
    
    # Step 2: get chain structure
    chains = await NestedOptionChain.get(session, ticker)
    if not chains:
        return {
            "ticker": ticker,
            "error": f"No options chain for {ticker}.",
        }
    chain = chains[0]
    
    # Step 3: find the matching expiration
    matching_exp = None
    for exp in chain.expirations:
        if exp.expiration_date == target_expiry:
            matching_exp = exp
            break
    if matching_exp is None:
        available = sorted(
            e.expiration_date.isoformat() for e in chain.expirations
        )[:10]
        return {
            "ticker": ticker,
            "error": (
                f"No expiry found for {expiry}. "
                f"Use get_expirations() to see options. "
                f"Nearest available: {available}"
            ),
        }
    
    # Step 4: filter strikes by moneyness, take N nearest to spot
    min_strike = spot * (1 - moneyness_range)
    max_strike = spot * (1 + moneyness_range)
    in_range = [
        s for s in matching_exp.strikes
        if min_strike <= float(s.strike_price) <= max_strike
    ]
    in_range.sort(key=lambda s: abs(float(s.strike_price) - spot))
    selected = in_range[:strike_count]
    selected.sort(key=lambda s: float(s.strike_price))
    
    if not selected:
        return {
            "ticker": ticker,
            "expiry": expiry,
            "error": (
                f"No strikes within +/-{moneyness_range:.0%} of spot ${spot:.2f}."
            ),
        }
    
    # Step 5: collect symbols for streamer subscription
    symbols = []
    symbol_to_strike = {}
    for strike in selected:
        symbols.append(strike.call_streamer_symbol)
        symbols.append(strike.put_streamer_symbol)
        symbol_to_strike[strike.call_streamer_symbol] = ("call", float(strike.strike_price))
        symbol_to_strike[strike.put_streamer_symbol] = ("put", float(strike.strike_price))
    
    # Step 6: subscribe and collect Quote + Greeks events
    quotes_by_symbol = {}
    greeks_by_symbol = {}
    expected_quote_count = len(symbols)
    expected_greeks_count = len(symbols)
    
    async def collect_events(streamer):
        """Pull events until we have everything or timeout fires."""
        async for event in streamer.listen(Quote):
            if event.event_symbol in symbol_to_strike:
                quotes_by_symbol[event.event_symbol] = event
                if (
                    len(quotes_by_symbol) >= expected_quote_count
                    and len(greeks_by_symbol) >= expected_greeks_count
                ):
                    return
    
    async def collect_greeks(streamer):
        async for event in streamer.listen(Greeks):
            if event.event_symbol in symbol_to_strike:
                greeks_by_symbol[event.event_symbol] = event
                if (
                    len(quotes_by_symbol) >= expected_quote_count
                    and len(greeks_by_symbol) >= expected_greeks_count
                ):
                    return
    
    async with DXLinkStreamer(session) as streamer:
        await streamer.subscribe(Quote, symbols)
        await streamer.subscribe(Greeks, symbols)
        try:
            await asyncio.wait_for(
                asyncio.gather(
                    collect_events(streamer),
                    collect_greeks(streamer),
                ),
                timeout=timeout_seconds,
            )
        except asyncio.TimeoutError:
            pass  # Return whatever we collected; missing strikes get None
    
    # Step 7: assemble response
    def _safe_float(v):
        return float(v) if v is not None else None
    
    strikes_out = []
    for strike in selected:
        call_q = quotes_by_symbol.get(strike.call_streamer_symbol)
        call_g = greeks_by_symbol.get(strike.call_streamer_symbol)
        put_q = quotes_by_symbol.get(strike.put_streamer_symbol)
        put_g = greeks_by_symbol.get(strike.put_streamer_symbol)
        
        strikes_out.append({
            "strike_price": float(strike.strike_price),
            "call": {
                "bid": _safe_float(call_q.bid_price) if call_q else None,
                "ask": _safe_float(call_q.ask_price) if call_q else None,
                "volatility": _safe_float(call_g.volatility) if call_g else None,
                "delta": _safe_float(call_g.delta) if call_g else None,
            },
            "put": {
                "bid": _safe_float(put_q.bid_price) if put_q else None,
                "ask": _safe_float(put_q.ask_price) if put_q else None,
                "volatility": _safe_float(put_g.volatility) if put_g else None,
                "delta": _safe_float(put_g.delta) if put_g else None,
            },
        })
    
    return {
        "ticker": ticker,
        "expiry": expiry,
        "days_to_expiration": matching_exp.days_to_expiration,
        "spot_price": spot,
        "strike_count": len(strikes_out),
        "strikes": strikes_out,
    }


async def get_option_quote(
    ticker: str,
    expiry: str,
    strike: float,
    option_type: str,
    timeout_seconds: float = 5.0,
) -> dict:
    """
    Fetch a quote for one specific options contract.
    
    Args:
        ticker: underlying symbol (e.g. "NVDA")
        expiry: ISO date string (e.g. "2026-06-19")
        strike: strike price as a number (e.g. 180)
        option_type: "call" or "put" (case-insensitive)
        timeout_seconds: max wait for quote and Greeks events
    
    Returns:
        dict with: ticker, expiry, strike, option_type, bid, ask, mid,
        spread, volatility (0-1 fraction), delta
    """
    from datetime import date
    
    ticker = ticker.upper().strip()
    option_type = option_type.lower().strip()
    if option_type not in ("call", "put"):
        return {
            "error": f"option_type must be 'call' or 'put', got {option_type!r}.",
            "ticker": ticker,
        }
    
    try:
        target_expiry = date.fromisoformat(expiry)
    except ValueError:
        return {
            "error": f"Invalid expiry format: {expiry!r}. Use ISO date like '2026-06-19'.",
            "ticker": ticker,
        }
    
    session = get_session()
    chains = await NestedOptionChain.get(session, ticker)
    if not chains:
        return {"error": f"No options chain for {ticker}.", "ticker": ticker}
    chain = chains[0]
    
    matching_exp = None
    for exp in chain.expirations:
        if exp.expiration_date == target_expiry:
            matching_exp = exp
            break
    if matching_exp is None:
        return {
            "error": f"No expiry {expiry} for {ticker}. Use get_expirations() to see available.",
            "ticker": ticker,
        }
    
    matching_strike = None
    for s in matching_exp.strikes:
        if abs(float(s.strike_price) - strike) < 0.001:
            matching_strike = s
            break
    if matching_strike is None:
        available_strikes = sorted({float(s.strike_price) for s in matching_exp.strikes})
        return {
            "error": f"Strike {strike} not found for {ticker} {expiry}. "
                     f"Nearest available: {available_strikes[:5]}",
            "ticker": ticker,
        }
    
    streamer_symbol = (
        matching_strike.call_streamer_symbol if option_type == "call"
        else matching_strike.put_streamer_symbol
    )
    
    quote_event = None
    greeks_event = None
    
    async def collect_quote(streamer):
        nonlocal quote_event
        async for event in streamer.listen(Quote):
            if event.event_symbol == streamer_symbol:
                quote_event = event
                if greeks_event is not None:
                    return
    
    async def collect_greeks(streamer):
        nonlocal greeks_event
        async for event in streamer.listen(Greeks):
            if event.event_symbol == streamer_symbol:
                greeks_event = event
                if quote_event is not None:
                    return
    
    async with DXLinkStreamer(session) as streamer:
        await streamer.subscribe(Quote, [streamer_symbol])
        await streamer.subscribe(Greeks, [streamer_symbol])
        try:
            await asyncio.wait_for(
                asyncio.gather(collect_quote(streamer), collect_greeks(streamer)),
                timeout=timeout_seconds,
            )
        except asyncio.TimeoutError:
            pass
    
    bid = float(quote_event.bid_price) if quote_event and quote_event.bid_price else None
    ask = float(quote_event.ask_price) if quote_event and quote_event.ask_price else None
    mid = (bid + ask) / 2 if bid and ask else None
    spread = (ask - bid) if bid and ask else None
    volatility = float(greeks_event.volatility) if greeks_event else None
    delta = float(greeks_event.delta) if greeks_event else None
    
    return {
        "ticker": ticker,
        "expiry": expiry,
        "strike": strike,
        "option_type": option_type,
        "bid": bid,
        "ask": ask,
        "mid": mid,
        "spread": spread,
        "volatility": volatility,
        "delta": delta,
    }
