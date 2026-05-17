"""Smoke test of get_positions."""
import asyncio
from apex_mcp.mcp_clients.tastytrade import _is_sandbox, get_positions


async def main():
    env = "SANDBOX" if _is_sandbox() else "PRODUCTION"
    print(f"Environment: {env}")
    
    result = await get_positions()
    print(f"Account: {result['account_number']}")
    print(f"Open positions: {result['position_count']}")
    for p in result['positions']:
        direction = "LONG" if p['quantity_direction'] == 'Long' else "SHORT"
        print(f"  {direction} {p['quantity']} {p['symbol']} ({p['instrument_type']})")


if __name__ == "__main__":
    asyncio.run(main())
