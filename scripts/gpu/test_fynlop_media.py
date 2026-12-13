import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.gpu.fynlop_media import MediaStore


class MediaStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.source = self.base / "outputs"
        self.source.mkdir()
        self.root = self.base / "media"
        self.registry = self.base / "sources.json"
        self.registry.write_text(json.dumps({"comfyui": [str(self.source)]}), encoding="utf-8")
        (self.source / "render.png").write_bytes(b"image-bytes")
        self.store = MediaStore(
            root=self.root,
            source_config=self.registry,
            allowed_source_root=self.base,
            retention_hours=24,
            critical_free_gib=0,
        ).initialize()

    def tearDown(self):
        self.temporary.cleanup()

    def test_scan_copies_output_and_returns_safe_metadata(self):
        result = self.store.scan()
        media = self.store.list_media()

        self.assertEqual(result["indexed"], 1)
        self.assertEqual(len(media), 1)
        self.assertEqual(media[0]["filename"], "render.png")
        self.assertEqual(media[0]["category"], "Images")
        self.assertNotIn("path", media[0])
        self.assertNotIn(str(self.source), json.dumps(media))
        self.assertEqual((self.source / "render.png").read_bytes(), b"image-bytes")

    def test_scan_is_idempotent_for_an_unchanged_source(self):
        self.assertEqual(self.store.scan()["indexed"], 1)
        self.assertEqual(self.store.scan()["indexed"], 0)
        self.assertEqual(len(self.store.list_media()), 1)

    def test_capacity_threshold_prevents_staging_and_keeps_source(self):
        constrained = MediaStore(
            root=self.root,
            source_config=self.registry,
            allowed_source_root=self.base,
            retention_hours=24,
            critical_free_gib=1_000_000,
        )

        result = constrained.scan()

        self.assertTrue(result["capacityBlocked"])
        self.assertEqual(constrained.list_media(), [])
        self.assertTrue((self.source / "render.png").is_file())

    def test_download_failure_keeps_file_and_successful_download_expires(self):
        self.store.scan()
        item = self.store.list_media()[0]
        self.store.mark_download_started(item["id"])
        self.store.mark_download_failed(item["id"])
        self.assertEqual(self.store.list_media()[0]["status"], "available")

        self.store.mark_download_started(item["id"])
        self.store.mark_downloaded(item["id"])
        old_download = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
        with self.store._connect() as connection:
            connection.execute(
                "UPDATE media SET downloaded_at = ? WHERE id = ?",
                (old_download, item["id"]),
            )
        self.assertEqual(self.store.cleanup_expired(), 1)
        self.assertEqual(self.store.list_media(), [])

    def test_undownloaded_media_is_never_expired_by_cleanup(self):
        self.store.scan()
        item = self.store.list_media()[0]
        self.assertEqual(self.store.cleanup_expired(now=10**12), 0)
        self.assertEqual(self.store.list_media()[0]["id"], item["id"])

    def test_manual_delete_removes_only_the_selected_output(self):
        self.store.scan()
        item = self.store.list_media()[0]
        _, copied_path = self.store.get_media(item["id"])
        source_path = self.source / "render.png"

        self.store.delete(item["id"])

        self.assertFalse(copied_path.exists())
        self.assertTrue(source_path.exists())
        self.assertEqual(self.store.list_media(), [])

    def test_rejects_source_outside_permitted_root(self):
        outside = Path(tempfile.gettempdir()).resolve()
        registry = self.base / "outside.json"
        registry.write_text(json.dumps({"comfyui": [str(outside)]}), encoding="utf-8")
        store = MediaStore(root=self.root, source_config=registry, allowed_source_root=self.source)

        with self.assertRaises(ValueError):
            store.scan()

    def test_rejects_path_like_ids_and_premature_download_confirmation(self):
        self.store.scan()
        item = self.store.list_media()[0]

        with self.assertRaises(ValueError):
            self.store.get_media("../render.png")
        with self.assertRaises(ValueError):
            self.store.mark_downloaded(item["id"])


if __name__ == "__main__":
    unittest.main()
