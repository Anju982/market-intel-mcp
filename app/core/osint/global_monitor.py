import logging
import os
import uuid
from datetime import datetime, timedelta, timezone

import aiohttp

logger = logging.getLogger(__name__)


def _ensure_parenthesized_or_query(query: str) -> str:
    """GDELT rejects OR'd terms that aren't parenthesized, with a plain-text
    (non-JSON) 200 response: "Queries containing OR'd terms must be
    surrounded by ()." Wrap bare OR queries so that error can't happen."""
    if " OR " in query and not (query.startswith("(") and query.endswith(")")):
        return f"({query})"
    return query


class GlobalMonitor:
    """
    Connectors for GDELT and ACLED to track global conflict and instability.
    """

    def __init__(self, acled_api_key: str | None = None):
        self.acled_api_key = acled_api_key or os.getenv("ACLED_API_KEY")
        self.gdelt_base_url = "https://api.gdeltproject.org/api/v2/summary/summary"
        self.acled_base_url = "https://api.acleddata.com/acled/read"
        self._session: aiohttp.ClientSession | None = None
        # Source name -> "ok", "failed" or "not_configured", for the last fetches.
        self.status: dict[str, str] = {}

    def _record(self, source: str, state: str) -> None:
        # One successful request is enough to count the source as available.
        if self.status.get(source) != "ok":
            self.status[source] = state

    async def get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def fetch_gdelt_signals(self, query: str = "conflict OR protest OR military", top_n: int = 10) -> list[dict]:
        """
        GDELT Doc API — fetches recent high-impact events.
        """
        query = _ensure_parenthesized_or_query(query)

        url = "https://api.gdeltproject.org/api/v2/doc/doc"
        params = {"query": query, "mode": "artlist", "maxrecords": top_n, "format": "json", "timespan": "4h"}

        session = await self.get_session()
        try:
            async with session.get(url, params=params, timeout=15) as resp:
                resp.raise_for_status()
                data = await resp.json()
                articles = data.get("articles", [])

            signals = []
            for article in articles:
                signals.append(
                    {
                        "id": str(uuid.uuid4()),
                        "source": "gdelt",
                        "signal_type": "conflict_event",
                        "region": article.get("sourcecountry", "global").lower().replace(" ", "_"),
                        "keywords": [article.get("title", "")[:60]],
                        "velocity_pct": 0.0,
                        "threat_points": 40,
                        "raw_snippet": article.get("title", "")[:200],
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
                    }
                )
            self._record("gdelt", "ok")
            return signals
        except Exception as e:
            logger.error(f"GDELT Doc API error: {e}")
            self._record("gdelt", "failed")
            return []

    async def fetch_acled_signals(self, region: str = "Middle East", days_back: int = 1) -> list[dict]:
        """
        ACLED API — fetches recent political violence and protest events.
        """
        api_key = self.acled_api_key
        email = os.getenv("ACLED_EMAIL")
        if not api_key or not email:
            logger.warning("ACLED credentials missing. Skipping signal fetch.")
            self._record("acled", "not_configured")
            return []

        from datetime import date

        since = (date.today() - timedelta(days=days_back)).isoformat()

        params = {
            "key": api_key,
            "email": email,
            "region": region,
            "event_date": since,
            "event_date_where": ">=",
            "limit": 20,
            "fields": "event_date|event_type|country|location|fatalities|notes",
            "format": "json",
        }

        session = await self.get_session()
        try:
            async with session.get(self.acled_base_url, params=params, timeout=15) as resp:
                resp.raise_for_status()
                data = await resp.json()
                events = data.get("data", [])

            signals = []
            for ev in events:
                fatalities = int(ev.get("fatalities", 0))
                threat_pts = min(100, 20 + fatalities * 3)
                signals.append(
                    {
                        "id": str(uuid.uuid4()),
                        "source": "acled",
                        "signal_type": "conflict_event",
                        "region": ev.get("country", "unknown").lower().replace(" ", "_"),
                        "keywords": [ev.get("event_type", "")],
                        "velocity_pct": 0.0,
                        "threat_points": threat_pts,
                        "raw_snippet": f"{ev.get('event_type')} in {ev.get('location')}, {ev.get('country')}: {ev.get('notes', '')[:120]}",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
                    }
                )
            self._record("acled", "ok")
            return signals
        except Exception as e:
            logger.error(f"ACLED signal fetch error: {e}")
            self._record("acled", "failed")
            return []

    async def fetch_gdelt_alerts(
        self, query: str = "instability OR protest OR conflict", hours: int = 24
    ) -> list[dict]:
        """
        Fetches recent alerts from GDELT Summary API.
        """
        params = {"query": query, "mode": "artlist", "format": "json", "timespan": f"{hours}h", "maxrows": 10}

        session = await self.get_session()
        try:
            async with session.get(self.gdelt_base_url, params=params, timeout=10) as response:
                if response.status != 200:
                    logger.error(f"GDELT API error: {response.status}")
                    return []

                data = await response.json()
                articles = data.get("articles", [])

                results = []
                for art in articles:
                    results.append(
                        {
                            "source": "GDELT",
                            "title": art.get("title"),
                            "url": art.get("url"),
                            "published_at": art.get("date"),
                            "relevance": 1.0,  # Base relevance
                        }
                    )
                return results
        except Exception as e:
            logger.error(f"Failed to fetch GDELT alerts: {e}")
            return []

    async def fetch_acled_events(self, region: str = "South Asia", limit: int = 5) -> list[dict]:
        """
        Fetches recent conflict events from ACLED.
        Requires ACLED_API_KEY.
        """
        if not self.acled_api_key:
            logger.warning("ACLED_API_KEY not found. Skipping ACLED fetch.")
            return []

        acled_email = os.getenv("ACLED_EMAIL")
        if not acled_email:
            logger.warning("ACLED_EMAIL not found. Mandatory parameter missing. Skipping ACLED fetch.")
            return []

        params = {
            "key": self.acled_api_key,
            "email": acled_email,
            "region": region,
            "limit": limit,
            "sort_by": "event_date",
            "sort_dir": "desc",
        }

        session = await self.get_session()
        try:
            async with session.get(self.acled_base_url, params=params, timeout=10) as response:
                if response.status != 200:
                    logger.error(f"ACLED API error: {response.status}")
                    return []

                data = await response.json()
                events = data.get("data", [])

                results = []
                for event in events:
                    results.append(
                        {
                            "source": "ACLED",
                            "type": event.get("event_type"),
                            "location": event.get("location"),
                            "description": event.get("notes"),
                            "date": event.get("event_date"),
                            "fatalities": int(event.get("fatalities", 0)),
                        }
                    )
                return results
        except Exception as e:
            logger.error(f"Failed to fetch ACLED events: {e}")
            return []
