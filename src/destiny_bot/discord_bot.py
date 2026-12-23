"""Global guild-only Discord commands and isolated image delivery."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

import discord
from discord import app_commands

from . import kyber
from .bungie import parse_bungie_name
from .catalysts import query_catalysts
from .config import load_api_key, load_bot_config, load_weapon_cache_dir
from .errors import QueryError
from .models import CardRecord
from .patterns import query_patterns
from .rendering.catalyst_card import render_catalyst_cards
from .rendering.pattern_card import render_pattern_cards
from .rendering.weapon_cache import WeaponCardCache
from .rendering.weapon_card import WEAPON_CARD_LAYOUT_VERSION, render_weapon_cards
from .rendering.weekly_card import render_weekly_cards
from .weapons import WeaponQuery, parse_weapon_name, query_weapons, weapon_choices
from .weekly import query_weekly

logger = logging.getLogger(__name__)


class DestinyBot(discord.Client):
    def __init__(self, guild_id: int | None = None, *, weapon_cache_dir: Path | None = None):
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        # This ID is only for migrating old guild commands, never for availability.
        self.legacy_guild = discord.Object(id=guild_id) if guild_id else None
        self.weapon_cache = WeaponCardCache(
            weapon_cache_dir if weapon_cache_dir is not None else load_weapon_cache_dir()
        )
        self.tree = app_commands.CommandTree(
            self,
            allowed_contexts=app_commands.AppCommandContext(
                guild=True, dm_channel=False, private_channel=False
            ),
            allowed_installs=app_commands.AppInstallationType(guild=True, user=False),
        )
        self.tree.add_command(catalysts)
        self.tree.add_command(forging)
        self.tree.add_command(weapons)
        self.tree.add_command(weekly)
        self.weekly_task: asyncio.Task[None] | None = None

    async def setup_hook(self) -> None:
        # Register globally before removing the previous guild-only versions.
        # Sync once on startup, rather than each time the Gateway reconnects.
        commands = await self.tree.sync()
        logger.info(
            "已同步 %s 個全域指令：%s",
            len(commands),
            "、".join(command.name for command in commands),
        )
        if self.legacy_guild:
            # Also retire the old health-check command from the test guild.
            names = {command.name for command in self.tree.get_commands()} | {"ping"}
            removed = 0
            try:
                for command in await self.tree.fetch_commands(guild=self.legacy_guild):
                    if command.name in names and command.type == discord.AppCommandType.chat_input:
                        await command.delete()
                        removed += 1
            except discord.HTTPException as exc:
                # A removed/inaccessible old guild must not disable global commands.
                logger.warning("全域同步成功；舊伺服器指令清理未完成：%s", type(exc).__name__)
            else:
                logger.info("已清除舊測試伺服器的 %s 個同名專用指令", removed)

        self.weapon_cache.start()

    async def close(self) -> None:
        try:
            if self.weekly_task:
                self.weekly_task.cancel()
                await asyncio.gather(self.weekly_task, return_exceptions=True)
            await super().close()
        finally:
            await self.weapon_cache.close()

    async def on_ready(self) -> None:
        if self.weekly_task is None or self.weekly_task.done():
            self.weekly_task = asyncio.create_task(kyber.update_loop())
        logger.info(
            "已登入 Discord：%s；所有已加入的伺服器可使用 /鍛造、/催化、/武器、/週報", self.user
        )


async def deliver_cards[Record: CardRecord](
    interaction: discord.Interaction,
    player: str,
    query: Callable[[str, str], Awaitable[list[Record]]],
    render: Callable[[str, Sequence[Record], str], Awaitable[list[Path]]],
    prefix: str,
    label: str,
    *,
    validate: Callable[[str], object] = parse_bungie_name,
) -> None:
    """Share delivery while retaining separate command definitions and cooldowns."""
    await deliver_images(
        interaction,
        lambda api_key: query(player, api_key),
        lambda records, directory: render(player.strip(), records, directory),
        prefix,
        label,
        validate=lambda: validate(player),
    )


async def deliver_images[Payload](
    interaction: discord.Interaction,
    query: Callable[[str], Awaitable[Payload]],
    render: Callable[[Payload, str], Awaitable[list[Path]]],
    prefix: str,
    label: str,
    *,
    validate: Callable[[], object] | None = None,
    caption: Callable[[Payload], str | None] | None = None,
) -> None:
    """Keep each command's files alive until its public upload has finished."""
    if validate is not None:
        try:
            validate()
        except QueryError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
    await interaction.response.defer(thinking=True, ephemeral=False)
    try:
        try:
            api_key = load_api_key()
        except ValueError as exc:
            raise QueryError("尚未設定 BUNGIE_API_KEY，請聯絡管理者。") from exc
        records = await query(api_key)
        # Each interaction owns its files until Discord has consumed the upload.
        with TemporaryDirectory(prefix=f"destiny-{prefix}-") as temporary:
            paths = await render(records, temporary)
            if any(path.stat().st_size > interaction.filesize_limit for path in paths):
                raise QueryError(f"{label}圖片超過此 Discord 互動的附件大小限制，請聯絡管理者。")
            with ExitStack() as files:
                images = [
                    files.enter_context(closing(discord.File(path, filename=path.name)))
                    for path in paths
                ]
                await interaction.edit_original_response(
                    content=caption(records) if caption else None,
                    embed=None,
                    attachments=images,
                    view=None,
                )
    except QueryError as exc:
        await interaction.edit_original_response(content=str(exc))
    except Exception as exc:
        # Never log credentials, HTTP headers, player payloads or browser logs.
        logger.error("%s查詢失敗：%s", label, type(exc).__name__)
        await interaction.edit_original_response(content="查詢失敗，請稍後重試或聯絡管理者。")


@app_commands.command(name="催化", description="查詢玩家的催化劑目標進度")
@app_commands.rename(player="用戶名稱")
@app_commands.describe(player="完整 Bungie 名稱，例如：守護者#1234")
@app_commands.checks.cooldown(1, 15.0, key=lambda i: i.user.id)
async def catalysts(interaction: discord.Interaction, player: str) -> None:
    await deliver_cards(
        interaction, player, query_catalysts, render_catalyst_cards, "catalysts", "催化劑"
    )


async def command_error(
    interaction: discord.Interaction, error: app_commands.AppCommandError
) -> None:
    if isinstance(error, app_commands.CommandOnCooldown):
        await interaction.response.send_message(
            f"請在 {error.retry_after:.0f} 秒後再查詢。", ephemeral=True
        )
    else:
        logger.error("指令失敗：%s", type(error).__name__)
        if not interaction.response.is_done():
            await interaction.response.send_message("指令執行失敗，請稍後重試。", ephemeral=True)


catalysts.error(command_error)


@app_commands.command(name="鍛造", description="依掠奪任務、DLC與賽季查詢鍛造樣式")
@app_commands.rename(player="用戶名稱")
@app_commands.describe(player="完整 Bungie 名稱，例如：守護者#1234")
@app_commands.checks.cooldown(1, 15.0, key=lambda i: i.user.id)
async def forging(interaction: discord.Interaction, player: str) -> None:
    await deliver_cards(
        interaction, player, query_patterns, render_pattern_cards, "forging", "鍛造"
    )


forging.error(command_error)


@app_commands.command(name="武器", description="依武器名稱查詢官方資料、框架與特長池")
@app_commands.rename(weapon_name="武器名稱")
@app_commands.describe(weapon_name="輸入武器名稱直接查詢；指定版本可輸入「名稱 Hash」")
@app_commands.checks.cooldown(1, 15.0, key=lambda i: i.user.id)
async def weapons(interaction: discord.Interaction, weapon_name: str) -> None:
    async def render(result: WeaponQuery, directory: str) -> list[Path]:
        cache = cast(DestinyBot, interaction.client).weapon_cache
        key = (result.weapon["weapon_hash"], result.manifest_version, WEAPON_CARD_LAYOUT_VERSION)
        return await cache.copy_cards(
            key,
            lambda staging: render_weapon_cards(result.weapon["name"], [result.weapon], staging),
            directory,
        )

    await deliver_images(
        interaction,
        lambda api_key: query_weapons(weapon_name, api_key),
        render,
        "weapon",
        "武器",
        validate=lambda: parse_weapon_name(weapon_name),
    )


@weapons.autocomplete("weapon_name")
async def weapon_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    if not current.strip():
        return []
    try:
        async with asyncio.timeout(2.5):
            choices = await asyncio.to_thread(weapon_choices, current)
        return [
            app_commands.Choice(
                name=f"{choice['name'][:45]}｜{choice['source'].removeprefix('來源：')[:22]}｜{choice['weapon_hash']}",
                value=choice["query"],
            )
            for choice in choices[:25]
        ]
    except QueryError, TimeoutError:
        return []


weapons.error(command_error)


@app_commands.command(name="週報", description="查看本週輪換副本、活動目標與蘇爾商品")
@app_commands.checks.cooldown(1, 15.0, key=lambda i: i.user.id)
async def weekly(interaction: discord.Interaction) -> None:
    await deliver_images(
        interaction,
        query_weekly,
        render_weekly_cards,
        "weekly",
        "週報",
        caption=lambda report: (
            f"活動資料來源：Kyber’s Corner <{kyber.URL}>"
            if any(row["source"] == "kyber" for row in report.get("manual_activities", []))
            else None
        ),
    )


weekly.error(command_error)


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        token, guild_id = load_bot_config()
    except ValueError as exc:
        logger.error("%s", exc)
        return 1
    bot = DestinyBot(guild_id)
    try:
        bot.run(token, log_handler=None)
    except discord.LoginFailure:
        logger.error("Discord 登入失敗，請檢查 DISCORD_BOT_TOKEN。")
        return 1
    except discord.HTTPException as exc:
        logger.error(
            "Discord API 請求失敗（HTTP %s）；請確認伺服器 ID、bot 安裝與 applications.commands scope。",
            exc.status,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
