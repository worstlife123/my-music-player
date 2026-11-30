import json
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import Mock, patch

import aurora_network_core as core


class TestGoogleVideoSecondHost(unittest.TestCase):
    def test_rewrites_query_parameters(self):
        url = (
            "https://rr3---sn-axq7sn7z.googlevideo.com/videoplayback"
            "?expire=1700000000&mn=sn-axq7sn7z,sn-8xgp1vo-xfgd&fvip=5&itag=140"
        )
        alt = core.googlevideo_second_host(url)
        self.assertEqual(
            alt,
            "https://rr5---sn-8xgp1vo-xfgd.googlevideo.com/videoplayback"
            "?expire=1700000000&mn=sn-axq7sn7z,sn-8xgp1vo-xfgd&fvip=5&itag=140",
        )

    def test_rewrites_percent_encoded_query_and_hls_path(self):
        url_enc = (
            "https://rr1---sn-aaa111.googlevideo.com/videoplayback"
            "?mn=sn-aaa111%2Csn-bbb222&fvip=2"
        )
        self.assertEqual(
            core.googlevideo_second_host(url_enc),
            "https://rr2---sn-bbb222.googlevideo.com/videoplayback"
            "?mn=sn-aaa111%2Csn-bbb222&fvip=2",
        )

        hls_url = (
            "https://rr1---sn-aaa111.googlevideo.com/videoplayback"
            "/mn/sn-aaa111,sn-ccc333/fvip/4/sq/12/file.ts"
        )
        self.assertEqual(
            core.googlevideo_second_host(hls_url),
            "https://rr4---sn-ccc333.googlevideo.com/videoplayback"
            "/mn/sn-aaa111,sn-ccc333/fvip/4/sq/12/file.ts",
        )

    def test_returns_none_for_non_googlevideo_invalid_or_same_host(self):
        self.assertIsNone(core.googlevideo_second_host("https://example.com/audio?mn=sn-a,sn-b&fvip=1"))
        self.assertIsNone(core.googlevideo_second_host("https://rr1---sn-a.googlevideo.com/videoplayback?mn=sn-a&fvip=1"))
        self.assertIsNone(core.googlevideo_second_host("https://rr1---sn-a.googlevideo.com/videoplayback?mn=sn-a,badhost&fvip=1"))
        self.assertIsNone(core.googlevideo_second_host("https://rr1---sn-a.googlevideo.com/videoplayback?mn=sn-a,sn-b&fvip=abc"))
        self.assertIsNone(core.googlevideo_second_host("https://rr2---sn-bbb222.googlevideo.com/videoplayback?mn=sn-aaa111,sn-bbb222&fvip=2"))


class TestHlsParsing(unittest.TestCase):
    def test_parse_hls_audio_playlist_prefers_234_then_140_skipping_233(self):
        master = "\n".join([
            "#EXTM3U",
            '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="233",NAME="he-aac",URI="https://cdn.example/233.m3u8"',
            '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="140",NAME="aac",URI="https://cdn.example/140.m3u8"',
            '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="234",NAME="aac-lc",URI="https://cdn.example/234.m3u8"',
        ])
        self.assertEqual(core.parse_hls_audio_playlist(master, group_id="234"), "https://cdn.example/234.m3u8")

        master_no_234 = "\n".join([
            "#EXTM3U",
            '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="233",NAME="he-aac",URI="https://cdn.example/233.m3u8"',
            '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="140",NAME="aac",URI="https://cdn.example/140.m3u8"',
        ])
        self.assertEqual(core.parse_hls_audio_playlist(master_no_234, group_id="234"), "https://cdn.example/140.m3u8")

        master_only_233 = '#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="233",URI="https://cdn.example/233.m3u8"'
        self.assertEqual(core.parse_hls_audio_playlist(master_only_233, group_id="234"), "https://cdn.example/233.m3u8")

    def test_parse_hls_media_segments_with_init_map_and_relative_urls(self):
        playlist = "\n".join([
            "#EXTM3U",
            '#EXT-X-MAP:URI="init.mp4"',
            "#EXTINF:4.5,segment 0",
            "seg0.m4s",
            "#EXTINF:bad,ignored",
            "seg1.m4s",
            "#EXTINF:3.25,",
            "https://other.cdn.invalid/seg2.m4s",
        ])
        segs, total = core.parse_hls_media_segments(playlist, base_url="https://rr1---sn-a.googlevideo.com/hls/media.m3u8")
        self.assertEqual(
            segs,
            [
                (0.0, "https://rr1---sn-a.googlevideo.com/hls/init.mp4"),
                (0.0, "https://rr1---sn-a.googlevideo.com/hls/seg0.m4s"),
                (4.5, "https://rr1---sn-a.googlevideo.com/hls/seg1.m4s"),
                (4.5, "https://other.cdn.invalid/seg2.m4s"),
            ],
        )
        self.assertAlmostEqual(total, 7.75, places=6)


class TestProxyParsingAndSocks5(unittest.TestCase):
    def test_parse_and_redact_proxy_urls(self):
        self.assertEqual(core.parse_proxy_url("127.0.0.1:10808"), "http://127.0.0.1:10808")
        self.assertEqual(core.parse_proxy_url("socks5://127.0.0.1"), "socks5://127.0.0.1:1080")
        self.assertEqual(
            core.parse_proxy_url("socks5h://user:p@ss@[::1]:9050"),
            "socks5h://user:p%40ss@[::1]:9050",
        )
        self.assertEqual(
            core.redact_proxy_url("http://alice:secret123@10.0.0.2:3128"),
            "http://alice:•••@10.0.0.2:3128",
        )

    def test_invalid_proxy_urls_raise_proxy_config_error(self):
        for bad in ("", "   ", "ftp://127.0.0.1:21", "http://", "http://host:99999", "127.0.0.1 :8080"):
            with self.subTest(bad=bad):
                with self.assertRaises(core.ProxyConfigError):
                    core.parse_proxy_url(bad)

    def test_build_socks5_connect_packet(self):
        pkt4 = core.build_socks5_connect_packet("1.2.3.4", 443)
        self.assertEqual(pkt4, b"\x05\x01\x00\x01\x01\x02\x03\x04\x01\xbb")

        pkt6 = core.build_socks5_connect_packet("[::1]", 8443)
        self.assertEqual(pkt6[:4], b"\x05\x01\x00\x04")
        self.assertEqual(len(pkt6), 4 + 16 + 2)
        self.assertEqual(int.from_bytes(pkt6[-2:], "big"), 8443)

        pkt_dom = core.build_socks5_connect_packet("youtubei.googleapis.com", 443)
        self.assertEqual(pkt_dom[:5], b"\x05\x01\x00\x03" + bytes([len("youtubei.googleapis.com")]))
        self.assertTrue(pkt_dom.endswith(b"\x01\xbb"))


class TestDpiFragmentationAndRelay(unittest.TestCase):
    def test_tls_client_hello_is_split_into_small_segments_and_reassembled(self):
        received_chunks = []
        done = threading.Event()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        def server_loop():
            conn, _ = srv.accept()
            with conn:
                while True:
                    data = conn.recv(4096)
                    if not data:
                        break
                    received_chunks.append(data)
                    if b"".join(received_chunks).endswith(b"END"):
                        conn.sendall(b"OK")
                        break
            done.set()

        t = threading.Thread(target=server_loop, daemon=True)
        t.start()

        payload = b"\x16\x03\x01\x00\x80" + b"CLIENT_HELLO_SNI_youtubei.googleapis.com_" + b"X" * 90 + b"END"
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=3.0) as cli:
                core.send_tls_client_hello_fragmented(cli, payload, chunk_size=5, delay_s=0.005)
                ack = cli.recv(16)
            self.assertEqual(ack, b"OK")
            self.assertTrue(done.wait(3.0))
            self.assertEqual(b"".join(received_chunks), payload)
            self.assertGreater(len(received_chunks), 3)
            self.assertEqual(received_chunks[0][:2], b"\x16\x03")
            self.assertLessEqual(len(received_chunks[0]), 5)
        finally:
            srv.close()
            t.join(timeout=2.0)

    def test_local_network_relay_connect_tunnels_data(self):
        echo_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        echo_srv.bind(("127.0.0.1", 0))
        echo_srv.listen(1)
        echo_port = echo_srv.getsockname()[1]

        def echo_loop():
            conn, _ = echo_srv.accept()
            with conn:
                data = conn.recv(1024)
                if data:
                    conn.sendall(b"ECHO:" + data)

        t = threading.Thread(target=echo_loop, daemon=True)
        t.start()

        relay = core.LocalNetworkRelay()
        relay.configure(upstream_proxy=None, use_dpi_bypass=True, use_doh=False, dpi_all_hosts=True)
        try:
            relay_port = relay.port
            with socket.create_connection(("127.0.0.1", relay_port), timeout=3.0) as client:
                client.sendall(f"CONNECT 127.0.0.1:{echo_port} HTTP/1.1\r\nHost: 127.0.0.1:{echo_port}\r\n\r\n".encode())
                head, leftover = core._recv_until_headers_end(client)
                self.assertIn(b"200", head.split(b"\r\n", 1)[0])
                tls_hello = b"\x16\x03\x01\x00\x10" + b"0123456789abcdef"
                client.sendall(tls_hello)
                resp = leftover + client.recv(1024)
                self.assertEqual(resp, b"ECHO:" + tls_hello)
        finally:
            relay.close()
            echo_srv.close()
            t.join(timeout=2.0)


class TestNetworkManagerAndWrapSession(unittest.TestCase):
    def test_network_manager_auto_leaves_default_empty_until_dpi_failure(self):
        mgr = core.NetworkManager()
        try:
            mgr.configure(mode="auto", custom_proxy="", use_doh=True)
            self.assertIsNone(mgr.effective_proxy_url())
            self.assertEqual(mgr.yt_dlp_proxy_options(), {})
            self.assertFalse(mgr.is_dpi_bypass_active())

            # Non-YouTube host does not enable DPI relay in auto mode
            self.assertFalse(mgr.mark_direct_failure("example.com"))
            self.assertIsNone(mgr.effective_proxy_url())

            # YouTube host enables built-in relay
            self.assertTrue(mgr.mark_direct_failure("youtubei.googleapis.com"))
            self.assertTrue(mgr.is_dpi_bypass_active())
            relay_url = mgr.effective_proxy_url()
            self.assertTrue(relay_url.startswith("http://127.0.0.1:"))
            self.assertEqual(mgr.yt_dlp_proxy_options(), {"proxy": relay_url})

            # Off mode explicitly disables proxies
            mgr.configure(mode="off")
            self.assertEqual(mgr.effective_proxy_url(), "")
            self.assertEqual(mgr.yt_dlp_proxy_options(), {"proxy": ""})
        finally:
            mgr._relay.close()

    def test_wrap_ytmusic_session_fails_over_geo_stub_to_googleapis(self):
        class FakeResp:
            def __init__(self, status_code, text, ctype):
                self.status_code = status_code
                self.text = text
                self.headers = {"Content-Type": ctype}

        class FakeSession:
            def __init__(self):
                self.trust_env = True
                self.proxies = {}
                self.calls = []

            def request(self, method, url, *args, **kwargs):
                self.calls.append((method, url))
                if "music.youtube.com" in url:
                    return FakeResp(200, "<html>YouTube Music is not available in your area</html>", "text/html")
                return FakeResp(200, '{"ok": true}', "application/json")

        mgr = core.NetworkManager()
        mgr.configure(mode="auto")
        sess = FakeSession()
        core.wrap_ytmusic_session(sess, net_manager=mgr)
        resp = sess.request("POST", "https://music.youtube.com/youtubei/v1/browse")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            [u for _, u in sess.calls],
            [
                "https://music.youtube.com/youtubei/v1/browse",
                "https://youtubei.googleapis.com/youtubei/v1/browse",
            ],
        )


class TestInnerTubePayloadsAndParsers(unittest.TestCase):
    def test_build_innertube_player_request_and_extract_candidates(self):
        spec = core.INNERTUBE_CLIENTS[0]  # VISIONOS
        headers, payload = core.build_innertube_player_request(spec, "abcDEF12345", visitor_data="Cgt_TEST")
        self.assertEqual(headers["X-YouTube-Client-Name"], "101")
        self.assertEqual(headers["X-YouTube-Client-Version"], "1.02")
        self.assertEqual(headers["X-Goog-Visitor-Id"], "Cgt_TEST")
        self.assertEqual(payload["context"]["client"]["visitorData"], "Cgt_TEST")
        self.assertEqual(payload["videoId"], "abcDEF12345")

        player_json = {
            "playabilityStatus": {"status": "OK"},
            "streamingData": {
                "hlsManifestUrl": "https://manifest.googlevideo.com/api/manifest/hls_variant/id/x.m3u8",
                "adaptiveFormats": [
                    {
                        "itag": 251,
                        "mimeType": 'audio/webm; codecs="opus"',
                        "averageBitrate": 135000,
                        "contentLength": "3000000",
                        "url": "https://rr1---sn-aaa111.googlevideo.com/videoplayback?mn=sn-aaa111,sn-bbb222&fvip=3&itag=251",
                    },
                    {
                        "itag": 140,
                        "mimeType": 'audio/mp4; codecs="mp4a.40.2"',
                        "averageBitrate": 129000,
                        "contentLength": "2800000",
                        "url": "https://rr1---sn-aaa111.googlevideo.com/videoplayback?mn=sn-aaa111,sn-bbb222&fvip=3&itag=140",
                    },
                ],
            },
        }
        cands, hls_url, status = core.extract_player_audio_candidates(player_json, spec["ua"], audio_quality="auto")
        self.assertEqual(status.get("status"), "OK")
        self.assertTrue(hls_url.endswith(".m3u8"))
        self.assertEqual(cands[0][2]["itag"], "140")
        self.assertEqual(
            cands[0][2]["backup_urls"],
            ["https://rr3---sn-bbb222.googlevideo.com/videoplayback?mn=sn-aaa111,sn-bbb222&fvip=3&itag=140"],
        )

    def test_parse_innertube_search_and_next_tracks(self):
        search_payload = {
            "contents": {
                "tabbedSearchResultsRenderer": {
                    "tabs": [{
                        "tabRenderer": {
                            "content": {
                                "sectionListRenderer": {
                                    "contents": [{
                                        "musicShelfRenderer": {
                                            "contents": [{
                                                "musicResponsiveListItemRenderer": {
                                                    "playlistItemData": {"videoId": "vid12345678"},
                                                    "flexColumns": [
                                                        {"musicResponsiveListItemFlexColumnRenderer": {"text": {"runs": [{"text": "Midnight Track"}]}}},
                                                        {"musicResponsiveListItemFlexColumnRenderer": {"text": {"runs": [{"text": "Aurora Artist", "navigationEndpoint": {"browseEndpoint": {"browseId": "UC123"}}}, {"text": " • "}, {"text": "3:21"}]}}},
                                                    ],
                                                }
                                            }]
                                        }
                                    }]
                                }
                            }
                        }
                    }]
                }
            }
        }
        entries = core.parse_innertube_search_results(search_payload)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["id"], "vid12345678")
        self.assertEqual(entries[0]["title"], "Midnight Track")
        self.assertEqual(entries[0]["artist"], "Aurora Artist")
        self.assertEqual(entries[0]["duration"], 201)

        next_payload = {
            "contents": {
                "singleColumnWatchNextResults": {
                    "playlist": {
                        "playlist": {
                            "contents": [{
                                "playlistPanelVideoRenderer": {
                                    "videoId": "rad98765432",
                                    "title": {"runs": [{"text": "Radio Wave"}]},
                                    "shortBylineText": {"runs": [{"text": "Wave Band"}]},
                                    "lengthText": {"simpleText": "4:05"},
                                }
                            }]
                        }
                    }
                }
            }
        }
        tracks = core.parse_innertube_next_tracks(next_payload)
        self.assertEqual(len(tracks), 1)
        self.assertEqual(tracks[0]["video_id"], "rad98765432")
        self.assertEqual(tracks[0]["title"], "Radio Wave")
        self.assertEqual(tracks[0]["artist"], "Wave Band")
        self.assertEqual(tracks[0]["duration"], 245)


if __name__ == "__main__":
    unittest.main()
