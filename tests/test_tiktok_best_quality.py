# path: tests/test_tiktok_best_quality.py

import unittest

from f2.apps.tiktok.filter import PostDetailFilter, PostSearchFilter, UserPostFilter


def _video_payload() -> dict:
    return {
        "playAddr": "https://cdn.example/default_540.mp4",
        "bitrateInfo": [
            {
                "Bitrate": 900000,
                "PlayAddr": {
                    "Width": 720,
                    "Height": 1280,
                    "UrlList": ["https://cdn.example/720_h264.mp4"],
                },
            },
            {
                "Bitrate": 820000,
                "PlayAddr": {
                    "Width": 1080,
                    "Height": 1920,
                    "UrlList": ["https://cdn.example/1080_h265.mp4"],
                },
            },
            {
                "Bitrate": 410000,
                "PlayAddr": {
                    "Width": 576,
                    "Height": 1024,
                    "UrlList": ["https://cdn.example/540.mp4"],
                },
            },
        ],
    }


class TiktokBestQualityTests(unittest.TestCase):
    def test_filters_select_highest_resolution_then_bitrate(self) -> None:
        up = UserPostFilter(
            {
                "hasMore": False,
                "cursor": 0,
                "itemList": [
                    {"id": "1", "video": _video_payload()},
                    {
                        "id": "2",
                        "video": {"playAddr": "https://cdn.example/fallback.mp4"},
                    },
                ],
            }
        )
        self.assertEqual(
            up.video_playAddr,
            ["https://cdn.example/1080_h265.mp4", "https://cdn.example/fallback.mp4"],
        )

        pd = PostDetailFilter(
            {"itemInfo": {"itemStruct": {"id": "1", "video": _video_payload()}}}
        )
        self.assertEqual(pd.video_playAddr, "https://cdn.example/1080_h265.mp4")

        ps = PostSearchFilter({"item_list": [{"id": "1", "video": _video_payload()}]})
        self.assertEqual(ps.video_playAddr, ["https://cdn.example/1080_h265.mp4"])


if __name__ == "__main__":
    unittest.main()
