"""Public API boundaries without credentials or network traffic."""

import unittest
from unittest.mock import AsyncMock, Mock, patch

from destiny_bot import bungie
from destiny_bot.errors import QueryError


class AccountTests(unittest.TestCase):
    def test_name_requires_ascii_code_and_preserves_leading_zeroes(self):
        self.assertEqual(bungie.parse_bungie_name(" 玩家#0007 "), ("玩家", 7))
        for value in ("玩家", "#1234", "玩家#１２３４", "玩家#123", "玩家#12345"):
            with self.subTest(value=value), self.assertRaises(QueryError):
                bungie.parse_bungie_name(value)

    def test_cross_save_selects_only_active_profile_and_deduplicates(self):
        active = {"membershipType": 3, "membershipId": "steam", "crossSaveOverride": 3}
        inactive = {"membershipType": 1, "membershipId": "xbox", "crossSaveOverride": 3}
        self.assertEqual(bungie.select_profile([inactive, active, active]), active)
        for profiles in ([], [inactive], [active, {"membershipType": 2, "membershipId": "ps"}]):
            with self.subTest(profiles=profiles), self.assertRaises(QueryError):
                bungie.select_profile(profiles)


class PublicQueryTests(unittest.IsolatedAsyncioTestCase):
    async def test_profile_identity_is_checked_before_processing_player_data(self):
        reader = Mock(return_value=["result"])
        selected = {"membershipType": 3, "membershipId": "123", "crossSaveOverride": 3}
        for returned_id in ("123", "wrong"):
            reader.reset_mock()
            profile = {"profile": {"data": {"userInfo": {"membershipId": returned_id}}}}
            with patch.object(
                bungie,
                "request",
                new=AsyncMock(
                    side_effect=[
                        {"version": "test"},
                        [selected],
                        profile,
                    ]
                ),
            ) as request:
                if returned_id == "123":
                    self.assertEqual(
                        await bungie.query_records("玩家#1234", "test", (100, 900), reader),
                        ["result"],
                    )
                    reader.assert_called_once_with(profile, "test")
                    self.assertIn("?components=100,900", request.await_args.args[2])
                else:
                    with self.assertRaisesRegex(QueryError, "帳號"):
                        await bungie.query_records("玩家#1234", "test", (100, 900), reader)
                    reader.assert_not_called()

    async def test_http_and_bungie_failures_have_safe_messages(self):
        for status, body, message in (
            (429, {}, "過於頻繁"),
            (503, {}, "HTTP 503"),
            (200, {"ErrorCode": 2, "Message": "private upstream detail"}, "無法完成"),
            (200, {"ErrorCode": 1}, "格式異常"),
        ):
            response = Mock(status=status, json=AsyncMock(return_value=body))
            context = Mock(
                __aenter__=AsyncMock(return_value=response), __aexit__=AsyncMock(return_value=False)
            )
            session = Mock(request=Mock(return_value=context))
            with (
                self.subTest(status=status, body=body),
                self.assertRaisesRegex(QueryError, message) as error,
            ):
                await bungie.request(session, "GET", "Destiny2/Manifest/")
            self.assertNotIn("private upstream detail", str(error.exception))
