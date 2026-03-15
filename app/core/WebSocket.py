import asyncio
import json
import logging
from typing import Optional
import websockets

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class WebSocketManager:
    """
    Fetches a single real-time trade update for a given ticker on demand.
    Connects to Finnhub, waits for the first trade message, then disconnects.
    """

    def __init__(self, FINNHUB_TOKEN: str):
        self.FINNHUB_TOKEN = FINNHUB_TOKEN
        self.ws_url = f"wss://ws.finnhub.io?token={self.FINNHUB_TOKEN}"

    async def fetch(
        self,
        symbol: str,
        timeout: float = 10.0,
    ) -> Optional[dict]:
        """
        Connects to Finnhub, subscribes to `symbol`, and returns the first
        trade payload received, or None if timeout / error occurs.

        Returned dict shape:
            {
                "symbol": str,
                "price": float,
                "volume": float,
                "ts_ms": int,
            }
        """
        if not self.FINNHUB_TOKEN:
            logger.error("[WS] FINNHUB_TOKEN is not set")
            return None

        try:
            async with websockets.connect(self.ws_url) as ws:
                logger.info(f"[WS] Connected — subscribing to {symbol}")
                await ws.send(json.dumps({"type": "subscribe", "symbol": symbol}))

                async def _read():
                    async for raw in ws:
                        data = json.loads(raw)

                        if data.get("type") == "trade":
                            trades = data.get("data", [])
                            if trades:
                                t = trades[-1]  # most recent tick in the batch
                                return {
                                    "symbol": t.get("s", symbol),
                                    "price": float(t.get("p", 0)),
                                    "volume": float(t.get("v", 0)),
                                    "ts_ms": int(t.get("t", 0)),
                                }

                        elif data.get("type") == "error":
                            err_msg = data.get("msg", "Unknown API error")
                            logger.error(f"[WS] API error for {symbol}: {err_msg}")
                            return None

                return await asyncio.wait_for(_read(), timeout=timeout)

        except asyncio.TimeoutError:
            logger.warning(f"[WS] Timed out waiting for trade data on {symbol}")
            return None
        except Exception as e:
            logger.error(f"[WS] Unexpected error: {e}")
            return None