# Install VWX FAILS 2.0.2 on Windows

1. Start Vectorworks 2027 at least once, then quit it. If your workgroup already supplies these commands, resolve those copies first. Setup never edits shared folders.
2. [Download VWX-FAILS-2.0.2.exe](https://github.com/DesignNerd-MTG/VWX-FAILS/raw/main/dist/VWX-FAILS-2.0.2.exe) from GitHub. This unsigned x64 executable contains all eleven VSMs. No administrator rights or Python installation required. Check its SHA-256 against PACKAGE_MANIFEST.txt if prompted by Windows.
3. Run it, choose **your workspace** and click **Install 11 commands**. Spotlight is the default selection. Restart Vectorworks and select the same name under **Tools → Workspaces**.
4. Open **VWX FAILS** and try **99_CHUCKLES NOTES**. Test drawing changes on a copy.

## Scope and upgrades

Supports the standard user folder `%APPDATA%\Nemetschek\Vectorworks\2027` and stock workspaces under `%ProgramFiles%\Vectorworks 2027\Workspaces`. For a shared workspace, first duplicate it locally in Vectorworks. Do not use setup with a redirected Vectorworks user folder.

Setup uses the local workspace if present, otherwise creates a user copy of the stock workspace. Only the chosen workspace menu changes. Run again for other workspaces. Existing placements of these eleven commands move into VWX FAILS. Existing definitions and shortcuts remain. Unrelated commands stay in place.

Run the new installer to upgrade. It matches VSMs by internal name anywhere under the local Plug-ins folder, backs up matching files including local edits, and installs one copy per command using the internal name as the filename. Manually renamed internal commands cannot be identified. Plug-in updates affect all workspaces for this user.

## Undo

Quit Vectorworks. Reopen setup and click **Roll back last install**. Confirm the latest backup, regardless of the workspace selected. Repeat for earlier changes. An identical reinstall does not consume a rollback step. If files changed later, setup warns before replacing those files and saves their current bytes in a recovery folder. This restores whole files, including the workspace if it was changed.

Backups live under `VWX FAILS Backups` inside the user folder. Keep these folders. Each XML journal maps entries in order to 0.bak, 1.bak and so on. A dash in the before field means the file did not exist. Setup attempts automatic restoration after a write error. After a power loss, keep Vectorworks closed and run rollback before retrying.

## Manual alternatives and plug-in maintenance


### Python script resources

1. Open or create a Vectorworks script palette.
2. Create one Python Script Resource for each desired tool.
3. Open the matching file from src/ and paste its complete contents into the
   script editor.
4. Keep the numbered shelf order shown in README.md.
5. Test resource-changing tools on a duplicate file first.

Updating a file in src/ does not automatically update an existing Script
Resource or installed VSM. Update whichever deployed copy Vectorworks is
actually running.


========================================================================
SOURCE / VSM RELEASE RULE
========================================================================

Every published shelf tool should have one pair:

    src/<number and descriptive name and tool version>.py
    plug-ins/<same number and descriptive name and tool version>.vsm

The source and VSM must use the same versioned base filename. The version is
the independent tool version, not the VWX FAILS collection version.

When a tool changes:

1. Update and test the canonical Python source.
2. Update 99 CHUCKLES NOTES in the same release when the tool inventory,
   version, workflow, warnings, or limitations changed.
3. Rebuild the VSM from that final source.
4. Verify the source and VSM versions.
5. Update README.md, INSTALL.md when needed, and PACKAGE_MANIFEST.txt.
6. Publish the source and VSM together.


========================================================================
NEXT VSM REBUILD: DISPLAY-NAME STANDARD
========================================================================

The 2.0.1 patch refreshes the embedded Python source in the four changed VSMs
while preserving their existing command metadata and icons. Container and
source-parity checks are automated; native Vectorworks loading has not been
validated for this patch. The other seven VSMs are unchanged.

When each plug-in is next rebuilt in Vectorworks, use these descriptive command
names so the acronyms remain recognizable without hiding what the tools do:

1  RESOURCE AUDITOR v2.7.1
2  MINDREADER v5.0.1
3  MINDREADER ACCESSORY AUTOPSY v1.0
4  HYPERLINK REBUILDER v2.0
5  S.H.I.T. — STIRRUP HANGER INSERTION TRICK v1.3
6  FIXTURE TYPE TO NEW LAYER v1.2.1
7  LIGHTING DEVICE ATTRIBUTES v1.5
8  DR. DOOM — DRAWING REVIEW, DIAGNOSTICS, ORGANIZATION & OBJECT MANIPULATION v1.2
9  PICK A UNIT! ANY UNIT! v1.0.2
10 F.I.N.G. — FILE INVENTORY NORMALIZATION GOVERNOR v1.0
99 CHUCKLES NOTES v1.0.4

Keep the shelf number first and keep CHUCKLES NOTES last.
