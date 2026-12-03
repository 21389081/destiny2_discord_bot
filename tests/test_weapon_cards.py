"""Weapon markup safety, public delivery, selection, and temporary-file ownership."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

from destiny_bot import discord_bot
from destiny_bot.errors import QueryError
from destiny_bot.models import WeaponRecord
from destiny_bot.rendering.weapon_card import build_weapon_markup, render_weapon_cards

ICON = "/common/destiny2_content/icons/abcdef.png"


def weapon_record() -> WeaponRecord:
    return WeaponRecord(
        weapon_hash=123,
        name="測試武器",
        english_name=None,
        weapon_type="脈衝步槍",
        rarity="傳說",
        source="來源：測試活動",
        icon_path=ICON,
        version_number=1,
        versions=[
            {"version_number": 1, "weapon_hash": 123, "source": "來源：測試活動"},
            {"version_number": 2, "weapon_hash": 456, "source": "未提供"},
        ],
        slot="動能武器",
        damage_type="縈絲傷害",
        damage_icon_path=ICON,
        ammo_type="特殊彈藥",
        ammo_icon_path="/img/destiny_content/ammo_types/special.png",
        frame={"perk_hash": 1, "name": "測試框架", "description": "測試描述", "icon_path": ICON},
        flavor_text="測試風味文字",
        stats=[
            {"stat_hash": 1, "name": "零數值", "value": 0, "maximum": 100},
            {"stat_hash": 2, "name": "未知數值", "value": None, "maximum": 100},
        ],
        quick_stats=[],
        perk_columns=[
            {
                "name": name,
                "known": True,
                "perks": [
                    {
                        "perk_hash": index,
                        "name": f"特長 {index}",
                        "description": "",
                        "icon_path": ICON,
                    }
                ],
            }
            for index, name in enumerate(("發射器", "彈匣", "特長一", "特長二", "本源特長"), 1)
        ],
        image_paths=[ICON, "/img/destiny_content/ammo_types/special.png"],
    )


class WeaponMarkupTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirmed_layout_and_unknown_zero_have_no_footer_or_notes(self):
        markup = build_weapon_markup("123", [weapon_record()], {})
        self.assertIn('class="card weapon-card"', markup)
        self.assertLess(markup.index("測試活動"), markup.index('class="classification"'))
        headings = [
            markup.index(f"<h3>{name}")
            for name in ("發射器", "彈匣", "特長一", "特長二", "本源特長")
        ]
        self.assertEqual(headings, sorted(headings))
        self.assertIn('<span class="stat-value">0</span>', markup)
        self.assertIn('<span class="stat-value">—</span>', markup)
        self.assertIn('class="weapon-avatar"', markup)
        self.assertIn("#版本1", markup)
        self.assertIn("Hash 123", markup)
        self.assertIn("#版本2", markup)
        self.assertIn("Hash 456", markup)
        self.assertIn('class="weapon-version selected" aria-current="true"', markup)
        self.assertNotIn("weapon-art", markup)
        self.assertNotIn("<footer", markup)
        self.assertNotIn("pool-note", markup)
        self.assertNotIn("組合使用率", markup)

    async def test_dynamic_html_is_escaped_once_and_only_inline_images_are_used(self):
        record = weapon_record()
        record["name"] = '<script>alert("x")</script>{{styles}}'
        record["source"] = '<img src="https://example.com">'
        record["frame"]["description"] = "<b>框架</b>"
        record["perk_columns"][0]["perks"][0]["name"] = "<svg>"
        image = "data:image/png;base64,aGVsbG8="
        markup = build_weapon_markup(
            "123", [record], {ICON: image, record["ammo_icon_path"]: image}
        )
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)
        self.assertIn("{{styles}}", markup)
        self.assertIn("&lt;b&gt;框架&lt;/b&gt;", markup)
        self.assertIn("&lt;svg&gt;", markup)
        self.assertIn('class="weapon-icon" src="data:image/png;base64,', markup)
        self.assertIn('class="ammo-icon" src="data:image/png;base64,', markup)
        self.assertNotIn('<img src="https://', markup)
        self.assertIn("default-src 'none'", markup)

    async def test_incomplete_pool_does_not_claim_a_known_empty_pool(self):
        record = weapon_record()
        record["perk_columns"][0].update(perks=[], known=False)
        markup = build_weapon_markup("123", [record], {})
        self.assertIn("未完整提供", markup)
        self.assertNotIn("0 項", markup)

    async def test_explicit_version_keeps_full_list_and_marks_the_selected_hash(self):
        record = weapon_record()
        record["weapon_hash"] = 456
        record["version_number"] = 2
        markup = build_weapon_markup("測試武器 456", [record], {})
        self.assertIn("#版本1", markup)
        self.assertIn("#版本2", markup)
        selected = markup.split('class="weapon-version selected" aria-current="true">', 1)[1].split(
            "</div>", 1
        )[0]
        self.assertIn("#版本2", selected)
        self.assertIn("Hash 456", selected)

    async def test_ambiguous_or_empty_records_fail_before_image_loading(self):
        with patch("destiny_bot.rendering.browser.load_icons", new=AsyncMock()) as load:
            for records in ([], [weapon_record(), weapon_record()]):
                with self.assertRaises(QueryError):
                    await render_weapon_cards("測試", records, ".")
            load.assert_not_awaited()


class WeaponCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.bot = await self.enterAsyncContext(
            discord_bot.DestinyBot(weapon_cache_dir=Path(directory))
        )

    def interaction(self):
        return Mock(
            client=self.bot,
            response=Mock(defer=AsyncMock(), send_message=AsyncMock()),
            edit_original_response=AsyncMock(),
            filesize_limit=100000,
        )

    async def test_weapon_name_needs_no_bungie_account_and_upload_is_public_then_cleaned(self):
        interaction = self.interaction()
        created, uploaded, streams = [], [], []

        async def render(value, records, directory):
            self.assertEqual(value, "測試武器")
            path = Path(directory) / "weapon-1.png"
            path.write_bytes(b"png")
            created.append(path)
            return [path]

        async def upload(**kwargs):
            self.assertEqual(kwargs["attachments"][0].filename, "weapon-1.png")
            streams.extend(file.fp for file in kwargs["attachments"])
            uploaded.extend(Path(stream.name) for stream in streams)
            self.assertTrue(all(path.exists() for path in uploaded))
            self.assertTrue(all(not stream.closed for stream in streams))

        interaction.edit_original_response.side_effect = upload
        with (
            patch.object(discord_bot, "load_api_key", return_value="test-key"),
            patch.object(
                discord_bot,
                "query_weapons",
                new=AsyncMock(return_value=discord_bot.WeaponQuery(weapon_record(), "test")),
            ) as query,
            patch.object(discord_bot, "render_weapon_cards", side_effect=render),
        ):
            await discord_bot.weapons.callback(interaction, "測試武器")
        query.assert_awaited_once_with("測試武器", "test-key")
        interaction.response.defer.assert_awaited_once_with(thinking=True, ephemeral=False)
        self.assertTrue(all(stream.closed for stream in streams))
        self.assertFalse(uploaded[0].parent.exists())
        self.assertFalse(created[0].parent.exists())

    async def test_empty_input_and_query_errors_do_not_render(self):
        for value, error in (("", None), ("測試武器", QueryError("請選擇版本"))):
            interaction = self.interaction()
            with (
                patch.object(discord_bot, "load_api_key", return_value="test-key"),
                patch.object(
                    discord_bot, "query_weapons", new=AsyncMock(side_effect=error)
                ) as query,
                patch.object(discord_bot, "render_weapon_cards", new=AsyncMock()) as render,
            ):
                await discord_bot.weapons.callback(interaction, value)
                if not value:
                    query.assert_not_awaited()
                    interaction.response.send_message.assert_awaited_once()
                else:
                    interaction.edit_original_response.assert_awaited_once_with(
                        content="請選擇版本"
                    )
                render.assert_not_awaited()

    async def test_oversized_weapon_attachment_is_not_uploaded_and_is_cleaned(self):
        interaction = self.interaction()
        interaction.filesize_limit = 1
        created = []

        async def render(value, records, directory):
            path = Path(directory) / "weapon-1.png"
            path.write_bytes(b"too large")
            created.append(path)
            return [path]

        with (
            patch.object(discord_bot, "load_api_key", return_value="test-key"),
            patch.object(
                discord_bot,
                "query_weapons",
                new=AsyncMock(return_value=discord_bot.WeaponQuery(weapon_record(), "test")),
            ),
            patch.object(discord_bot, "render_weapon_cards", side_effect=render),
        ):
            await discord_bot.weapons.callback(interaction, "測試武器")
        self.assertIn(
            "附件大小限制", interaction.edit_original_response.await_args.kwargs["content"]
        )
        self.assertFalse(created[0].parent.exists())

    async def test_autocomplete_returns_bounded_distinct_hash_values_and_fails_closed(self):
        choices = [
            {
                "weapon_hash": h,
                "name": "測試武器" * 30,
                "source": "來源：測試來源" * 30,
                "query": f"測試武器{h}",
            }
            for h in range(1, 30)
        ]
        with patch.object(discord_bot, "weapon_choices", return_value=choices):
            result = await discord_bot.weapon_autocomplete(Mock(), "測試")
        self.assertEqual(len(result), 25)
        self.assertEqual(
            [choice.value for choice in result], [f"測試武器{h}" for h in range(1, 26)]
        )
        self.assertTrue(all(len(choice.name) <= 100 for choice in result))
        with patch.object(discord_bot, "weapon_choices", side_effect=QueryError("缺少 Manifest")):
            self.assertEqual(await discord_bot.weapon_autocomplete(Mock(), "測試"), [])
        with patch.object(discord_bot, "weapon_choices") as search:
            self.assertEqual(await discord_bot.weapon_autocomplete(Mock(), " "), [])
            search.assert_not_called()
