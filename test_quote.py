"""
Smoke test of authentication and a single quote fetch.
Routes to sandbox or production based on TASTYTRADE_USE_SANDBOX in .env.
"""
import asyncio
from apex_mcp.mcp_clients.tastytrade import _is_sandbox, get_quote


async def main():
    env = "SANDBOX (15-min delayed)" if _is_sandbox() else "PRODUCTION (real-time)"
    print(f"Environment: {env}")
    
    quote = await get_quote("SPY")
    print(f"SPY quote: {quote}")


if __name__ == "__main__":
    asyncio.run(main())
