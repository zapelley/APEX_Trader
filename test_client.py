"""Quick smoke test of the new tastytrade_client module."""
import asyncio
from apex_mcp.mcp_clients.tastytrade import get_quote


async def main():
    quote = await get_quote("SPY")
    print(f"SPY quote: {quote}")


if __name__ == "__main__":
    asyncio.run(main())
