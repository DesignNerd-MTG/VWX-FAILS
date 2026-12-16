#!/usr/bin/env python3
"""VWX FAILS 2.0.2 macOS candidate. Standard library only.

Port of installer/Setup.cs (v2.0.2); Windows code and payload are unchanged.
All workspace and plugin mutations are limited to the selected user profile.
"""
import argparse
import contextlib
import datetime
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
import uuid
from xml.dom import Node, minidom
from xml.etree import ElementTree as ET

VERSION = "2.0.2-macOS-rc1"
PREFIX = "net.vectorworks.workspaceitem."
MENU = PREFIX + "menu.E228D305-90A8-4B64-A568-E16F345D4323"
NUMBERS = [*range(1, 11), 99]
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
MANIFEST_RE = re.compile(r"^(plug-ins/[^/\n]+\.vsm)  ([0-9a-f]{64})$", re.M)


class InstallError(RuntimeError):
    pass


class DriftError(InstallError):
    pass


def digest(data):
    return "-" if data is None else hashlib.sha256(data).hexdigest()


def folded(name):
    return unicodedata.normalize("NFD", name).casefold()


def identity(data):
    # Setup.cs: MCVS signature, ASCII Pascal string at offset 6.
    if len(data) < 70 or data[:4] != b"MCVS" or not 0 < data[6] <= 63:
        return ""
    try:
        return data[7:7+data[6]].decode("ascii")
    except UnicodeDecodeError:
        return ""


def command_key(name):
    return PREFIX + "menuitem." + re.sub(
        r"[^a-zA-Z0-9_]", lambda m: "_x%02x" % ord(m[0]), name)


def payload(base):
    rows = MANIFEST_RE.findall((base / "PACKAGE_MANIFEST.txt").read_text(encoding="utf-8"))
    if len(rows) != 11 or [int(Path(p).name.split()[0]) for p, _ in rows] != NUMBERS:
        raise InstallError("Invalid package manifest or numbered order")
    files = {}
    for (relative, sha), number in zip(rows, NUMBERS):
        data = (base / relative).read_bytes()
        if digest(data) != sha:
            raise InstallError("Package hash mismatch: " + relative)
        name = identity(data)
        if (not name.startswith(str(number) + ("_" if number == 99 else " "))
                or not re.fullmatch(r"[ -~]+", name) or any(c in name for c in '/:\\')
                or folded(name) in {folded(k) for k in files}):
            raise InstallError("Invalid or duplicate embedded VSM identity: " + relative)
        files[name] = data
    return files


def elements(node, tag=None):
    return [n for n in node.childNodes if n.nodeType == Node.ELEMENT_NODE
            and (tag is None or n.tagName == tag)]


def one(node, tag, optional=False):
    matches = elements(node, tag)
    if not matches and optional:
        return None
    if len(matches) != 1:
        raise InstallError("Unsupported workspace: expected one " + tag)
    return matches[0]


def node_text(node):
    return "".join(n.data for n in node.childNodes
                   if n.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE))


def make(doc, name, value=None):
    element = doc.createElement(name)
    if value is not None:
        element.appendChild(doc.createTextNode(str(value)))
    return element


def signature(node):
    # Round-trip guard: all node content and attributes, including PI/comments.
    if node.nodeType == Node.ELEMENT_NODE:
        return (node.nodeType, node.tagName,
                sorted(node.attributes.items()), tuple(map(signature, node.childNodes)))
    if node.nodeType == Node.DOCUMENT_NODE:
        return (node.nodeType, tuple(map(signature, node.childNodes)))
    return (node.nodeType, node.nodeName, node.nodeValue)


def parse_workspace(source):
    # Reject DTDs/entities and non-XML/unsupported binary workspaces before editing.
    try:
        if source.startswith((b"\xff\xfe", b"\xfe\xff")):
            decoded = source.decode("utf-16")
        elif source.startswith((b"<\x00", b"\x00<")):
            decoded = source.decode("utf-16-le" if source.startswith(b"<\x00") else "utf-16-be")
        else:
            decoded = source.decode("utf-8-sig")
        if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", decoded, re.I):
            raise InstallError("DTD/entity workspaces are not supported")
        doc = minidom.parseString(source)
    except Exception as exc:
        if isinstance(exc, InstallError):
            raise
        raise InstallError("Unsupported workspace: not recognized XML; no files changed") from exc
    if doc.doctype or doc.documentElement.namespaceURI:
        raise InstallError("Unsupported workspace XML schema")
    return doc


def patch(source, keys):
    """Port Setup.Patch, preserving definitions, shortcuts and unrelated sections."""
    doc = parse_workspace(source)
    root = doc.documentElement
    menus, bar, defs = (one(root, name) for name in ("Menus", "MenuBar", "MenuItems"))
    if not elements(bar) or not elements(defs):
        raise InstallError("Unsupported workspace: empty MenuBar or MenuItems")
    matching = []
    for menu in elements(menus):
        name = one(menu, "DisplayName", optional=True)
        if name is not None and node_text(name).casefold() == "vwx fails":
            matching.append(menu)
    if len(matching) > 1:
        raise InstallError("Multiple VWX FAILS menus; resolve in Workspace Editor first")
    if matching:
        menu = matching[0]
        label = one(menu, "DisplayName")
        if node_text(label) != "VWX FAILS":
            while label.firstChild:
                label.removeChild(label.firstChild)
            label.appendChild(doc.createTextNode("VWX FAILS"))
    else:
        if elements(menus, MENU):
            raise InstallError("Menu ID conflict")
        menu = make(doc, MENU)
        for name, value in (("DisplayName", "VWX FAILS"), ("ResourceManagerID", 0),
                            ("MenuItems", None)):
            menu.appendChild(make(doc, name, value))
        menus.appendChild(menu)
    if len(elements(menus, menu.tagName)) != 1:
        raise InstallError("Duplicate menu identifier")
    destination = one(menu, "MenuItems")
    refs = elements(bar, menu.tagName)
    for duplicate in refs[1:]:
        if signature(refs[0]) != signature(duplicate):
            raise InstallError("Conflicting menu references")
        bar.removeChild(duplicate)
    if not refs:
        marker = elements(bar, PREFIX + "menu.New")
        ref = make(doc, menu.tagName)
        if marker:
            bar.insertBefore(ref, marker[0])
        else:
            bar.appendChild(ref)
    try:
        ids = {int(node_text(n)) for n in defs.getElementsByTagName("ResourceManagerID")}
    except ValueError as exc:
        raise InstallError("Unsupported ResourceManagerID") from exc
    next_id = max(200, max((n for n in ids if n < 2000), default=199) + 1)
    ordered = []
    for key in keys:
        universal = key[len(PREFIX + "menuitem."):]
        definition = one(defs, key, optional=True)
        if definition is None:
            while next_id in ids or next_id in (2000, 2001):
                next_id += 1
            definition = make(doc, key)
            definition.appendChild(make(doc, "ResourceManagerID", next_id))
            definition.appendChild(make(doc, "UniversalName", universal))
            defs.appendChild(definition)
            ids.add(next_id)
            next_id += 1
        elif node_text(one(definition, "UniversalName")) != universal:
            raise InstallError("Unexpected command definition: " + universal)
        placements = []
        for existing_menu in elements(menus):
            listing = one(existing_menu, "MenuItems", optional=True)
            if listing is not None:
                placements.extend(elements(listing, key))
        if len(placements) != len(menus.getElementsByTagName(key)):
            raise InstallError("Unsupported nested placement: " + universal)
        if placements and any(signature(ref) != signature(placements[0]) for ref in placements[1:]):
            raise InstallError("Conflicting duplicate command placements: " + universal)
        ordered.append(placements[0] if placements else make(doc, key))
        for ref in placements:
            ref.parentNode.removeChild(ref)
    first = destination.firstChild
    for ref in ordered:
        destination.insertBefore(ref, first) if first else destination.appendChild(ref)
    # No whitespace normalization or stripping; compare parsed output to intended DOM.
    result = doc.toxml(encoding="utf-8")
    check = parse_workspace(result)
    if signature(check) != signature(doc):
        raise InstallError("Workspace XML would change during serialization; no files changed")
    return result


def fsync_dir(path):
    # APFS/POSIX directory fsync; some filesystems do not support it.
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        try:
            os.fsync(fd)
        except OSError as exc:
            import errno
            if exc.errno not in (errno.EINVAL, errno.ENOTSUP):
                raise
    finally:
        os.close(fd)


def alias(path):
    if sys.platform != "darwin":
        return False
    # Finder aliases are regular files, not POSIX symlinks. FinderInfo flags
    # are big-endian at bytes 8..9 (kIsAlias = 0x8000).
    attrs = subprocess.run(["/usr/bin/xattr", str(path)], check=True,
                           capture_output=True, text=True)
    if "com.apple.FinderInfo" not in attrs.stdout.splitlines():
        return False
    outcome = subprocess.run(["/usr/bin/xattr", "-px", "com.apple.FinderInfo", str(path)],
                             check=True, capture_output=True, text=True)
    raw = bytes.fromhex(outcome.stdout)
    return len(raw) >= 10 and bool(int.from_bytes(raw[8:10], "big") & 0x8000)


def safe_entry(path):
    if path.is_symlink():
        raise InstallError("Linked path; resolve before installing: " + str(path))
    if path.exists():
        mode = path.lstat().st_mode
        if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
            raise InstallError("Unsupported file type: " + str(path))
        if alias(path):
            raise InstallError("Finder alias; resolve before installing: " + str(path))


def copy_metadata(source, dest):
    if sys.platform == "darwin":
        # macOS cp preserves resource forks, extended attributes, flags and mode.
        subprocess.run(["/bin/cp", "-p", str(source), str(dest)], check=True)
    else:
        shutil.copy2(source, dest)


def read(path):
    safe_entry(path)
    if not path.exists():
        return None
    if not path.is_file():
        raise InstallError("Expected regular file: " + str(path))
    return path.read_bytes()


def write_atomic(path, data, metadata=None):
    if data is None:
        path.unlink(missing_ok=True)
        fsync_dir(path.parent)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".vwxfails-", suffix=".tmp", dir=path.parent)
    temp = Path(name)
    os.close(fd)
    try:
        if metadata is not None:
            copy_metadata(metadata, temp)
        with temp.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        fsync_dir(path.parent)
    finally:
        temp.unlink(missing_ok=True)


def default_root():
    return Path.home() / "Library/Application Support/Vectorworks/2027"


def check_running():
    out = subprocess.run(["/bin/ps", "-axo", "comm="], check=True, capture_output=True, text=True)
    for line in out.stdout.splitlines():
        name = Path(line.strip()).name.casefold()
        if re.fullmatch(r"vectorworks(?:\s*2027)?(?:\.app)?", name):
            raise InstallError("Quit Vectorworks before continuing")


class Installer:
    def __init__(self, root, files):
        # Tests may inject a disposable profile. The public CLI checks macOS.
        self.root = Path(os.path.abspath(root))
        safe_entry(self.root)
        if not self.root.is_dir():
            raise InstallError("Start Vectorworks 2027 once, then quit; user folder not found")
        self.plugins = self.child_dir("Plug-Ins")
        self.workspaces = self.child_dir("Workspaces")
        self.backups = self.child_dir("VWX FAILS Backups")
        if not self.workspaces.is_dir():
            raise InstallError("No local Workspaces folder; save a copy using Vectorworks")
        self.files = files
        self.keys = [command_key(name) for name in files]
        self.before_write = lambda _: None

    def child_dir(self, name):
        matches = [p for p in self.root.iterdir() if folded(p.name) == folded(name)]
        if len(matches) > 1:
            raise InstallError("Ambiguous folder capitalization: " + name)
        path = matches[0] if matches else self.root / name
        safe_entry(path)
        if path.exists() and not path.is_dir():
            raise InstallError("Expected directory: " + str(path))
        return path

    def validate_target(self, path):
        try:
            rel = path.relative_to(self.root)
        except ValueError as exc:
            raise InstallError("Destination outside profile") from exc
        if ".." in rel.parts or not (
            (path.parent == self.workspaces and path.suffix.casefold() == ".vww")
            or (self.plugins in path.parents and path.suffix.casefold() == ".vsm")
        ):
            raise InstallError("Invalid backup destination: " + str(path))
        current = self.root
        safe_entry(current)
        for part in rel.parts:
            current = current / part
            safe_entry(current)
        return path

    def workspace_choices(self):
        choices = {}
        for path in self.workspaces.iterdir():
            if path.suffix.casefold() == ".vww":
                safe_entry(path)
                if not path.is_file():
                    raise InstallError("Workspace is not a regular file: " + str(path))
                key = folded(path.name)
                if key in choices:
                    raise InstallError("Ambiguous workspace capitalization: " + path.name)
                choices[key] = path
        return sorted(choices.values(), key=lambda p: folded(p.name))

    def select_workspace(self, name):
        matches = [p for p in self.workspace_choices()
                   if folded(name) in (folded(p.name), folded(p.stem))]
        if len(matches) != 1:
            raise InstallError("Select a local workspace by exact name (see --list)")
        return matches[0]

    def scan(self, directory):
        safe_entry(directory)
        if not directory.exists():
            return
        for path in directory.iterdir():
            safe_entry(path)
            if path.is_dir():
                yield from self.scan(path)
            elif path.suffix.casefold() == ".vsm":
                yield path

    def plan(self, workspace):
        return self.plan_with_expected(workspace)[0]

    def plan_with_expected(self, workspace):
        self.validate_target(workspace)
        original = read(workspace)
        if original is None:
            raise InstallError("Workspace disappeared")
        changes = {workspace: patch(original, self.keys)}
        seen = {workspace: original}
        known = {folded(name): name for name in self.files}
        top = {}
        for path in self.scan(self.plugins):
            if path.parent == self.plugins:
                top.setdefault(folded(path.name), []).append(path)
            raw = read(path)
            name = identity(raw)
            if folded(name) in known:
                changes[path] = None
                seen[path] = raw
        for name, data in self.files.items():
            matches = top.get(folded(name + ".vsm"), [])
            if len(matches) > 1:
                raise InstallError("Ambiguous VSM filename: " + name)
            target = matches[0] if matches else self.plugins / (name + ".vsm")
            self.validate_target(target)
            if target.exists() and target not in changes:
                raise InstallError("Unrecognized file at destination: " + str(target))
            if target in changes:
                if folded(identity(seen[target])) != folded(name):
                    raise InstallError("Different VSM identity at destination: " + str(target))
            else:
                seen[target] = read(target)
                if seen[target] is not None:
                    raise DriftError("File appeared during preview: " + str(target))
            changes[target] = data
        for path, raw in seen.items():
            if digest(read(path)) != digest(raw):
                raise DriftError("File changed during preview: " + str(path))
        changes = {path: data for path, data in changes.items() if digest(seen[path]) != digest(data)}
        return changes, {path: digest(seen[path]) for path in changes}

    @contextlib.contextmanager
    def lock(self):
        path = self.root / ".vwxfails-macos.lock"
        safe_entry(path)
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise InstallError("Another installer is running") from exc
            yield
        finally:
            os.close(fd)

    def journals(self):
        safe_entry(self.backups)
        if not self.backups.exists():
            return []
        found = []
        for directory in self.backups.iterdir():
            safe_entry(directory)
            if not directory.is_dir():
                continue
            log = directory / "pending.xml"
            safe_entry(log)
            if log.is_file():
                found.append(directory)
        return sorted(found, reverse=True)

    def latest(self):
        logs = self.journals()
        return logs[0] if logs else None

    def apply(self, changes, restoring=False, expected=None, metadata=None):
        metadata = metadata or {}
        before = {}
        for path, data in changes.items():
            self.validate_target(path)
            old = read(path)
            if expected is not None and digest(old) != expected[path]:
                raise DriftError("File changed since preview: " + str(path))
            if digest(old) != digest(data):
                before[path] = old
        if not before:
            return None
        self.backups.mkdir(exist_ok=True)
        safe_entry(self.backups)
        directory = self.backups / (datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y%m%d-%H%M%S-%f") + "-" + uuid.uuid4().hex[:8])
        directory.mkdir(mode=0o700)
        journal = ET.Element("backup", version=VERSION, type="rollback" if restoring else "install")
        backups = {}
        for index, (path, data) in enumerate(before.items()):
            snapshot = directory / f"{index}.bak"
            if data is not None:
                copy_metadata(path, snapshot)
                if digest(read(snapshot)) != digest(data):
                    raise DriftError("File changed during backup: " + str(path))
                with snapshot.open("rb") as handle:
                    os.fsync(handle.fileno())
                backups[path] = snapshot
            ET.SubElement(journal, "file", path=str(path.relative_to(self.root)),
                          before=digest(data), after=digest(changes[path]))
        log = directory / ("recovery.xml" if restoring else "pending.xml")
        write_atomic(log, ET.tostring(journal, encoding="utf-8", xml_declaration=True))
        fsync_dir(self.backups)
        written = []
        try:
            for path, data in before.items():
                self.before_write(len(written))
                self.validate_target(path)
                if digest(read(path)) != digest(data):
                    raise DriftError("File changed during transaction: " + str(path))
                # Mark before attempting I/O: even a post-replace fsync failure
                # must be included in automatic recovery.
                written.append(path)
                # Fresh VSMs use only the authoritative payload data fork,
                # never a stale resource fork or quarantine flag from an old VSM.
                # Workspace replacement retains existing metadata; rollback
                # explicitly uses metadata from the original snapshot.
                carried = metadata.get(path)
                if not restoring and path.suffix.casefold() == ".vww":
                    carried = backups.get(path)
                write_atomic(path, changes[path], carried)
                if digest(read(path)) != digest(changes[path]):
                    raise InstallError("Write verification failed: " + str(path))
            if not restoring:
                write_atomic(directory / "complete", b"complete\n")
        except BaseException:
            failures = []
            for path in reversed(written):
                try:
                    self.validate_target(path)
                    write_atomic(path, before[path], backups.get(path))
                    if digest(read(path)) != digest(before[path]):
                        raise InstallError("Restore verification failed")
                except BaseException:
                    failures.append(str(path))
            if failures:
                raise InstallError("Incomplete automatic recovery; keep Vectorworks closed. "
                                   "Backup: " + str(directory) + "; failed: " + ", ".join(failures))
            os.replace(log, directory / "aborted.xml")
            fsync_dir(directory)
            raise
        return directory

    def require_complete(self):
        latest = self.latest()
        if latest is not None and not (latest / "complete").is_file():
            raise InstallError("Incomplete previous transaction. Roll back before reinstalling")

    def install(self, workspace, expected=None):
        self.require_complete()
        changes, current = self.plan_with_expected(workspace)
        if expected is not None and current != expected:
            raise DriftError("Installation plan changed since preview; run again")
        return self.apply(changes, expected=current)

    def rollback_plan(self, allow_changed=False):
        directory = self.latest()
        if directory is None:
            raise InstallError("No backup available")
        log = directory / "pending.xml"
        journal = ET.fromstring(read(log))
        if journal.tag != "backup" or journal.get("version") != VERSION or journal.get("type") != "install":
            raise InstallError("Unrecognized backup journal")
        undo, expected, metadata = {}, {}, {}
        for index, row in enumerate(journal):
            if row.tag != "file":
                raise InstallError("Invalid journal entry")
            relative = Path(row.attrib["path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise InstallError("Invalid backup destination")
            path = self.validate_target(self.root / relative)
            if path in undo:
                raise InstallError("Duplicate journal destination")
            snapshot = directory / f"{index}.bak"
            old = read(snapshot)
            if digest(old) != row.attrib["before"]:
                raise InstallError("Damaged backup: " + str(snapshot))
            if row.attrib["after"] != "-" and not HASH_RE.fullmatch(row.attrib["after"]):
                raise InstallError("Invalid journal hash")
            current = digest(read(path))
            if not allow_changed and current not in (row.attrib["after"], digest(old)):
                raise DriftError("Files changed after installation. Rollback would replace later edits. "
                                 "Use --force-changed only after reviewing; current bytes are backed up.")
            undo[path] = old
            expected[path] = current
            if old is not None:
                metadata[path] = snapshot
        if not undo:
            raise InstallError("Empty backup")
        return directory, undo, expected, metadata

    def rollback(self, allow_changed=False, preview=None):
        directory, undo, expected, metadata = self.rollback_plan(allow_changed)
        if preview is not None and (directory, expected) != preview:
            raise DriftError("Rollback plan changed since preview; run again")
        recovery = self.apply(undo, restoring=True, expected=expected, metadata=metadata)
        os.replace(directory / "pending.xml", directory / "restored.xml")
        fsync_dir(directory)
        return recovery


def package_base():
    located = Path(__file__).resolve().parent
    return located if (located / "PACKAGE_MANIFEST.txt").is_file() else located.parents[1]


def confirm(prompt):
    return input(prompt + " [y/N] ").strip().casefold() in ("y", "yes")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", help="Exact local workspace filename or name")
    parser.add_argument("--list", action="store_true", help="List local workspaces")
    parser.add_argument("--rollback", action="store_true", help="Undo most recent install")
    parser.add_argument("--force-changed", action="store_true", help="Allow rollback of later edits")
    parser.add_argument("--dry-run", action="store_true", help="Validate and display changes without writing")
    parser.add_argument("--yes", action="store_true", help="Confirm requested action non-interactively")
    parser.add_argument("--user-folder", type=Path, help="Explicit relocated LOCAL Vectorworks 2027 profile")
    parser.add_argument("--verify-package", action="store_true", help="Verify payload only")
    options = parser.parse_args(argv)
    if sum(bool(x) for x in (options.list, options.rollback, options.workspace, options.verify_package)) > 1:
        parser.error("Choose one action")
    if options.force_changed and not options.rollback:
        parser.error("--force-changed requires --rollback")
    files = payload(package_base())
    if options.verify_package:
        print("Verified all 11 manifest hashes, embedded identities and menu order")
        return 0
    if sys.platform != "darwin":
        raise InstallError("This installer is for macOS; no files changed")
    if os.geteuid() == 0:
        raise InstallError("Do not run as root or with sudo")
    root = options.user_folder or default_root()
    if options.user_folder and not (root / "Settings").is_dir():
        raise InstallError("Explicit profile must contain Vectorworks Settings and Workspaces")
    if not root.is_dir() or root.stat().st_uid != os.geteuid():
        raise InstallError("Select an existing, current-user-owned local Vectorworks 2027 profile")
    if Path("/Applications") in root.resolve().parents or Path("/System") in root.resolve().parents:
        raise InstallError("Do not select an application or system directory")
    installer = Installer(root, files)
    print(f"VWX FAILS {VERSION}\nProfile: {installer.root}")
    if options.list:
        for path in installer.workspace_choices():
            print(path.name)
        return 0
    check_running()
    rollback = options.rollback
    chosen = options.workspace
    if chosen is None and not rollback:
        if not sys.stdin.isatty():
            parser.error("Provide --workspace or --rollback")
        print("1. Install 11 commands\n2. Roll back last install\nEnter to quit")
        action = input("Action: ").strip()
        if action not in ("1", "2"):
            return 0
        rollback = action == "2"
        if not rollback:
            choices = installer.workspace_choices()
            if not choices:
                raise InstallError("Save a local copy of your workspace in Vectorworks before installing")
            for index, path in enumerate(choices, 1):
                print(f"{index}. {path.name}")
            choice = input("Workspace number: ").strip()
            if not choice.isdecimal() or not 1 <= int(choice) <= len(choices):
                raise InstallError("No workspace selected")
            chosen = choices[int(choice)-1].name
    if rollback:
        force = options.force_changed
        try:
            directory, undo, preview_hashes, _ = installer.rollback_plan(force)
        except DriftError:
            if options.dry_run or options.yes or not sys.stdin.isatty() or not confirm(
                "Later edits detected; restore previous bytes and archive current files?"):
                raise
            force = True
            directory, undo, preview_hashes, _ = installer.rollback_plan(force)
        print("Rollback backup:", directory)
        for path in undo:
            print("  Restore:", path.relative_to(installer.root))
        if options.dry_run or not (options.yes or confirm("Restore this backup?")):
            return 0
        with installer.lock():
            check_running()
            if installer.latest() != directory:
                raise DriftError("Latest backup changed since preview")
            recovery = installer.rollback(force, preview=(directory, preview_hashes))
        print("Restored. Recovery archive:", recovery or "No changed bytes")
    else:
        workspace = installer.select_workspace(chosen)
        installer.require_complete()
        changes, expected = installer.plan_with_expected(workspace)
        for path, data in changes.items():
            print("  " + ("Remove duplicate: " if data is None else "Write: ") +
                  str(path.relative_to(installer.root)))
        if not changes:
            print("Already installed; no changes or new backup")
            return 0
        if options.dry_run or not (options.yes or confirm("Install all eleven commands in this workspace?")):
            return 0
        with installer.lock():
            check_running()
            directory = installer.install(workspace, expected)
        print("Installed. Backup:", directory)
        print("Open Vectorworks and select the same workspace under Tools > Workspaces.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (InstallError, OSError, ValueError, ET.ParseError, subprocess.SubprocessError) as exc:
        print("VWX FAILS:", exc, file=sys.stderr)
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.", file=sys.stderr)
        sys.exit(130)
