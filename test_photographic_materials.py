import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
from photographic_materials import inventory,material_kind,ROOT
from skin_texture import uv_faces,manifest,valid,select
from human_actor import load_asset

class PhotographAssets(unittest.TestCase):
    def test_photo_maps_are_verified_and_complete(self):
        for spec in inventory().values():
            for item in spec["layers"].values():
                p=ROOT/item["file"]
                self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),item["sha256"])
                with Image.open(p) as image:
                    self.assertEqual(list(image.size),item["size"]);image.verify()
        self.assertEqual(material_kind("Story floor wood"),"wood")
        self.assertEqual(material_kind("Woven shirt fabric"),"fabric")
        self.assertEqual(material_kind("Story road asphalt"),"asphalt")
        self.assertIsNone(material_kind("Human skin warm neutral"))
        self.assertIsNone(material_kind("Phone screen"))

    def test_exact_uv_coverage_and_pinned_skin_manifest(self):
        asset=load_asset()["meshes"]
        for part,uv in uv_faces().items():
            self.assertEqual(len(uv),len(asset[part]["f"]))
            self.assertTrue(all(len(a)==len(b) for a,b in zip(uv,asset[part]["f"])))
        self.assertEqual(len(manifest()),6)
        self.assertTrue(all(len(x["sha256"])==64 for x in manifest()))

    def test_missing_or_wrong_skin_blocks_production(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            self.assertFalse(valid(p/"bad.jpg",manifest()[0]))
            with patch.dict("os.environ",{"SCALEWORLD_REQUIRE_PHOTO_SKIN":"0"}):
                self.assertIsNone(select("engineer",p))
            with patch.dict("os.environ",{"SCALEWORLD_REQUIRE_PHOTO_SKIN":"1"}):
                with self.assertRaisesRegex(ValueError,"not prepared"):select("engineer",p)

if __name__=="__main__":unittest.main()
