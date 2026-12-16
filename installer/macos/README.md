# VWX FAILS 2.0.2 — macOS release candidate 1

**Candidate, not a production-certified Vectorworks installation.** All eleven
VSMs are byte-for-byte identical to the Windows 2.0.2 release
(tag `v2.0.2`, commit `25101907c39bbfd87a532d6da79724210d488d4b`).
The installer is a separate architecture-neutral Python 3.10+ port of
`installer/Setup.cs` and requires a working standalone Python installation.
It is not a signed/notarized .pkg/.app; no administrator rights, Rosetta,
network access, pip packages, or changes to the application bundle are required
by the installer itself.

## Install

1. If necessary, install current Python 3 from
   [python.org](https://www.python.org/downloads/macos/) (universal2 for both
   Apple Silicon and Intel). Verify `python3 --version` in Terminal. This
   installer does not install Python, command-line tools, or any dependency.
2. Start Vectorworks 2027. In **Tools > Workspaces > Workspaces**, select your
   actual workspace and click **Duplicate**. This creates a named local
   working copy and preserves the original. If a workspace is already a
   local user workspace you may use it directly, but a duplicate is strongly
   recommended for this candidate. Select **Reveal in Finder** and confirm
   the local file is a regular `.vww` file in your 2027 Workspaces folder.
   Check **Vectorworks > Preferences > User Folders** for any redirected
   user directory or workgroup plug-ins. Resolve shared/aliased copies
   separately; the installer never writes into those libraries.
3. Quit Vectorworks entirely (Command-Q, not just close the drawing).
   Unzip this distribution into a normal local folder. Keep its extracted
   files together.
4. Double-click **Install-VWX-FAILS.command**. Terminal opens; choose
   **1. Install 11 commands**, choose the duplicate/local workspace by number,
   review the list of paths, then confirm with **y**.
   No default workspace is guessed. Only the selected workspace menu changes;
   the updated user VSMs are available to all workspaces.
5. Open Vectorworks and choose that same workspace under **Tools > Workspaces**.
   Confirm the **VWX FAILS** menu has numbers 1 through 10, then 99.
   Try CHUCKLES NOTES first. Test the other tools on disposable drawings.
   If the Vectorworks unknown-developer prompt appears, verify each VSM against
   the trusted repository manifest and decide whether to enable these plug-ins.
   Do not disable Vectorworks security globally.

If Finder will not open the unsigned launcher, inspect it and run from Terminal
(with the extracted folder as the current directory):

```sh
/bin/bash ./Install-VWX-FAILS.command
# or, with a trusted Python installed:
python3 -I setup.py
```

Do not remove Gatekeeper protections or use sudo. The launcher does not change
security settings.

## Terminal options

From the extracted folder:

```sh
python3 -I setup.py --verify-package
python3 -I setup.py --list
python3 -I setup.py --workspace "Custom Spotlight copy" --dry-run
python3 -I setup.py --workspace "Custom Spotlight copy"
python3 -I setup.py --rollback --dry-run
python3 -I setup.py --rollback
```

`--yes` is available for the explicitly requested non-interactive action
(never selects a workspace automatically).
With an intentionally redirected, current-user-owned **local** 2027 user
folder, append `--user-folder "/absolute/path/to/2027"` to every command;
confirm the path in Vectorworks Preferences. It must contain Settings and
Workspaces. Never point at an application, system folder, or workgroup library.

## Scope and recovery

The documented Mac profile is
`~/Library/Application Support/Vectorworks/2027`.
It contains `Plug-Ins` and `Workspaces`. The installer detects an
existing case variant (e.g. Plug-ins) and rejects ambiguous case collisions.
It only accepts regular local VWW files; to use a stock/workgroup workspace,
first duplicate it inside Vectorworks. No Windows path or stock workspace is
assumed on Mac.

The supported layout is the XML family used by the Windows 2027 installer:
Menus, MenuBar and MenuItems, plus embedded-name-derived IDs and universal
names. It verifies these sections, rejects DTDs, namespaces, conflicting
definitions/placements, unreadable and non-XML workspaces, and verifies the
serialized XML round trip. It retains existing command definitions/shortcuts,
moves existing direct menu placements, maintains unrelated elements and
context menus, and keeps other entries in an existing VWX FAILS menu.
A new dedicated menu has the same ID as Windows. The output is UTF-8 XML; the
original bytes are retained in the backup. **The matching native Mac workspace
schema is not yet independently confirmed on a real 2027 Mac.** If preflight
fails, do not attempt to convert a native workspace by hand; report the error.

Upgrades find matching command identities in local VSMs (including nested
directories and differently named files) and consolidate them. Matching is
based on the MCVS embedded ASCII name rather than filename. Canonical installed
names match Windows. Manually changed internal identities cannot be identified.
Unknown files at canonical destinations, linked paths, Finder aliases and
ambiguous names block installation rather than modify shared content.

Backups are under `VWX FAILS Backups` inside the profile. Each changed file's
data fork is preserved as a numbered .bak file, with an XML journal containing
relative paths and before/after SHA-256. Backup metadata and workspace replacement metadata are copied using
macOS `cp -p` on native runs, but only data-fork hashes are verified. Fresh
VSMs use the authoritative payload data fork, not potentially stale resource
forks or attributes from an older VSM. The
installer stages each replacement next to its target, uses atomic rename and
checks the written hash. There is a persistent installer lock; leave
Vectorworks closed throughout. An identical reinstall creates no backup.

If a write fails, changed files are restored automatically. After interruption
or power loss, keep Vectorworks closed and use rollback before retrying; a
pending journal without a completion marker prevents another install. Rollback
applies to the most recent transaction, not the selected workspace. It restores
whole files (including the original workspace and removed VSM copies).
If a file has been edited after installation, rollback refuses by default;
the interactive launcher offers a second confirmation. For explicit CLI
override use `--rollback --force-changed`; this archives the current versions
in a recovery directory before overwriting them. Keep all backups until native
acceptance is complete.

If recovery itself fails, do not reopen Vectorworks or rerun install. Keep
the displayed backup directory and journal, then restore the listed backup
files manually with Vectorworks closed. Never delete backup directories to
silence recovery warnings. Empty directories and the lock file may remain
after rollback. Shared application/workgroup duplicate identities are outside
the installer scope.

## Native acceptance checklist

Run on a supported Apple Silicon and, where Vectorworks 2027 is available,
Intel Mac, using a duplicate workspace and disposable drawing:

- Confirm actual local .vww XML schema and identifier conventions using
  a Vectorworks-generated workspace with one manually placed VSM; run
  `--dry-run` and compare pre/post XML with Workspace Editor.
- Launch all eleven commands; verify Notes dialog text/line breaks (its
  existing source defines Windows-style CRLF, unchanged here), shortcuts,
  command names, menu order and duplicate elimination. Compare palette,
  context menu, other menus, and keyboard customizations before/after.
- Restart twice, including changing workspace then switching back. Confirm
  toolbar menus and macOS application-menu behavior, command security prompt,
  and that Vectorworks does not discard/rewrite the injected menu.
- Reinstall unchanged; confirm no additional backup. Move an old matching
  VSM into a local subfolder and rerun; confirm consolidation.
- Roll back and compare original files byte-for-byte; test a later workspace
  edit and verify the recovery archive. Test a case-sensitive APFS volume,
  Finder aliases, extended attributes/resource forks and Gatekeeper handling.
- Test all source commands on copies of real drawings, particularly resource
  auditing, fixture layer moves and dialog/shortcut behavior, on both
  architectures. Native Vectorworks script APIs are not emulated by the tests.

Do not mark this a stable Mac release until these tests pass.

## Sources / compatibility basis

- [2.0.2 Windows source](https://github.com/DesignNerd-MTG/VWX-FAILS/tree/v2.0.2)
- [Vectorworks 2027 User Folder preferences](https://app-help.vectorworks.net/2027/eng/VW2027_Guide/Preferences/Setting_Vectorworks_preferences.htm)
- [Vectorworks 2027 scripted plug-ins / Mac paths and aliases](https://app-help.vectorworks.net/2027/eng/VW2027_Guide/Scripts/Concept_Scripted_plug-ins.htm)
- [Vectorworks 2027 workspace customization / local copies](https://app-help.vectorworks.net/2027/eng/VW2027_Guide/Start/Customizing_workspaces.htm)
- [Vectorworks 2027 third-party plug-in security](https://app-help.vectorworks.net/2027/eng/VW2027_Guide/Start/Third-party_plug-in_security.htm)
- [Python macOS universal2 compatibility](https://docs.python.org/3/using/mac.html)
- [Vectorworks macOS 27 compatibility bulletin](https://forum.vectorworks.net/articles.html/articles/tech-bulletins/macos27-golden-gate/)
