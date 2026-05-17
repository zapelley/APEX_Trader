"""Smoke test of get_expirations."""
import asyncio
from apex_mcp.mcp_clients.tastytrade import _is_sandbox, get_expirations


async def main():
    env = "SANDBOX" if _is_sandbox() else "PRODUCTION"
    print(f"Environment: {env}")
    
    result = await get_expirations("SPY")
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    
    print(f"Ticker: {result['ticker']}")
    print(f"Shares per contract: {result['shares_per_contract']}")
    print(f"Total expirations: {len(result['expirations'])}")
    print()
    print("Nearest 10 expirations:")
    for exp in result['expirations'][:10]:
        print(
            f"  {exp['expiration_date']} | "
            f"{exp['days_to_expiration']:>3}d | "
            f"{exp['expiration_type']:<10} | "
            f"{exp['strike_count']:>3} strikes"
        )


if __name__ == "__main__":
    asyncio.run(main())
