import asyncio
import json
from datetime import datetime

import httpx

from .config import ADGUARD_BASE

_ws_clients: set = set()
_last_q_time: datetime | None = None


_BLOCKED_REASONS = frozenset([
    "FilteredBlackList",
    "FilteredSafeBrowsing",
    "FilteredParentalControl",
    "FilteredSafeSearch",
])


def _parse_time(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


async def get_pihole_stats(http_client: httpx.AsyncClient) -> dict | None:
    try:
        stats_resp, status_resp, filter_resp = await asyncio.gather(
            http_client.get(f"{ADGUARD_BASE}/stats"),
            http_client.get(f"{ADGUARD_BASE}/status"),
            http_client.get(f"{ADGUARD_BASE}/filtering/status"),
        )
        if stats_resp.status_code != 200 or status_resp.status_code != 200:
            return None

        stats  = stats_resp.json()
        status = status_resp.json()

        queries = stats.get("num_dns_queries", 0)
        blocked = (
            stats.get("num_blocked_filtering", 0)
            + stats.get("num_replaced_safebrowsing", 0)
            + stats.get("num_replaced_parental", 0)
        )
        percent = round(blocked / queries * 100, 1) if queries > 0 else 0.0

        gravity = 0
        if filter_resp.status_code == 200:
            for f in filter_resp.json().get("filters", []):
                gravity += f.get("rules_count", 0)

        return {
            "queries":     queries,
            "blocked":     blocked,
            "percent":     percent,
            "gravity":     gravity,
            "blocking":    status.get("protection_enabled"),
            "block_timer": None,
        }
    except Exception:
        return None


async def toggle_blocking(http_client: httpx.AsyncClient, enable: bool, timer: int | None = None) -> dict:
    try:
        # AdGuard duration is in milliseconds; incoming timer (from Pi-hole convention) is seconds
        duration = (timer * 1000) if (timer and not enable) else 0
        resp = await http_client.post(
            f"{ADGUARD_BASE}/protection",
            content=json.dumps({"enabled": enable, "duration": duration}),
            headers={"Content-Type": "application/json"},
        )
        if resp.status_code != 200:
            return {"error": f"status {resp.status_code}"}
        return {"blocking": enable}
    except Exception as e:
        return {"error": str(e)}


async def trigger_gravity_update(http_client: httpx.AsyncClient) -> dict:
    try:
        resp = await http_client.post(
            f"{ADGUARD_BASE}/filtering/refresh",
            content=json.dumps({"whitelist": False}),
            headers={"Content-Type": "application/json"},
            timeout=10.0,
        )
        if resp.status_code not in (200, 202):
            return {"error": f"status {resp.status_code}"}
        data = resp.json()
        return {"ok": True, "updated": data.get("updated", 0)}
    except httpx.TimeoutException:
        return {"error": "timeout"}
    except Exception as e:
        return {"error": str(e)}


async def _broadcast(events: list[dict]) -> None:
    if not events or not _ws_clients:
        return
    payload = json.dumps(events)
    for q in list(_ws_clients):
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            try:
                q.put_nowait(None)
            except asyncio.QueueFull:
                pass
            _ws_clients.discard(q)


def add_ws_client(q: asyncio.Queue) -> None:
    _ws_clients.add(q)


def remove_ws_client(q: asyncio.Queue) -> None:
    _ws_clients.discard(q)


async def drop_session(http_client: httpx.AsyncClient) -> None:  # no-op; Basic Auth has no session
    pass


def reset_watermark() -> None:
    global _last_q_time
    _last_q_time = None


async def query_poller(http_client: httpx.AsyncClient) -> None:
    global _last_q_time
    while True:
        await asyncio.sleep(0.5)
        if not _ws_clients:
            continue
        try:
            resp = await http_client.get(
                f"{ADGUARD_BASE}/querylog?limit=50",
                timeout=1.5,
            )
            if resp.status_code != 200:
                continue

            queries = resp.json().get("data") or []
            if not queries:
                continue

            # Queries are sorted newest-first; initialise watermark on first poll
            if _last_q_time is None:
                _last_q_time = _parse_time(queries[0]["time"])
                continue

            new_qs = [q for q in queries if _parse_time(q["time"]) > _last_q_time]
            if not new_qs:
                continue

            _last_q_time = _parse_time(new_qs[0]["time"])

            events: list[dict] = []
            for q in new_qs[:20]:
                reason     = q.get("reason", "")
                is_blocked = reason in _BLOCKED_REASONS
                is_cache   = q.get("cached", False)
                source     = "blocked" if is_blocked else ("cache" if is_cache else "upstream")
                events.append({
                    "domain": q.get("question", {}).get("name", "unknown"),
                    "status": "blocked" if is_blocked else "allowed",
                    "source": source,
                    "client": q.get("client", ""),
                })
            await _broadcast(events)

        except asyncio.CancelledError:
            raise
        except Exception:
            pass
