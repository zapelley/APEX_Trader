"""Smoke test of get_options_chain."""
import asyncio
from apex_mcp.mcp_clients.tastytrade import _is_sandbox, get_options_chain, get_expirations


async def main():
    env = "SANDBOX" if _is_sandbox() else "PRODUCTION"
    print(f"Environment: {env}")
    
    # Pick a nearby expiry for SPY
    exps = await get_expirations("SPY")
    if "error" in exps:
        print(f"Could not get expirations: {exps['error']}")
        return
    
    # Find a Regular monthly expiration 20-50 DTE
    target = None
    for exp in exps["expirations"]:
        if exp["expiration_type"] == "Regular" and 20 <= exp["days_to_expiration"] <= 50:
            target = exp
            break
    if target is None:
        target = exps["expirations"][5]  # fallback to 6th nearest
    
    print(f"\nTesting expiry: {target['expiration_date']} ({target['days_to_expiration']} DTE)")
    
    chain = await get_options_chain("SPY", target["expiration_date"], strike_count=10)
    
    if "error" in chain:
        print(f"Error: {chain['error']}")
        return
    
    print(f"Spot: ${chain['spot_price']:.2f}")
    print(f"Strikes returned: {chain['strike_count']}")
    print()
    print(f"{'Strike':>8} | {'C Bid':>7} {'C Ask':>7} {'C Delta':>8} {'C IV':>6} | {'P Bid':>7} {'P Ask':>7} {'P Delta':>8} {'P IV':>6}")
    print("-" * 95)
    for s in chain["strikes"]:
        def fmt(v, w=7, dp=2):
            return f"{v:>{w}.{dp}f}" if v is not None else f"{'—':>{w}}"
        print(
            f"{s['strike_price']:>8.0f} | "
            f"{fmt(s['call']['bid'])} {fmt(s['call']['ask'])} "
            f"{fmt(s['call']['delta'], 8, 3)} {fmt(s['call']['volatility'], 6, 2)} | "
            f"{fmt(s['put']['bid'])} {fmt(s['put']['ask'])} "
            f"{fmt(s['put']['delta'], 8, 3)} {fmt(s['put']['volatility'], 6, 2)}"
        )


if __name__ == "__main__":
    asyncio.run(main())
