"""Run the Discord bot: python scripts/discord_bot.py."""
from collections import Counter
from contextlib import ExitStack, closing
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import discord
from discord import app_commands
from catalyst_query import QueryError, parse_name, query_catalysts
from run_postman import load_key
from catalyst_card import render_catalyst_cards
from forging_query import query_patterns, exotic_summary
from forging_card import render_forging_cards

ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)


def load_config():
    """Read simple KEY=value settings; environment variables take precedence."""
    settings = {}
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, sep, value = line.partition("=")
            if sep:
                settings[name.strip()] = value.strip().strip("\"'")
    token = os.environ.get("DISCORD_BOT_TOKEN", settings.get("DISCORD_BOT_TOKEN", "")).strip()
    guild = os.environ.get("DISCORD_GUILD_ID", settings.get("DISCORD_GUILD_ID", "")).strip()
    if not token or token.startswith("<"):
        raise ValueError("請在專案 .env 設定 DISCORD_BOT_TOKEN。")
    if guild and (not guild.isascii() or not guild.isdecimal() or not 0 < int(guild) < 2**64):
        raise ValueError("DISCORD_GUILD_ID 若有設定，需為有效的舊測試伺服器 ID。")
    return token, int(guild) if guild else None


class DestinyBot(discord.Client):
    def __init__(self, guild_id: int | None = None):
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        # This ID is only for migrating old guild commands, never for availability.
        self.legacy_guild = discord.Object(id=guild_id) if guild_id else None
        self.tree = app_commands.CommandTree(
            self,
            allowed_contexts=app_commands.AppCommandContext(
                guild=True, dm_channel=False, private_channel=False),
            allowed_installs=app_commands.AppInstallationType(guild=True, user=False))
        self.tree.add_command(ping)
        self.tree.add_command(catalysts)
        self.tree.add_command(forging)

    async def setup_hook(self):
        # Register globally before removing the previous guild-only versions.
        # Sync once on startup, rather than each time the Gateway reconnects.
        commands = await self.tree.sync()
        logger.info("已同步 %s 個全域指令：%s", len(commands),
                    "、".join(command.name for command in commands))
        if self.legacy_guild:
            names = {command.name for command in self.tree.get_commands()}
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

    async def on_ready(self):
        logger.info("已登入 Discord：%s；所有已加入的伺服器可使用 /鍛造、/催化 或 /ping", self.user)


@app_commands.command(name="ping", description="確認機器人是否正常運作")
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message("Pong！機器人正常運作中。", ephemeral=True)



def make_pages(records, categories=None):
    categories = list(categories) if categories is not None else ["動能武器", "能量武器", "威能武器"]
    # Preserve any future official category instead of silently dropping entries.
    categories.extend(sorted({r['category'] for r in records} - set(categories)))
    pages = []
    for category in categories:
        entries = sorted((r for r in records if r['category'] == category), key=lambda r: r['name'])
        sections, current = [], ""
        for row in entries:
            name = discord.utils.escape_markdown(row['name'])
            detail = discord.utils.escape_markdown("；".join(row['objectives']) or "未提供可讀取的目標進度")
            rarity = f"（{row['rarity']}）" if row.get("rarity") else ""
            block = f"**{name}**{rarity}\n{detail}\n\n"
            if current and len(current) + len(block) > 3500:
                sections.append(current)
                current = ""
            # Keep entries together unless a single entry exceeds the page limit.
            while len(block) > 3500:
                sections.append(block[:3500])
                block = block[3500:]
            current += block
        if current:
            sections.append(current)
        if not sections:
            sections = ["本次未取得此分類的可顯示紀錄。"]
        for index, text in enumerate(sections):
            pages.append({'category': category, 'count': len(entries), 'text': text,
                          'number': index + 1, 'total': len(sections)})
    return pages


class CatalystPages(discord.ui.View):
    def __init__(self, owner_id, player, records, *, command="催化"):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.player = player
        self.command = command
        categories = None
        display_records = records
        if command == "鍛造":
            counts = Counter(r["category"] for r in records)
            display_records = [r for r in records
                               if not (counts[r["category"]] == 1 and r["rarity"] == "異域")]
            ordered = sorted(display_records, key=lambda r: (r["categoryOrder"], r["category"]))
            categories = list(dict.fromkeys(r["category"] for r in ordered))
        self.pages = make_pages(display_records, categories=categories)
        if command == "鍛造":
            summary = exotic_summary(records)
            if summary:
                self.pages.extend(make_pages(summary, categories=["異域任務"]))
        self.unlocked_count = sum(r.get("patternUnlocked") is True for r in records)
        self.record_count = len(records)
        self.index = 0
        self.update_buttons()

    def update_buttons(self):
        self.previous.disabled = self.index == 0
        self.next_page.disabled = self.index == len(self.pages) - 1

    def embed(self):
        page = self.pages[self.index]
        title = "鍛造樣式" if self.command == "鍛造" else "催化劑進度"
        embed = discord.Embed(title=f"{title}：{self.player}"[:256],
                              description=f"**{page['category']}：**\n\n{page['text']}", color=0x5865F2)
        note = (f"樣式已解鎖 {self.unlocked_count}/{self.record_count}｜Manifest 配方清單，不保證當週可取得"
                if self.command == "鍛造" else "公開目標紀錄，不代表催化劑取得狀態")
        embed.set_footer(text=f"{page['category']} {page['count']} 項・分類第 {page['number']}/{page['total']} 頁｜總頁數 {self.index + 1}/{len(self.pages)}｜{note}｜按鈕有效 5 分鐘")
        return embed

    async def interaction_check(self, interaction):
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(f"請自行使用 /{self.command} 建立查詢。", ephemeral=True)
        return False

    @discord.ui.button(label="上一頁", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.index = max(0, self.index - 1)
        self.update_buttons()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    @discord.ui.button(label="下一頁", style=discord.ButtonStyle.secondary)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.index = min(len(self.pages) - 1, self.index + 1)
        self.update_buttons()
        await interaction.response.edit_message(embed=self.embed(), view=self)


@app_commands.command(name="催化", description="查詢玩家的催化劑目標進度")
@app_commands.rename(player="用戶名稱")
@app_commands.describe(player="完整 Bungie 名稱，例如：守護者#1234")
@app_commands.checks.cooldown(1, 15.0, key=lambda i: i.user.id)
async def catalysts(interaction: discord.Interaction, player: str):
    try:
        parse_name(player)
    except QueryError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return
    await interaction.response.defer(thinking=True, ephemeral=False)
    try:
        try:
            api_key = load_key()
        except ValueError:
            raise QueryError("尚未設定 BUNGIE_API_KEY，請聯絡管理者。")
        records = await query_catalysts(player, api_key)
        # A unique directory per interaction prevents cross-player file reuse.
        # Discord has consumed the upload before this context removes the files.
        with TemporaryDirectory(prefix="destiny-catalysts-") as temporary:
            image_paths = await render_catalyst_cards(player.strip(), records, temporary)
            if any(path.stat().st_size > interaction.filesize_limit for path in image_paths):
                raise QueryError("催化劑圖片超過此 Discord 互動的附件大小限制，請聯絡管理者。")
            with ExitStack() as files:
                images = [files.enter_context(closing(discord.File(path, filename=path.name)))
                          for path in image_paths]
                await interaction.edit_original_response(
                    content=None, embed=None, attachments=images, view=None)
    except QueryError as exc:
        await interaction.edit_original_response(content=str(exc))
    except Exception as exc:
        # Log only the exception type, never tokens, headers or player responses.
        logger.error("催化劑查詢失敗：%s", type(exc).__name__)
        await interaction.edit_original_response(content="查詢失敗，請稍後重試或聯絡管理者。")


@catalysts.error
async def catalyst_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandOnCooldown):
        await interaction.response.send_message(f"請在 {error.retry_after:.0f} 秒後再查詢。", ephemeral=True)
    else:
        logger.error("催化指令失敗：%s", type(error).__name__)
        if not interaction.response.is_done():
            await interaction.response.send_message("指令執行失敗，請稍後重試。", ephemeral=True)



@app_commands.command(name="鍛造", description="依掠奪任務、DLC與賽季查詢鍛造樣式")
@app_commands.rename(player="用戶名稱")
@app_commands.describe(player="完整 Bungie 名稱，例如：守護者#1234")
@app_commands.checks.cooldown(1, 15.0, key=lambda i: i.user.id)
async def forging(interaction: discord.Interaction, player: str):
    try:
        parse_name(player)
    except QueryError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return
    await interaction.response.defer(thinking=True, ephemeral=False)
    try:
        try:
            api_key = load_key()
        except ValueError:
            raise QueryError("尚未設定 BUNGIE_API_KEY，請聯絡管理者。")
        records = await query_patterns(player, api_key)
        with TemporaryDirectory(prefix="destiny-forging-") as temporary:
            paths = await render_forging_cards(player.strip(), records, temporary)
            if any(path.stat().st_size > interaction.filesize_limit for path in paths):
                raise QueryError("鍛造圖片超過此 Discord 互動的附件大小限制，請聯絡管理者。")
            with ExitStack() as files:
                images = [files.enter_context(closing(discord.File(path, filename=path.name)))
                          for path in paths]
                await interaction.edit_original_response(
                    content=None, embed=None, attachments=images, view=None)
    except QueryError as exc:
        await interaction.edit_original_response(content=str(exc))
    except Exception as exc:
        logger.error("鍛造查詢失敗：%s", type(exc).__name__)
        await interaction.edit_original_response(content="查詢失敗，請稍後重試或聯絡管理者。")


@forging.error
async def forging_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    await catalyst_error(interaction, error)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        token, guild_id = load_config()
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
        logger.error("Discord API 請求失敗（HTTP %s）；請確認伺服器 ID、bot 安裝與 applications.commands scope。", exc.status)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
