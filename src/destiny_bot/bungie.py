"""Public Bungie requests, account selection and query deadlines."""

import asyncio
from collections.abc import Callable, Sequence

import aiohttp

from .errors import QueryError
from .models import JsonObject

API_URL = "https://www.bungie.net/Platform/"


async def query_public_weekly[Report](
    api_key: str,
    read_report: Callable[[JsonObject, str, JsonObject | None], Report],
) -> Report:
    """Read public milestones and vendor sales without a player account."""
    try:
        async with asyncio.timeout(90):
            async with aiohttp.ClientSession(
                headers={"X-API-Key": api_key}, timeout=aiohttp.ClientTimeout(total=25)
            ) as session:
                manifest = await request(session, "GET", "Destiny2/Manifest/")
                milestones = await request(session, "GET", "Destiny2/Milestones/")
                if (
                    not isinstance(manifest, dict)
                    or not isinstance(manifest.get("version"), str)
                    or not manifest["version"]
                    or not isinstance(milestones, dict)
                ):
                    raise QueryError("Bungie 回應格式異常，請稍後重試。")
                # A vendor outage must not discard otherwise valid activities.
                try:
                    vendors = await request(session, "GET", "Destiny2/Vendors/?components=400,402")
                    if not isinstance(vendors, dict):
                        vendors = None
                except (
                    QueryError,
                    aiohttp.ClientError,
                    TimeoutError,
                    ValueError,
                    KeyError,
                    TypeError,
                ):
                    vendors = None
                return await asyncio.to_thread(
                    read_report, milestones, manifest["version"], vendors
                )
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        raise QueryError("查詢逾時或 Bungie 回應異常，請稍後重試。") from exc


def parse_bungie_name(value: str) -> tuple[str, int]:
    name, separator, code = value.strip().rpartition("#")
    if (
        not separator
        or not name.strip()
        or len(code) != 4
        or not code.isascii()
        or not code.isdecimal()
    ):
        raise QueryError("請輸入完整 Bungie 名稱，例如：守護者#1234。")
    return name.strip(), int(code)


def select_profile(profiles: Sequence[JsonObject]) -> JsonObject:
    active = {
        (profile["membershipType"], profile["membershipId"]): profile
        for profile in profiles
        if not profile.get("crossSaveOverride")
        or profile["membershipType"] == profile["crossSaveOverride"]
    }
    if not active:
        raise QueryError("找不到這位玩家的有效 Destiny 2 帳號，請檢查名稱與四位數字。")
    if len(active) != 1:
        raise QueryError("此玩家有多個未啟用 Cross Save 的平台帳號，目前無法唯一選定查詢帳號。")
    return next(iter(active.values()))


async def request(
    session: aiohttp.ClientSession, method: str, path: str, **kwargs
) -> JsonObject | list[JsonObject]:
    async with session.request(method, API_URL + path, **kwargs) as response:
        if response.status == 429:
            raise QueryError("Bungie 查詢過於頻繁，請稍後重試。")
        if response.status != 200:
            raise QueryError(f"Bungie 暫時無法提供資料（HTTP {response.status}）。")
        body = await response.json()
        if not isinstance(body, dict) or body.get("ErrorCode") != 1:
            raise QueryError("Bungie 無法完成查詢，可能正在維護或資料不允許公開讀取。")
        if not isinstance(body.get("Response"), (dict, list)):
            raise QueryError("Bungie 回應格式異常，請稍後重試。")
        return body["Response"]


async def query_records[Record](
    value: str,
    api_key: str,
    components: Sequence[int],
    read_records: Callable[[JsonObject, str], list[Record]],
) -> list[Record]:
    """Keep player data local to this call and include SQLite work in the deadline."""
    name, code = parse_bungie_name(value)
    try:
        async with asyncio.timeout(90):
            async with aiohttp.ClientSession(
                headers={"X-API-Key": api_key}, timeout=aiohttp.ClientTimeout(total=25)
            ) as session:
                manifest = await request(session, "GET", "Destiny2/Manifest/")
                matches = await request(
                    session,
                    "POST",
                    "Destiny2/SearchDestinyPlayerByBungieName/-1/",
                    json={"displayName": name, "displayNameCode": code},
                )
                if not isinstance(manifest, dict) or not isinstance(matches, list):
                    raise QueryError("Bungie 回應格式異常，請稍後重試。")
                selected = select_profile(matches)
                component_ids = ",".join(str(component) for component in components)
                profile = await request(
                    session,
                    "GET",
                    f"Destiny2/{selected['membershipType']}/Profile/{selected['membershipId']}/"
                    f"?components={component_ids}",
                )
                if not isinstance(profile, dict):
                    raise QueryError("Bungie 回應格式異常，請稍後重試。")
                identity = ((profile.get("profile") or {}).get("data") or {}).get("userInfo", {})
                if identity.get("membershipId") != selected["membershipId"]:
                    raise QueryError("無法確認回傳資料的帳號，請稍後重試。")
                return await asyncio.to_thread(read_records, profile, manifest["version"])
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        raise QueryError("查詢逾時或 Bungie 回應異常，請稍後重試。") from exc


async def query_manifest[Record](
    value: str,
    api_key: str,
    read_records: Callable[[str, str], list[Record]],
) -> list[Record]:
    """Version-check a static query without requesting any player account data."""
    try:
        async with asyncio.timeout(90):
            async with aiohttp.ClientSession(
                headers={"X-API-Key": api_key}, timeout=aiohttp.ClientTimeout(total=25)
            ) as session:
                manifest = await request(session, "GET", "Destiny2/Manifest/")
                if not isinstance(manifest, dict) or not isinstance(manifest.get("version"), str):
                    raise QueryError("Bungie 回應格式異常，請稍後重試。")
                return await asyncio.to_thread(read_records, value, manifest["version"])
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        raise QueryError("查詢逾時或 Bungie 回應異常，請稍後重試。") from exc
