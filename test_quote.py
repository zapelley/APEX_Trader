import asyncio
import os
from tastytrade import Session
from tastytrade.dxfeed import Quote
from tastytrade import DXLinkStreamer


async def main():
    session = Session(
        os.environ["TASTYTRADE_CLIENT_SECRET"],
        os.environ["TASTYTRADE_REFRESH_TOKEN"],
    )
    print("Auth: OK. Session established.")

    async with DXLinkStreamer(session) as streamer:
        await streamer.subscribe(Quote, ["SPY"])
        quote = await asyncio.wait_for(streamer.get_event(Quote), timeout=10)
        print(f"SPY quote: bid={quote.bid_price}, ask={quote.ask_price}")


if __name__ == "__main__":
    asyncio.run(main())
