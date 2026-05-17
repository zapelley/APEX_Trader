"""Smoke test of get_balance against whichever environment is selected."""
import asyncio
from apex_mcp.mcp_clients.tastytrade import _is_sandbox, get_balance


async def main():
    env = "SANDBOX" if _is_sandbox() else "PRODUCTION"
    print(f"Environment: {env}")
    
    balance = await get_balance()
    print(f"Account: {balance['account_number']}")
    print(f"Cash:    ${balance['cash_balance']:,.2f}")
    print(f"NLV:     ${balance['net_liquidating_value']:,.2f}")
    print(f"BP:      ${balance['equity_buying_power']:,.2f}")
    print(f"Deriv BP:${balance['derivative_buying_power']:,.2f}")


if __name__ == "__main__":
    asyncio.run(main())
