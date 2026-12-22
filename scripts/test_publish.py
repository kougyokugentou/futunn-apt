"""Offline integration smoke test with a disposable GPG key and synthetic DEB."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("publish", SCRIPT / "publish.py")
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)

class PublishTest(unittest.TestCase):
    def test_publication_refresh_and_rotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prior_cwd = Path.cwd()
            original_env = os.environ.copy()
            try:
                os.chdir(root)
                (root / "scripts").mkdir()
                shutil.copyfile(SCRIPT / "index.html", root / "scripts/index.html")
                pkg = root / "fake"
                (pkg / "DEBIAN").mkdir(parents=True)
                (pkg / "DEBIAN/control").write_text(
                    "Package: ftnn-desktop\nVersion: 16.44.28008\nArchitecture: amd64\n"
                    "Maintainer: Test <test@example.org>\nDescription: Synthetic test package\n")
                deb = root / "fake.deb"
                subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(pkg), str(deb)], check=True)
                def generate(label):
                    home = root / label
                    home.mkdir(mode=0o700)
                    os.environ["GNUPGHOME"] = str(home)
                    p.gpg("--pinentry-mode", "loopback", "--passphrase", "", "--quick-generate-key",
                          f"{label} <test@example.org>", "ed25519", "sign,cert", "5y")
                    secret = p.gpg("--armor", "--export-secret-keys").decode()
                    subprocess.run(["gpgconf", "--kill", "gpg-agent"], check=False)
                    return secret
                os.environ["APT_SIGNING_KEY"] = generate("old")
                os.environ["PAGES_URL"] = "https://kougyokugentou.github.io/futunn-apt"
                os.environ.pop("APT_NEXT_SIGNING_KEY", None)
                os.environ.pop("GITHUB_OUTPUT", None)
                os.environ.pop("FORCE", None)
                vendor = "https://softwaredownload.futustatic.com/FTNN_desktop_16.44.28008_amd64.deb"
                manifest = None
                keyring = None
                def get(url, optional=False, limit=2_000_000):
                    if url == p.API:
                        return json.dumps({"code": 0, "data": {"status": "success", "link": vendor}}).encode()
                    return manifest if url.endswith("latest.json") else keyring
                p.get = get
                p.download = lambda url, target: shutil.copyfile(deb, target)
                p.main()
                manifest = (p.DIST / "latest.json").read_bytes()
                keyring = (p.DIST / "futunn-archive-keyring.gpg").read_bytes()
                first = json.loads(manifest)
                index = (p.DIST / "dists/stable/main/binary-amd64/Packages").read_text()
                self.assertIn("Package: ftnn-desktop", index)
                self.assertIn("Package: futunn-archive-keyring", index)
                p.main()
                self.assertEqual(manifest, (p.DIST / "latest.json").read_bytes())
                os.environ["APT_NEXT_SIGNING_KEY"] = generate("new")
                p.main()
                manifest = (p.DIST / "latest.json").read_bytes()
                keyring = (p.DIST / "futunn-archive-keyring.gpg").read_bytes()
                stage = json.loads(manifest)
                self.assertEqual(stage["signer"], first["signer"])
                self.assertTrue(stage["next_fingerprint"])
                stage["rotation_started"] -= p.ROTATION_GRACE
                manifest = json.dumps(stage).encode()
                p.main()
                cutover = json.loads((p.DIST / "latest.json").read_bytes())
                self.assertTrue(cutover["rotation_ready"])
                self.assertEqual(cutover["signer"], stage["next_fingerprint"])
            finally:
                os.chdir(prior_cwd)
                os.environ.clear()
                os.environ.update(original_env)

if __name__ == "__main__":
    unittest.main()
