"""Unit tests cho chức năng phát nhạc Việt qua iTunes Search API (src/music_player.py)."""

import io
import json
import unittest
from unittest import mock

from src import music_player


class ParseMusicRequestTests(unittest.TestCase):
    def test_explicit_song_title_extracted(self):
        cases = [
            ("Adam ơi hát bài Nơi này có anh đi", "Nơi này có anh"),
            ("mở bài Đi Về Nhà cho mình nghe", "Đi Về Nhà"),
            ("phát bài hát See Tình nhé", "See Tình"),
            ("bật nhạc Sơn Tùng đi", "Sơn Tùng"),
            ("hát cho tôi nghe bài Cắt Đôi Nỗi Sầu", "Cắt Đôi Nỗi Sầu"),
        ]
        for text, expected_query in cases:
            req = music_player.parse_music_request(text)
            self.assertIsNotNone(req, f"Expected match for {text!r}")
            self.assertFalse(req.is_random, f"Expected non-random for {text!r}")
            self.assertEqual(req.query.lower(), expected_query.lower())

    def test_generic_sing_request_is_random(self):
        for text in [
            "Adam ơi hát một bài đi",
            "hát đi",
            "hát cho mình nghe đi",
            "mở nhạc Việt đi",
            "phát nhạc đi bạn ơi",
        ]:
            req = music_player.parse_music_request(text)
            self.assertIsNotNone(req, f"Expected match for {text!r}")
            self.assertTrue(req.is_random, f"Expected random for {text!r}")
            self.assertEqual(req.query, "")

    def test_negation_and_academic_queries_not_matched(self):
        for text in [
            "đừng hát nữa",
            "không hát đâu",
            "tắt nhạc đi",
            "Khoa Cơ khí đào tạo những ngành gì?",
            "Thuật toán điều khiển PID hoạt động như thế nào?",
            "Phòng X03.02 ở đâu?",
            "So sánh ngành cơ điện tử và tự động hóa",
        ]:
            self.assertIsNone(
                music_player.parse_music_request(text),
                f"Must NOT match music request for {text!r}",
            )


class SearchAndFetchTests(unittest.TestCase):
    def test_search_vietnamese_song_parses_itunes_response(self):
        fake_payload = {
            "resultCount": 1,
            "results": [
                {
                    "trackName": "Nơi Này Có Anh",
                    "artistName": "Sơn Tùng M-TP",
                    "previewUrl": "https://audio-ssl.itunes.apple.com/sample.m4a",
                    "artworkUrl100": "https://example.com/art.jpg",
                }
            ],
        }
        fake_resp = mock.MagicMock()
        fake_resp.__enter__.return_value = io.BytesIO(
            json.dumps(fake_payload).encode("utf-8")
        )
        with mock.patch("urllib.request.urlopen", return_value=fake_resp) as m_open:
            track = music_player.search_vietnamese_song("Nơi này có anh")
        self.assertIsNotNone(track)
        self.assertEqual(track.title, "Nơi Này Có Anh")
        self.assertEqual(track.artist, "Sơn Tùng M-TP")
        self.assertEqual(track.preview_url, "https://audio-ssl.itunes.apple.com/sample.m4a")
        req_arg = m_open.call_args[0][0]
        self.assertIn("country=VN", req_arg.full_url)

    def test_convert_audio_to_mp3_passes_through_valid_mp3(self):
        fake_mp3 = b"ID3" + b"\x00" * 128
        self.assertEqual(music_player.convert_audio_to_mp3(fake_mp3), fake_mp3)

    def test_convert_audio_to_mp3_invokes_ffmpeg_for_m4a(self):
        fake_m4a = b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 64
        fake_mp3 = b"ID3" + b"\x01" * 128
        fake_proc = mock.MagicMock(returncode=0, stdout=fake_mp3, stderr=b"")
        with mock.patch("src.music_player._find_ffmpeg", return_value="/usr/bin/ffmpeg"), \
             mock.patch("subprocess.run", return_value=fake_proc) as m_run:
            out = music_player.convert_audio_to_mp3(fake_m4a)
        self.assertEqual(out, fake_mp3)
        self.assertEqual(m_run.call_count, 1)

    def test_resolve_and_fetch_song_falls_back_to_itunes_when_youtube_fails(self):
        fake_track = music_player.SongTrack(
            title="Nơi Này Có Anh",
            artist="Sơn Tùng M-TP",
            preview_url="https://example.com/p.m4a",
            source="itunes",
        )
        fake_mp3 = b"ID3" + b"\x02" * 128
        with mock.patch("src.music_player.fetch_youtube_full_song", return_value=None), \
             mock.patch("src.music_player.search_vietnamese_song", return_value=fake_track), \
             mock.patch("src.music_player.fetch_song_mp3", return_value=fake_mp3):
            res = music_player.resolve_and_fetch_song("Nơi này có anh")
        self.assertIsNotNone(res)
        track, chunks = res
        self.assertEqual(track.source, "itunes")
        self.assertEqual(chunks, [fake_mp3])

    def test_resolve_and_fetch_song_prefers_youtube_full_song(self):
        yt_track = music_player.SongTrack(
            title="Nơi Này Có Anh",
            artist="Sơn Tùng M-TP",
            preview_url="https://www.youtube.com/watch?v=abc",
            source="youtube",
            duration_s=260,
        )
        yt_chunks = [b"ID3" + b"\x03" * 128, b"ID3" + b"\x04" * 128]
        with mock.patch("src.music_player.fetch_youtube_full_song", return_value=(yt_track, yt_chunks)), \
             mock.patch("src.music_player.search_vietnamese_song") as m_itunes:
            res = music_player.resolve_and_fetch_song("Nơi này có anh")
        self.assertIsNotNone(res)
        track, chunks = res
        self.assertEqual(track.source, "youtube")
        self.assertEqual(len(chunks), 2)
        self.assertEqual(m_itunes.call_count, 0)


if __name__ == "__main__":
    unittest.main()
