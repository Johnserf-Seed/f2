# path: tests/test_pagination_page_numbers.py

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from f2.apps.douyin import handler as douyin_handler
from f2.apps.tiktok import handler as tiktok_handler
from f2.apps.twitter import handler as twitter_handler

KWARGS = {
    "headers": {"User-Agent": "f2-test", "Referer": "https://example.com/"},
    "cookie": "a=b",
    "proxies": {"http://": None, "https://": None},
    "timeout": 0,
}


def _tweet_entry(tweet_id: str, created_at: str = "Thu Jan 15 00:00:00 +0000 2026"):
    return {
        "entryId": f"tweet-{tweet_id}",
        "content": {
            "itemContent": {
                "itemType": "TimelineTweet",
                "tweet_results": {
                    "result": {
                        "rest_id": tweet_id,
                        "legacy": {"id_str": tweet_id, "created_at": created_at},
                        "core": {
                            "user_results": {"result": {"id": "u1", "legacy": {}}}
                        },
                    }
                },
            }
        },
    }


def _twitter_timeline(entry_id: str, bottom_cursor: str):
    return {
        "timeline": {
            "instructions": [
                {
                    "entries": [
                        _tweet_entry(entry_id),
                        {
                            "entryId": "cursor-top-1",
                            "content": {"cursorType": "Top", "value": "TOP"},
                        },
                        {
                            "entryId": "cursor-bottom-1",
                            "content": {"cursorType": "Bottom", "value": bottom_cursor},
                        },
                    ]
                }
            ]
        }
    }


class PaginationPageNumberLogTests(unittest.IsolatedAsyncioTestCase):
    async def test_twitter_handlers_log_sequential_page_numbers(self) -> None:
        bottom_cursor = "cursor-page-2"

        class _FakeTwitterCrawler:
            pages: list = []

            def __init__(self, kwargs=None) -> None:
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            async def _fetch(self, _params):
                return type(self).pages.pop(0)

            fetch_post_tweet = _fetch
            fetch_like_tweet = _fetch
            fetch_bookmark_tweet = _fetch

        handler = twitter_handler.TwitterHandler(dict(KWARGS))
        cases = [
            (
                "fetch_post_tweet",
                ("user-1", 20, "", 2),
                lambda tid, cur: {
                    "data": {
                        "user": {"result": {"timeline_v2": _twitter_timeline(tid, cur)}}
                    }
                },
            ),
            (
                "fetch_like_tweet",
                ("user-1", 20, "", 2),
                lambda tid, cur: {
                    "data": {
                        "user": {"result": {"timeline_v2": _twitter_timeline(tid, cur)}}
                    }
                },
            ),
            (
                "fetch_bookmark_tweet",
                (20, "", 2),
                lambda tid, cur: {
                    "data": {"bookmark_timeline_v2": _twitter_timeline(tid, cur)}
                },
            ),
        ]

        for method_name, args, build_page in cases:
            with self.subTest(method=method_name):
                _FakeTwitterCrawler.pages = [
                    build_page("101", bottom_cursor),
                    build_page("102", "DONE"),
                ]
                seen_info: list[str] = []
                with (
                    patch.object(
                        twitter_handler, "TwitterCrawler", _FakeTwitterCrawler
                    ),
                    patch.object(twitter_handler, "record_notification"),
                    patch.object(
                        twitter_handler.logger,
                        "info",
                        side_effect=lambda msg, *a, **kw: seen_info.append(str(msg)),
                    ),
                ):
                    pages = [
                        page async for page in getattr(handler, method_name)(*args)
                    ]

                self.assertEqual(len(pages), 2)
                page_logs = [m for m in seen_info if "第 " in m and " 页" in m]
                self.assertTrue(
                    any("1" in m and bottom_cursor not in m for m in page_logs),
                    msg=f"Missing page 1 log in {page_logs}",
                )
                self.assertTrue(
                    any("2" in m and bottom_cursor not in m for m in page_logs),
                    msg=f"Missing page 2 log in {page_logs}",
                )
                self.assertFalse(
                    any(bottom_cursor in m for m in page_logs),
                    msg=f"Cursor leaked into page log: {page_logs}",
                )

    async def test_tiktok_handlers_log_sequential_page_numbers(self) -> None:
        class _FakeTiktokCrawler:
            pages: list = []

            def __init__(self, kwargs=None) -> None:
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            async def _fetch(self, _params):
                return type(self).pages.pop(0)

            fetch_user_post = _fetch
            fetch_user_like = _fetch
            fetch_user_collect = _fetch

        handler = tiktok_handler.TiktokHandler(dict(KWARGS))
        c1, c2 = 1700000000000, 1700000100000
        for method_name, filter_attr, args in (
            ("fetch_user_post_videos", "UserPostFilter", ("sec1", 0, 0, 20, 2)),
            ("fetch_user_like_videos", "UserPostFilter", ("sec1", 0, 20, 2)),
            ("fetch_user_collect_videos", "UserPostFilter", ("sec1", 0, 20, 2)),
        ):
            with self.subTest(method=method_name):
                _FakeTiktokCrawler.pages = [
                    {
                        "has_aweme": True,
                        "hasMore": True,
                        "cursor": c1,
                        "aweme_id": ["a1"],
                        "nickname_raw": ["n"],
                        "nickname": ["n"],
                        "desc": ["d"],
                        "api_status_code": 0,
                    },
                    {
                        "has_aweme": True,
                        "hasMore": False,
                        "cursor": c2,
                        "aweme_id": ["a2"],
                        "nickname_raw": ["n"],
                        "nickname": ["n"],
                        "desc": ["d"],
                        "api_status_code": 0,
                    },
                ]
                rules: list[str] = []

                def fake_model(**kw):
                    return SimpleNamespace(**kw)

                with (
                    patch.object(tiktok_handler, "TiktokCrawler", _FakeTiktokCrawler),
                    patch.object(
                        tiktok_handler,
                        filter_attr,
                        lambda resp: SimpleNamespace(**resp),
                    ),
                    patch.object(tiktok_handler, "UserPost", fake_model),
                    patch.object(tiktok_handler, "UserLike", fake_model),
                    patch.object(tiktok_handler, "UserCollect", fake_model),
                    patch.object(tiktok_handler, "record_notification"),
                    patch.object(
                        tiktok_handler.rich_console,
                        "print",
                        side_effect=lambda obj, *a, **kw: rules.append(
                            str(getattr(obj, "title", obj))
                        ),
                    ),
                ):
                    pages = [
                        page async for page in getattr(handler, method_name)(*args)
                    ]

                self.assertEqual(len(pages), 2)
                self.assertIn(" 1 ", f" {rules[0]} ")
                self.assertIn(" 2 ", f" {rules[1]} ")
                self.assertNotIn(str(c1), rules[1])

    async def test_douyin_handlers_log_sequential_page_numbers(self) -> None:
        class _FakeDouyinCrawler:
            pages: list = []

            def __init__(self, kwargs=None) -> None:
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            async def _fetch(self, _params):
                return type(self).pages.pop(0)

            fetch_user_post = _fetch
            fetch_user_like = _fetch
            fetch_user_collection = _fetch

            async def fetch_user_profile(self, _params):
                return {"user": {"nickname": "n"}}

        handler = douyin_handler.DouyinHandler(dict(KWARGS))
        c1, c2 = 1700000000000, 1700000200000
        for method_name, filter_attr, args in (
            ("fetch_user_post_videos", "UserPostFilter", ("sec1", 0, 0, 20, 2)),
            ("fetch_user_like_videos", "UserPostFilter", ("sec1", 0, 20, 2)),
            ("fetch_user_collection_videos", "UserCollectionFilter", (0, 20, 2)),
        ):
            with self.subTest(method=method_name):
                _FakeDouyinCrawler.pages = [
                    {
                        "has_aweme": True,
                        "has_more": True,
                        "max_cursor": c1,
                        "aweme_id": ["a1"],
                        "nickname_raw": ["n"],
                        "nickname": ["n"],
                        "desc": ["d"],
                    },
                    {
                        "has_aweme": True,
                        "has_more": False,
                        "max_cursor": c2,
                        "aweme_id": ["a2"],
                        "nickname_raw": ["n"],
                        "nickname": ["n"],
                        "desc": ["d"],
                    },
                ]
                rules: list[str] = []

                def fake_model(**kw):
                    return SimpleNamespace(**kw)

                with (
                    patch.object(douyin_handler, "DouyinCrawler", _FakeDouyinCrawler),
                    patch.object(
                        douyin_handler,
                        filter_attr,
                        lambda resp: SimpleNamespace(**resp),
                    ),
                    patch.object(douyin_handler, "UserPost", fake_model),
                    patch.object(douyin_handler, "UserLike", fake_model),
                    patch.object(douyin_handler, "UserCollection", fake_model),
                    patch.object(
                        douyin_handler.DouyinHandler,
                        "fetch_user_profile",
                        return_value=SimpleNamespace(nickname_raw="n"),
                    ),
                    patch.object(douyin_handler, "record_notification"),
                    patch.object(
                        douyin_handler.rich_console,
                        "print",
                        side_effect=lambda obj, *a, **kw: rules.append(
                            str(getattr(obj, "title", obj))
                        ),
                    ),
                ):
                    pages = [
                        page async for page in getattr(handler, method_name)(*args)
                    ]

                self.assertEqual(len(pages), 2)
                self.assertIn(" 1 ", f" {rules[0]} ")
                self.assertIn(" 2 ", f" {rules[1]} ")
                self.assertNotIn(str(c1), rules[1])


if __name__ == "__main__":
    unittest.main()
