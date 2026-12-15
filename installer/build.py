"""Build one offline Windows executable from the checked-in VSM exports."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
os.chdir(root)
manifest = Path("PACKAGE_MANIFEST.txt").read_text(encoding="utf8")
rows = re.findall(r"^(plug-ins/.+\.vsm)  ([a-f0-9]{64})$", manifest, re.M)
if [int(p.split("/")[1].split()[0]) for p, _ in rows] != [*range(1, 11), 99]:
    raise ValueError("Bad menu order")
compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
with tempfile.TemporaryDirectory() as tmp:
    payload = Path(tmp) / "payload.zip"
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as z:
        for p, digest in rows:
            raw = Path(p).read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(p)
            z.writestr(zipfile.ZipInfo(digest + "/" + Path(p).name), raw, zipfile.ZIP_DEFLATED)
    for test in (False, True):
        args = [str(compiler), "/nologo", "/optimize+", "/r:System.IO.Compression.dll",
                "/r:System.Xml.Linq.dll", "/resource:" + str(payload) + ",payload"]
        args.insert(1, "/platform:x64")
        if test:
            args += ["/main:Checks", "/out:" + tmp + "\\checks.exe", "tests\\Checks.cs"]
        else:
            args += ["/target:winexe", "/out:VWX-FAILS-2.0.2.exe"]
        subprocess.run(args + ['installer\\Setup.cs'], check=True)
    subprocess.run([tmp + "\\checks.exe"], check=True)
print(hashlib.sha256(Path("VWX-FAILS-2.0.2.exe").read_bytes()).hexdigest())
