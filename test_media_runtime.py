import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from media_runtime import abi, activate, build, digest, libraries, validate


class MediaRuntimeTests(unittest.TestCase):
    def fixture(self, root):
        (root/"bin").mkdir(parents=True)
        (root/"lib").mkdir()
        for name in ("bin/ffmpeg","bin/ffprobe","lib/libfixture.so.1"):
            (root/name).write_bytes(name.encode())
        files={name:dict(sha256=digest(root/name),bytes=(root/name).stat().st_size)
               for name in ("bin/ffmpeg","bin/ffprobe","lib/libfixture.so.1")}
        manifest=dict(version=1,abi=abi(),files=files)
        path=root/"manifest.json"
        path.write_text(json.dumps(manifest))
        return digest(path)

    def test_parse_dependency_closure(self):
        output="""
        linux-vdso.so.1 (0x7ffd)
        libavcodec.so.60 => /lib/x86_64-linux-gnu/libavcodec.so.60 (0x123)
        libc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x456)
        /lib64/ld-linux-x86-64.so.2 (0x999)
        """
        self.assertEqual(libraries(output),{"libavcodec.so.60":Path("/lib/x86_64-linux-gnu/libavcodec.so.60")})
        with self.assertRaisesRegex(ValueError,"Unresolved"):
            libraries("libavcodec.so.60 => not found")

    def test_verified_manifest_and_shims(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"runtime"
            expected=self.fixture(root)
            self.assertEqual(len(validate(root,expected)["files"]),3)
            shims=activate(root,expected,check_media=False)
            self.assertIn(str(root/"lib"),(shims/"ffmpeg").read_text())
            self.assertTrue(os.access(root/"bin/ffmpeg",os.X_OK))
            self.assertTrue(os.access(shims/"ffprobe",os.X_OK))

    def test_changed_missing_or_extra_member_is_rejected(self):
        for action in ("changed","missing","extra","symlink","manifest"):
            with self.subTest(action=action),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/"runtime"
                expected=self.fixture(root)
                if action=="changed":(root/"bin/ffmpeg").write_bytes(b"modified")
                elif action=="missing":(root/"bin/ffprobe").unlink()
                elif action=="extra":(root/"lib/untrusted.so").write_bytes(b"unexpected")
                elif action=="symlink":(root/"lib/link.so").symlink_to(root/"bin/ffmpeg")
                elif action=="manifest":(root/"manifest.json").write_text("{}")
                with self.assertRaises(ValueError):activate(root,expected,check_media=False)

    def test_workflow_uses_single_verified_runtime_for_merge_and_publish(self):
        attempt=Path(".github/workflows/cinematic-attempt.yml").read_text()
        merge=attempt.split("  generate:\n",1)[1]
        public=Path(".github/workflows/autonomous.yml").read_text().split("  publish:\n",1)[1]
        self.assertIn("media_runtime.py build media-runtime",attempt)
        self.assertIn("needs.prepare.outputs.media_runtime_sha",merge)
        self.assertIn("needs.fallback.outputs.media_runtime_sha",public)
        self.assertIn("needs.primary.outputs.media_runtime_sha",public)
        for workflow in (merge,public):
            self.assertIn("media_runtime.py activate media-runtime",workflow)
            self.assertNotIn("apt-get",workflow)
        self.assertIn("retention-days: 1",attempt.split("name: media-runtime-",1)[1].split("name: prepared-",1)[0])
        self.assertIn("Delete verified runtime artifact after publication",public)

    @unittest.skipUnless(os.getenv("CHECK_MEDIA_RUNTIME_NATIVE")=="1" and all(shutil.which(t) for t in ("ffmpeg","ffprobe")),"Optional measured native smoke")
    def test_real_bundle_survives_artifact_mode_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"runtime"
            expected=build(root)
            # Artifact download strips Unix executable modes.
            for path in (root/"bin").iterdir():path.chmod(0o644)
            activate(root,expected)


if __name__=="__main__":
    unittest.main()
