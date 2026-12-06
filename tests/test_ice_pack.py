import io
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from PIL import Image
import ice_pack as p

class IcePackTests(unittest.TestCase):
    def test_resourcepacks_link_is_rejected_without_writing_outside_profile(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            root = base / "profile"
            outside = base / "outside"
            root.mkdir()
            outside.mkdir()
            sentinel = outside / p.PACK_NAME
            sentinel.write_bytes(b"untouched")
            try:
                (root / "resourcepacks").symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"Directory symlink unavailable: {exc}")
            with self.assertRaises(ValueError):
                p.install_pack(root, p.GAME_VERSION)
            self.assertEqual(sentinel.read_bytes(), b"untouched")
            self.assertEqual(list(outside.iterdir()), [sentinel])

    def test_windows_reparse_folder_is_rejected_before_pack_generation(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root.resolve() / "resourcepacks"
            folder.mkdir()
            with patch.object(p, "_is_reparse", side_effect=lambda path: path == folder), \
                 patch.object(p, "build_pack") as build:
                with self.assertRaises(ValueError):
                    p.install_pack(root, p.GAME_VERSION)
                build.assert_not_called()
            self.assertEqual(list(folder.iterdir()), [])
    def test_archive(self):
        data=p.build_pack()
        self.assertEqual(data,p.build_pack())
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()),set(p.pack_entries()))
            meta=json.loads(z.read("pack.mcmeta"))["pack"]
            self.assertEqual(meta["description"],"Sparky resurspack")
            self.assertEqual(p.PACK_NAME,"Sparky resurspack.zip")
            self.assertEqual(meta["min_format"],[75,0])
            self.assertEqual(meta["max_format"],[75,0])
            for name in p.BUTTON_STATES:
                with Image.open(io.BytesIO(z.read(p.WIDGET_ROOT+name))) as im:
                    self.assertEqual(im.size,(200,20));self.assertEqual(im.mode,"RGBA")
    def test_branding_and_settings_sprites(self):
        entries=p.pack_entries()
        expected={p.TITLE_ROOT+"minecraft.png":(1024,256),p.TITLE_ROOT+"mojangstudios.png":(512,512),"pack.png":(64,64)}
        for path in p.settings_sprites():
            expected[path]=(8,20) if "slider_handle" in path else (20,20) if "checkbox" in path else (200,20)
        for path,size in expected.items():
            with Image.open(io.BytesIO(entries[path])) as im:
                self.assertEqual(im.size,size,path)
                self.assertEqual(im.mode,"RGBA",path)
                self.assertIsNotNone(im.getbbox(),path)
        with Image.open(io.BytesIO(entries[p.TITLE_ROOT+"minecraft.png"])) as im:
            self.assertTrue(im.crop((0,0,165,170)).getbbox())
            self.assertTrue(im.crop((180,0,1024,180)).getbbox())
            self.assertLessEqual(im.getbbox()[3],128,"Title mark must leave space for Java Edition")

    def test_container_sprites(self):
        for path,data in p.container_sprites().items():
            with Image.open(io.BytesIO(data)) as im:
                self.assertEqual(im.size,(256,256),path)
                self.assertEqual(im.mode,"RGBA")
                self.assertEqual(im.getpixel((255,255))[3],0)
                self.assertEqual(im.getpixel((10,90))[3],255)

    def test_furnace_family_slot_geometry(self):
        entries=p.container_sprites()
        for name in ("furnace.png","blast_furnace.png","smoker.png"):
            with Image.open(io.BytesIO(entries[p.CONTAINER_ROOT+name])) as im:
                for x,y in [(56,17),(56,53),(116,35)]+[(8+18*i,84+18*j) for j in range(3) for i in range(9)]+[(8+18*i,142) for i in range(9)]:
                    self.assertEqual(im.getpixel((x+7,y+7)),(150,188,211,255),(name,x,y))
                self.assertEqual(im.getpixel((176,90))[3],0)
        for name in ("beacon.png","anvil.png","brewing_stand.png","smithing.png","loom.png","grindstone.png","cartography_table.png","stonecutter.png"):
            self.assertNotIn(p.CONTAINER_ROOT+name,entries)

    def test_preview_entries_contains_all_generated_gui(self):
        entries=p.preview_entries()
        self.assertEqual(list(entries),sorted(entries))
        expected=set(p.container_sprites()) | set(p.settings_sprites()) | set(p.hud_sprites())
        expected |= {"pack.png",p.TITLE_ROOT+"minecraft.png",p.TITLE_ROOT+"mojangstudios.png"}
        expected |= {p.WIDGET_ROOT+name for name in p.BUTTON_STATES}
        expected |= {p.PANORAMA_ROOT+f"panorama_{face}.png" for face in range(6)}
        self.assertEqual(set(entries),expected)
        packed=p.pack_entries()
        for path in expected:
            self.assertEqual(entries[path],packed[path],path)
        self.assertGreaterEqual(len(entries),10)
        for path,data in entries.items():
            with Image.open(io.BytesIO(data)) as image:
                self.assertGreater(image.width,0,path)
                self.assertGreater(image.height,0,path)
                self.assertEqual(image.mode,"RGB" if path.startswith(p.PANORAMA_ROOT) else "RGBA",path)

    def test_preview_entries_includes_all_thirteen_local_workstations(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            jar=root/"versions"/p.GAME_VERSION/(p.GAME_VERSION+".jar")
            jar.parent.mkdir(parents=True)
            raw=p.png(Image.new("RGBA",(176,166),(100,100,100,255)))
            with zipfile.ZipFile(jar,"w") as archive:
                for name in p.COMPLEX_GUI_NAMES:
                    archive.writestr(p.CONTAINER_ROOT+name,raw)
            before=jar.read_bytes()
            entries=p.preview_entries(root)
            for name in p.COMPLEX_GUI_NAMES:
                self.assertIn(p.CONTAINER_ROOT+name,entries)
            self.assertEqual(len([name for name in p.COMPLEX_GUI_NAMES if p.CONTAINER_ROOT+name in entries]),13)
            self.assertEqual(jar.read_bytes(),before)

    def test_hud_sprites(self):
        entries=p.pack_entries()
        for name,size in (("hotbar.png",(182,22)),("hotbar_selection.png",(24,23))):
            path=p.HUD_ROOT+name
            with Image.open(io.BytesIO(entries[path])) as im:
                self.assertEqual(im.size,size)
                self.assertEqual(im.mode,"RGBA")
                if name=="hotbar_selection.png":
                    self.assertEqual(im.getpixel((12,11))[3],0)
                else:
                    self.assertEqual(im.getpixel((10,10))[3],255)

    def test_panorama_faces_and_seams(self):
        faces=dict(p.panorama_faces())
        self.assertEqual(len(faces),6)
        ims=[Image.open(io.BytesIO(faces[p.PANORAMA_ROOT+f"panorama_{i}.png"])) for i in range(6)]
        try:
            for im in ims:
                self.assertEqual(im.size,(512,512))
                self.assertEqual(im.mode,"RGB")
            for y in (0,127,255,383,511):
                for i in range(4):
                    self.assertEqual(ims[i].getpixel((511,y)),ims[(i+1)%4].getpixel((0,y)))
                self.assertEqual(ims[4].getpixel((y,511)),ims[0].getpixel((y,0)))
                self.assertEqual(ims[5].getpixel((y,0)),ims[0].getpixel((y,511)))
        finally:
            for im in ims:im.close()

    def test_install_is_opt_in_and_preserves_everything(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); opts=root/"options.txt";opts.write_bytes(b"resourcePacks:[\"vanilla\",\"file/custom.zip\"]\n")
            jar=root/"client.jar";jar.write_bytes(b"untouched")
            target=p.install_pack(root,"1.21.11")
            self.assertEqual(target,p.install_pack(root,"1.21.11"))
            self.assertEqual(opts.read_bytes(),b"resourcePacks:[\"vanilla\",\"file/custom.zip\"]\n")
            self.assertEqual(jar.read_bytes(),b"untouched")
            target.write_bytes(b"user customized")
            with self.assertRaises(FileExistsError):p.install_pack(root,"1.21.11")
            self.assertEqual(target.read_bytes(),b"user customized")
    def test_explicit_upgrade_preserves_backup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            target=p.install_pack(root,"1.21.11")
            previous=b"previous official pack fixture"
            target.write_bytes(previous)
            digest=hashlib.sha256(previous).hexdigest()
            with self.assertRaises(FileExistsError):
                p.install_pack(root,"1.21.11",expected_previous_sha256="0"*64)
            self.assertEqual(target.read_bytes(),previous)
            self.assertEqual(p.install_pack(root,"1.21.11",expected_previous_sha256=digest),target)
            self.assertEqual(target.read_bytes(),p.build_pack())
            self.assertEqual((target.parent/(p.PACK_NAME+"."+digest+".bak")).read_bytes(),previous)

    def test_failed_upgrade_preserves_previous_pack(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            folder=root/"resourcepacks"
            folder.mkdir()
            target=folder/p.PACK_NAME
            previous=b"previous trusted pack"
            target.write_bytes(previous)
            digest=hashlib.sha256(previous).hexdigest()
            options=root/"options.txt"
            options.write_bytes(b"unchanged")
            with patch.object(p,"build_pack",return_value=b"replacement"), patch.object(p.os,"replace",side_effect=OSError("simulated failure")):
                with self.assertRaises(OSError):
                    p.install_pack(root,p.GAME_VERSION,expected_previous_sha256=digest)
            self.assertEqual(target.read_bytes(),previous)
            self.assertEqual(options.read_bytes(),b"unchanged")
            self.assertEqual((folder/(p.PACK_NAME+"."+digest+".bak")).read_bytes(),previous)
            self.assertFalse(list(folder.glob(".ice-pack-*.tmp")))

    def test_failed_first_install_cleans_temporary_file(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch.object(p,"build_pack",return_value=b"replacement"), patch.object(p.os,"link",side_effect=OSError("simulated failure")):
                with self.assertRaises(OSError):
                    p.install_pack(root,p.GAME_VERSION)
            self.assertFalse((root/"resourcepacks"/p.PACK_NAME).exists())
            self.assertFalse(list((root/"resourcepacks").glob(".ice-pack-*.tmp")))

    def test_local_complex_atlas_preserves_geometry(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            jar=root/"versions"/p.GAME_VERSION/(p.GAME_VERSION+".jar")
            jar.parent.mkdir(parents=True)
            im=Image.new("RGBA",(256,256))
            im.putpixel((12,18),(190,190,190,255))
            im.putpixel((13,18),(200,30,40,255))
            im.putpixel((14,18),(100,100,100,128))
            raw=p.png(im)
            with zipfile.ZipFile(jar,"w") as archive:
                for name in p.COMPLEX_GUI_NAMES:
                    archive.writestr(p.CONTAINER_ROOT+name,raw)
            before=jar.read_bytes()
            entries=p.local_container_sprites(root)
            self.assertEqual(len(entries),len(p.COMPLEX_GUI_NAMES))
            for data in entries.values():
                with Image.open(io.BytesIO(data)) as result:
                    self.assertEqual(result.size,im.size)
                    self.assertEqual(result.getchannel("A").tobytes(),im.getchannel("A").tobytes())
                    self.assertEqual(result.getpixel((13,18)),im.getpixel((13,18)))
                    self.assertNotEqual(result.getpixel((12,18)),im.getpixel((12,18)))
            self.assertEqual(jar.read_bytes(),before)
            with zipfile.ZipFile(io.BytesIO(p.build_pack(root))) as archive:
                self.assertIn(p.CONTAINER_ROOT+"beacon.png",archive.namelist())

    def test_missing_local_client_falls_back(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(p.local_container_sprites(d),{})

    def test_wrong_version(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):p.install_pack(d,"1.20.1")
            self.assertFalse((Path(d)/"resourcepacks").exists())

    def test_bad_texture_does_not_prevent_other_local_textures(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            jar=root/"versions"/p.GAME_VERSION/(p.GAME_VERSION+".jar")
            jar.parent.mkdir(parents=True)
            valid=p.png(Image.new("RGBA",(16,16)))
            with zipfile.ZipFile(jar,"w") as archive:
                archive.writestr(p.CONTAINER_ROOT+p.COMPLEX_GUI_NAMES[0],b"bad")
                archive.writestr(p.CONTAINER_ROOT+p.COMPLEX_GUI_NAMES[1],valid)
            before=jar.read_bytes()
            with patch.object(p,"recolor_container",side_effect=[Image.DecompressionBombError("test"),valid]):
                entries=p.local_container_sprites(root)
            self.assertNotIn(p.CONTAINER_ROOT+p.COMPLEX_GUI_NAMES[0],entries)
            self.assertIn(p.CONTAINER_ROOT+p.COMPLEX_GUI_NAMES[1],entries)
            self.assertEqual(jar.read_bytes(),before)

    def test_local_client_reparse_folder_is_not_opened(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            jar = root / "versions" / p.GAME_VERSION / (p.GAME_VERSION + ".jar")
            jar.parent.mkdir(parents=True)
            jar.write_bytes(b"untouched")
            with patch.object(p, "_is_reparse", side_effect=lambda path: path == jar.parent), patch.object(p.zipfile, "ZipFile") as archive:
                self.assertEqual(p.local_container_sprites(root), {})
                archive.assert_not_called()

    def test_duplicate_local_texture_is_ignored(self):
        import warnings
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            jar = root / "versions" / p.GAME_VERSION / (p.GAME_VERSION + ".jar")
            jar.parent.mkdir(parents=True)
            first, second = [p.CONTAINER_ROOT + name for name in p.COMPLEX_GUI_NAMES[:2]]
            raw = p.png(Image.new("RGBA", (16, 16)))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with zipfile.ZipFile(jar, "w") as archive:
                    archive.writestr(first, raw)
                    archive.writestr(first, raw)
                    archive.writestr(second, raw)
            self.assertEqual(set(p.local_container_sprites(root)), {second})

    def test_oversized_existing_pack_is_preserved(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / "resourcepacks"
            folder.mkdir()
            target = folder / p.PACK_NAME
            target.write_bytes(b"custom resource pack")
            with patch.object(p, "MAX_PACK_BYTES", 8), patch.object(p, "build_pack", return_value=b"new"):
                with self.assertRaises(ValueError):
                    p.install_pack(root, p.GAME_VERSION)
            self.assertEqual(target.read_bytes(), b"custom resource pack")
            self.assertEqual(list(folder.iterdir()), [target])

if __name__=="__main__":unittest.main()
