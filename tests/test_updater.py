"""Unit tests for the StructBOQ in-app auto-updater engine."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from structboq.core.updater import (
    UpdaterConfig,
    create_windows_swap_script,
    is_newer_version,
    load_updater_config,
    parse_github_release_payload,
    parse_manifest_payload,
    parse_version,
    save_updater_config,
)


class TestAutoUpdater(unittest.TestCase):
    def test_version_parsing_and_comparison(self) -> None:
        self.assertEqual(parse_version("v1.0.0"), (1, 0, 0))
        self.assertEqual(parse_version("1.2.10-beta"), (1, 2, 10))
        self.assertTrue(is_newer_version("1.0.1", "1.0.0"))
        self.assertTrue(is_newer_version("v1.2.0", "1.1.9"))
        self.assertTrue(is_newer_version("2.0", "1.9.9"))
        self.assertFalse(is_newer_version("1.0.0", "1.0.0"))
        self.assertFalse(is_newer_version("0.9.9", "1.0.0"))

    def test_github_release_payload_parsing(self) -> None:
        payload = {
            "tag_name": "v1.1.0",
            "html_url": "https://github.com/sadudeemaxset-ui/StructBOQ/releases/tag/v1.1.0",
            "body": "เพิ่มฟีเจอร์ใหม่",
            "published_at": "2026-12-30T08:00:00Z",
            "assets": [
                {
                    "name": "README.txt",
                    "browser_download_url": "https://example.com/README.txt",
                    "size": 100,
                },
                {
                    "name": "StructBOQ.exe",
                    "browser_download_url": "https://example.com/StructBOQ.exe",
                    "size": 65000000,
                },
            ],
        }
        info = parse_github_release_payload(payload, current_version="1.0.0")
        self.assertTrue(info.has_update)
        self.assertEqual(info.latest_version, "1.1.0")
        self.assertEqual(info.asset_name, "StructBOQ.exe")
        self.assertEqual(info.download_url, "https://example.com/StructBOQ.exe")
        self.assertEqual(info.asset_size_bytes, 65000000)

        info_same = parse_github_release_payload(payload, current_version="1.1.0")
        self.assertFalse(info_same.has_update)

    def test_manifest_payload_parsing(self) -> None:
        info = parse_manifest_payload(
            {
                "version": "v1.2.0",
                "download_url": "https://example.com/StructBOQ.exe",
                "notes": "แก้บั๊กและปรับปรุงความเร็ว",
            },
            current_version="1.0.0",
        )
        self.assertTrue(info.has_update)
        self.assertEqual(info.latest_version, "1.2.0")
        self.assertEqual(info.download_url, "https://example.com/StructBOQ.exe")

    def test_config_roundtrip_and_windows_swap_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_path = tmp_path / "updater_config.json"
            cfg = UpdaterConfig(
                github_repo="sadudeemaxset-ui/StructBOQ",
                custom_manifest_url="",
                github_token="",
                auto_check_on_startup=True,
            )
            save_updater_config(cfg, cfg_path)
            loaded = load_updater_config(cfg_path)
            self.assertEqual(loaded, cfg)

            script = create_windows_swap_script(
                tmp_path / "StructBOQ.exe",
                tmp_path / "StructBOQ_new.exe",
                pid=12345,
                script_dir=tmp_path,
            )
            self.assertTrue(script.exists())
            raw = script.read_bytes()
            self.assertIn(b"\r\n", raw)
            text = raw.decode("utf-8")
            self.assertIn("12345", text)
            self.assertIn("StructBOQ.exe", text)
            self.assertIn("StructBOQ_new.exe", text)
            self.assertIn('start "" "%CUR_EXE%"', text)


if __name__ == "__main__":
    unittest.main()
