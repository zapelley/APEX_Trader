"""Smoke test of get_iv_rank."""
import asyncio
from apex_mcp.mcp_clients.tastytrade import _is_sandbox, get_iv_rank


async def main():
    env = "SANDBOX" if _is_sandbox() else "PRODUCTION"
    print(f"Environment: {env}")
    
    for ticker in ["SPY", "NVDA", "TSLA"]:
        result = await get_iv_rank(ticker)
        if "error" in result:
            print(f"{ticker}: ERROR — {result['error']}")
        else:
            iv = result['implied_volatility']
            iv_rank = result['iv_rank']
            iv_pct = result['iv_percentile']
            print(f"{ticker}: IV={iv:.1f}% | IV Rank={iv_rank:.1f} | IV Pct={iv_pct:.1f}")


if __name__ == "__main__":
    asyncio.run(main())
