"""Cross-platform filesystem and XML tests for the Mac installer candidate."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch as mock
from xml.dom import minidom
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("macsetup", ROOT / "installer/macos/setup.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def workspace(keys):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<?test preserve?><Workspace><Menus><Old><DisplayName>Old</DisplayName>'
            f'<MenuItems><Other/><{keys[0]} shortcut="Q"/></MenuItems></Old></Menus>'
            f'<MenuBar><Old/><{s.PREFIX}menu.New/></MenuBar>'
            f'<MenuItems><{keys[0]}><UniversalName>{keys[0].split("menuitem.")[1]}</UniversalName>'
            f'<ResourceManagerID>300</ResourceManagerID><Shortcut>Q</Shortcut></{keys[0]}>'
            f'<Other><ResourceManagerID>301</ResourceManagerID></Other></MenuItems>'
            f'<Palettes><!--keep--><Position x="1" y="2">café</Position></Palettes>'
            f'<ContextMenus><Context><MenuItems><{keys[0]}/></MenuItems></Context></ContextMenus>'
            f'</Workspace>').encode()


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="VWX fails test ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "Library/Application Support/Vectorworks/2027"
        self.ws = self.root / "Workspaces/Custom Spotlight.vww"
        self.ws.parent.mkdir(parents=True)
        self.plugins = self.root / "Plug-Ins"
        self.plugins.mkdir()
        self.files = s.payload(ROOT)
        self.installer = s.Installer(self.root, self.files)
        self.original = workspace(self.installer.keys)
        self.ws.write_bytes(self.original)

    def installed(self):
        return list(self.plugins.rglob("*.vsm"))

    def install(self):
        return self.installer.install(self.ws)

    def test_payload_original_identity_order(self):
        self.assertEqual([int(name.split()[0].split("_")[0]) for name in self.files], s.NUMBERS)
        self.assertEqual(len(self.files), 11)
        self.assertIn("99_CHUCKLES NOTES", self.files)
        self.assertIn("10 FING  File Inventory Normalization Governor", self.files)

    def test_tampered_package(self):
        base = Path(self.temp.name) / "payload"
        shutil.copytree(ROOT / "plug-ins", base / "plug-ins")
        shutil.copy2(ROOT / "PACKAGE_MANIFEST.txt", base)
        first = next((base / "plug-ins").glob("*.vsm"))
        first.write_bytes(first.read_bytes() + b"oops")
        with self.assertRaises(s.InstallError):
            s.payload(base)

    def test_install_round_trip_shortcut_and_order(self):
        directory = self.install()
        result = self.ws.read_bytes()
        doc = ET.fromstring(result)
        menu = doc.find("Menus/" + s.MENU)
        self.assertEqual([e.tag for e in menu.find("MenuItems")], self.installer.keys)
        self.assertEqual([e.tag for e in doc.find("MenuBar")], ["Old", s.MENU, s.PREFIX+"menu.New"])
        self.assertEqual(menu.find("MenuItems")[0].attrib, {"shortcut": "Q"})
        self.assertEqual(doc.find("MenuItems/"+self.installer.keys[0]+"/Shortcut").text, "Q")
        self.assertIsNotNone(doc.find("Menus/Old/MenuItems/Other"))
        self.assertEqual(ET.tostring(doc.find("ContextMenus")), ET.tostring(ET.fromstring(self.original).find("ContextMenus")))
        self.assertIn(b"<!--keep-->", result)
        self.assertIn(b"<?test preserve?>", result)
        self.assertEqual(len(self.installed()), 11)
        for name, data in self.files.items():
            self.assertEqual((self.plugins / (name+".vsm")).read_bytes(), data)
        self.assertEqual(s.patch(result, self.installer.keys), result)
        self.assertIsNone(self.install())
        self.assertEqual(self.installer.latest(), directory)
        self.installer.rollback()
        self.assertEqual(self.ws.read_bytes(), self.original)
        self.assertEqual(self.installed(), [])
        self.assertIsNone(self.installer.latest())

    def test_existing_menu_and_unrelated_children(self):
        keys = self.installer.keys
        first = s.patch(self.original, keys)
        doc = minidom.parseString(first)
        menu = doc.getElementsByTagName(s.MENU)[0]
        listing = s.one(menu, "MenuItems")
        listing.appendChild(doc.createElement("CustomItem"))
        # Duplicate identical placement in another menu and bar, not shortcut definition.
        old = doc.getElementsByTagName("Old")[0]
        s.one(old, "MenuItems").appendChild(listing.firstChild.cloneNode(True))
        s.one(doc.documentElement, "MenuBar").appendChild(doc.createElement(s.MENU))
        result = s.patch(doc.toxml(encoding="utf-8"), keys)
        x = ET.fromstring(result)
        self.assertEqual([e.tag for e in x.find("Menus/"+s.MENU+"/MenuItems")], keys+["CustomItem"])
        self.assertEqual(len(x.findall("MenuBar/"+s.MENU)), 1)
        self.assertEqual(len(x.findall("Menus//"+keys[0])), 1)

    def test_utf16_and_non_ascii(self):
        source = self.original.decode().replace('encoding="UTF-8"', 'encoding="UTF-16"').encode("utf-16")
        after = s.patch(source, self.installer.keys)
        self.assertIn("café".encode(), after)
        self.assertEqual(after, s.patch(after, self.installer.keys))

    def test_wrong_schema_and_conflicts_no_write(self):
        for malformed in (b"binary workspace", b"<Workspace/>",
                          b'<!DOCTYPE Workspace [<!ENTITY x "no">]><Workspace/>',
                          self.original.replace(b"<Menus>", b"<Menus/><Menus>"),
                          self.original.replace(b"<UniversalName>", b"<UniversalName>WRONG")):
            with self.subTest(malformed=malformed[:64]):
                self.ws.write_bytes(malformed)
                with self.assertRaises(s.InstallError):
                    self.install()
                self.assertEqual(self.ws.read_bytes(), malformed)
                self.assertEqual(self.installed(), [])
                self.assertIsNone(self.installer.latest())

    def test_upgrade_matches_embedded_name_and_keeps_unrelated(self):
        name, data = next(iter(self.files.items()))
        old = self.plugins / "older folder" / "old name.VSM"
        old.parent.mkdir()
        old.write_bytes(data+b"old")
        other = self.plugins / "Other.vsm"
        other.write_bytes(b"some unrelated plugin")
        self.install()
        self.assertFalse(old.exists())
        self.assertEqual(other.read_bytes(), b"some unrelated plugin")
        self.assertEqual((self.plugins / (name+".vsm")).read_bytes(), data)
        self.installer.rollback()
        self.assertEqual(old.read_bytes(), data+b"old")
        self.assertFalse((self.plugins / (name+".vsm")).exists())
        self.assertEqual(other.read_bytes(), b"some unrelated plugin")

    def test_case_variant_existing_destination(self):
        name, data = next(iter(self.files.items()))
        old = self.plugins / (name.lower()+".VSM")
        old.write_bytes(data+b"old")
        self.install()
        self.assertEqual(old.read_bytes(), data)
        self.assertEqual(len(list(self.plugins.iterdir())), 11)
        self.installer.rollback()
        self.assertEqual(old.read_bytes(), data+b"old")

    def test_unrecognized_collision(self):
        name = next(iter(self.files))
        collision = self.plugins / (name+".vsm")
        collision.write_bytes(b"not a matching vsm")
        with self.assertRaisesRegex(s.InstallError, "Unrecognized"):
            self.install()
        self.assertEqual(collision.read_bytes(), b"not a matching vsm")
        self.assertEqual(self.ws.read_bytes(), self.original)

    def test_symlink_and_finder_alias(self):
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        link = self.plugins/"link"
        link.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(s.InstallError, "Linked"):
            self.install()
        link.unlink()
        alias = self.plugins / "alias"
        alias.write_bytes(b"x")
        with mock.object(s, "alias", side_effect=lambda path: path == alias):
            with self.assertRaisesRegex(s.InstallError, "Finder alias"):
                self.install()
        self.assertEqual(list(outside.iterdir()), [])

    def test_folder_case_variants(self):
        self.plugins.rename(self.root/"Plug-ins")
        self.assertEqual(s.Installer(self.root, self.files).plugins.name, "Plug-ins")

    def test_failure_restores_changed_and_new_files(self):
        name, data = next(iter(self.files.items()))
        old = self.plugins / "old.vsm"
        old.write_bytes(data+b"old")
        def failure(index):
            if index == 5:
                raise OSError("simulated")
        self.installer.before_write = failure
        with self.assertRaisesRegex(OSError, "simulated"):
            self.install()
        self.assertEqual(self.ws.read_bytes(), self.original)
        self.assertEqual(old.read_bytes(), data+b"old")
        self.assertEqual(self.installed(), [old])
        self.assertIsNone(self.installer.latest())

    def test_post_write_failure_restores(self):
        real = s.write_atomic
        triggered = False
        def after_replace(path, data, metadata=None):
            nonlocal triggered
            real(path, data, metadata)
            if path == self.ws and not triggered:
                triggered = True
                raise OSError("post-write failure")
        with mock.object(s, "write_atomic", side_effect=after_replace):
            with self.assertRaisesRegex(OSError, "post-write failure"):
                self.install()
        self.assertEqual(self.ws.read_bytes(), self.original)
        self.assertEqual(self.installed(), [])

    def test_drift_recovery_and_second_workspace(self):
        first = self.install()
        ws2 = self.ws.parent / "Second.vww"
        ws2.write_bytes(self.original)
        second = self.installer.install(ws2)
        self.assertNotEqual(first, second)
        self.assertEqual(self.installer.latest(), second)
        ws2.write_bytes(ws2.read_bytes()+b" ")
        later = ws2.read_bytes()
        with self.assertRaises(s.DriftError):
            self.installer.rollback()
        recovery = self.installer.rollback(True)
        self.assertEqual(ws2.read_bytes(), self.original)
        self.assertEqual((recovery/"0.bak").read_bytes(), later)
        self.assertEqual(self.installer.latest(), first)
        self.assertEqual(len(self.installed()), 11)
        self.installer.rollback()
        self.assertEqual(self.installed(), [])

    def test_partial_transaction_recovery(self):
        directory = self.install()
        (directory/"complete").unlink()
        with self.assertRaisesRegex(s.InstallError, "Incomplete"):
            self.install()
        self.installer.rollback()
        self.assertEqual(self.ws.read_bytes(), self.original)
        self.assertEqual(self.installed(), [])

    def test_corrupt_backup_and_path_traversal(self):
        directory = self.install()
        current = self.ws.read_bytes()
        snapshot = directory/"0.bak"
        original = snapshot.read_bytes()
        snapshot.write_bytes(b"damaged")
        with self.assertRaisesRegex(s.InstallError, "Damaged"):
            self.installer.rollback()
        snapshot.write_bytes(original)
        log = directory/"pending.xml"
        tree = ET.parse(log)
        tree.getroot()[0].set("path", "../outside.vww")
        tree.write(log)
        with self.assertRaisesRegex(s.InstallError, "Invalid backup destination"):
            self.installer.rollback()
        self.assertEqual(self.ws.read_bytes(), current)
        self.assertEqual(len(self.installed()), 11)

    def test_lock(self):
        with self.installer.lock():
            with self.assertRaisesRegex(s.InstallError, "Another"):
                with self.installer.lock():
                    pass

    def test_preview_does_not_write(self):
        plan = self.installer.plan(self.ws)
        self.assertEqual(len(plan), 12)
        self.assertEqual(self.ws.read_bytes(), self.original)
        self.assertEqual(self.installed(), [])
        self.assertFalse(self.installer.backups.exists())
        self.assertEqual(self.installer.select_workspace("custom spotlight"), self.ws)

    def test_changed_preview_refused(self):
        plan = self.installer.plan(self.ws)
        expected = {p: s.digest(s.read(p)) for p in plan}
        self.ws.write_bytes(self.original+b" ")
        with self.assertRaises(s.DriftError):
            self.installer.install(self.ws, expected)

    def test_process_guard(self):
        class Output:
            stdout = "/Applications/Vectorworks 2027/Vectorworks 2027.app/Contents/MacOS/Vectorworks\n"
        with mock.object(s.subprocess, "run", return_value=Output()):
            with self.assertRaisesRegex(s.InstallError, "Quit Vectorworks"):
                s.check_running()

    def test_default_profile_path(self):
        self.assertEqual(s.default_root(), Path.home()/"Library/Application Support/Vectorworks/2027")

    @unittest.skipUnless(sys.platform == "darwin", "native macOS only")
    def test_native_macos_cli_and_metadata(self):
        (self.root/"Settings").mkdir()
        subprocess.run(["/usr/bin/xattr", "-w", "com.vwxfails.test", "workspace", str(self.ws)], check=True)
        def attribute():
            return subprocess.check_output(["/usr/bin/xattr", "-p", "com.vwxfails.test", str(self.ws)])
        cmd = [sys.executable, "-I", str(ROOT/"installer/macos/setup.py"), "--user-folder", str(self.root)]
        subprocess.run(cmd+["--workspace", self.ws.name, "--dry-run"], check=True)
        self.assertEqual(self.ws.read_bytes(), self.original)
        subprocess.run(cmd+["--workspace", self.ws.name, "--yes"], check=True)
        self.assertEqual(attribute().strip(), b"workspace")
        self.assertEqual(len(self.installed()), 11)
        subprocess.run(cmd+["--workspace", self.ws.name, "--yes"], check=True)
        self.assertEqual(len(self.installer.journals()), 1)
        subprocess.run(cmd+["--rollback", "--yes"], check=True)
        self.assertEqual(self.ws.read_bytes(), self.original)
        self.assertEqual(attribute().strip(), b"workspace")
        self.assertEqual(self.installed(), [])


if __name__ == "__main__":
    unittest.main()
