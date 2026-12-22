#!/usr/bin/env python3
"""Build a signed, single-version AMD64 APT archive from the vendor desktop DEB."""
import datetime as dt
import email.utils
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://www.futunn.com/api/futunn/download/fetch-lasted-link?clientType=114&isNext=0"
VENDOR_HOSTS = {"softwaredownload.futustatic.com", "softwaredownload.futunn.com"}
MAX_DEB = 850_000_000
DAY = 86400
REFRESH = 7 * DAY
RENEW_WINDOW = 730 * DAY
ROTATION_GRACE = 90 * DAY
KEYRING = "futunn-archive-keyring"
DIST = Path("dist")
NOW = int(time.time())

def run(*args, input=None, cwd=None, capture=True, env=None):
    return subprocess.run(args, input=input, cwd=cwd, env=env, check=True,
                          stdout=subprocess.PIPE if capture else None).stdout

def gpg(*args, input=None):
    return run("gpg", "--batch", "--no-tty", *args, input=input)

def get(url, optional=False, limit=2_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": "futunn-apt/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            if urllib.parse.urlsplit(r.geturl()).scheme != "https":
                raise ValueError("Non-HTTPS response")
            data = r.read(limit + 1)
            if len(data) > limit:
                raise ValueError("Response too large")
            return data
    except urllib.error.HTTPError as e:
        if optional and e.code == 404:
            return None
        raise

def vendor_url(url):
    u = urllib.parse.urlsplit(url)
    match = re.fullmatch(r"/FTNN_desktop_([0-9]+(?:\.[0-9]+)+)_amd64\.deb", u.path)
    if u.scheme != "https" or u.netloc not in VENDOR_HOSTS or not match or u.query or u.fragment:
        raise ValueError("Unexpected vendor download URL")
    return match[1]

class VendorRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        vendor_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def download(url, destination):
    version = vendor_url(url)
    opener = urllib.request.build_opener(VendorRedirect())
    with opener.open(urllib.request.Request(url, headers={"User-Agent": "futunn-apt/1.0"}), timeout=90) as r:
        if vendor_url(r.geturl()) != version:
            raise ValueError("Redirect changed version")
        total = 0
        with destination.open("wb") as f:
            while chunk := r.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_DEB:
                    raise ValueError("Package exceeds Pages size budget")
                f.write(chunk)
        if r.headers.get("Content-Length") and total != int(r.headers["Content-Length"]):
            raise ValueError("Incomplete download")
    if destination.stat().st_size < 1024:
        raise ValueError("Invalid download")

def hash_file(p, algo="sha256"):
    with p.open("rb") as f:
        return hashlib.file_digest(f, algo).hexdigest()

def secret_fingerprint(secret):
    if not secret:
        raise ValueError("Missing signing key secret")
    gpg("--import", input=secret.encode())
    rows = gpg("--with-colons", "--fingerprint", "--list-secret-keys").decode().splitlines()
    # Determine exact fingerprint from the imported certificate without relying on ordering.
    temp = gpg("--with-colons", "--import-options", "show-only", "--dry-run", "--import", input=secret.encode()).decode()
    keys = [r.split(":")[9] for r in temp.splitlines() if r.startswith("fpr:")]
    if len(keys) != 1:
        raise ValueError("Expected one primary-only signing certificate per secret")
    return keys[0]

def certificate(fpr):
    rows = gpg("--with-colons", "--list-keys", fpr).decode().splitlines()
    pub = next(r.split(":") for r in rows if r.startswith("pub:"))
    return int(pub[5]), int(pub[6])

def public_key(fpr):
    return gpg("--export", fpr)

def renew(fpr):
    created, expiry = certificate(fpr)
    if expiry - NOW < RENEW_WINDOW:
        gpg("--yes", "--pinentry-mode", "loopback", "--passphrase", "",
            "--quick-set-expire", fpr, "5y")
        print("Renewed certificate", fpr)
    return certificate(fpr)

def keyring_deb(folder, binary, version):
    root = folder / "keyring-build"
    (root / "DEBIAN").mkdir(parents=True)
    keydir = root / "usr/share/keyrings"
    keydir.mkdir(parents=True)
    (keydir / f"{KEYRING}.gpg").write_bytes(binary)
    (root / "DEBIAN/control").write_text(
        f"Package: {KEYRING}\nVersion: {version}\nArchitecture: all\n"
        "Maintainer: Futunn APT Repository (Unofficial)\n"
        "Section: misc\nPriority: optional\n"
        "Description: Public signing certificates for the unofficial Futu NiuNiu APT repository\n"
    )
    target = DIST / "pool/main/k" / f"{KEYRING}_{version}_all.deb"
    target.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "SOURCE_DATE_EPOCH": "0"}
    run("dpkg-deb", "--root-owner-group", "--build", str(root), str(target), env=env)
    return target

def apt_metadata(signer):
    stable = DIST / "dists/stable"
    index = stable / "main/binary-amd64"
    index.mkdir(parents=True, exist_ok=True)
    pkgs = run("dpkg-scanpackages", "--arch", "amd64", "pool", "/dev/null", cwd=DIST)
    (index / "Packages").write_bytes(pkgs)
    (index / "Packages.gz").write_bytes(gzip.compress(pkgs, mtime=0))
    fields = [
        "Origin: Futunn APT (Unofficial)", "Label: Futunn APT (Unofficial)",
        "Suite: stable", "Codename: stable", "Architectures: amd64",
        "Components: main", "Description: Unofficial Futu NiuNiu APT archive",
        "Date: " + email.utils.formatdate(NOW, usegmt=True),
        "Valid-Until: " + email.utils.formatdate(NOW + 21 * DAY, usegmt=True),
    ]
    files = [index / "Packages", index / "Packages.gz"]
    for algo in ("sha256", "sha512"):
        fields.append(algo.upper() + ":")
        for p in files:
            fields.append(f" {hash_file(p, algo)} {p.stat().st_size} {p.relative_to(stable)}")
    release = stable / "Release"
    release.write_text("\n".join(fields) + "\n")
    for flag, output in (("--clearsign", "InRelease"), ("--detach-sign", "Release.gpg")):
        gpg("--yes", "--pinentry-mode", "loopback", "--passphrase", "", "--local-user", signer + "!",
            "--digest-algo", "SHA256", "--armor", "--output", str(stable / output), flag, str(release))
    gpg("--verify", str(stable / "InRelease"))
    gpg("--verify", str(stable / "Release.gpg"), str(release))

def output(publish):
    if path := os.getenv("GITHUB_OUTPUT"):
        with open(path, "a") as f:
            f.write(f"publish={'true' if publish else 'false'}\n")

def main():
    base = os.environ["PAGES_URL"].rstrip("/")
    if base != "https://kougyokugentou.github.io/futunn-apt":
        raise ValueError("Unexpected Pages URL")
    previous_bytes = get(base + "/latest.json", optional=True)
    previous = json.loads(previous_bytes) if previous_bytes else {}
    data = json.loads(get(API))
    if data.get("code") != 0 or data["data"].get("status") != "success":
        raise ValueError("Vendor API did not report success")
    url = data["data"]["link"]
    upstream = vendor_url(url)
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        home = temp / "gnupg"
        home.mkdir(mode=0o700)
        os.environ["GNUPGHOME"] = str(home)
        try:
            old = secret_fingerprint(os.environ.get("APT_SIGNING_KEY"))
            next_secret = os.getenv("APT_NEXT_SIGNING_KEY")
            new = secret_fingerprint(next_secret) if next_secret else None
            # Import renewed public certificates from our last publication; ignore unrelated keys
            # by exporting only explicitly allowed fingerprints.
            if previous:
                cert = get(base + "/futunn-archive-keyring.gpg")
                if hashlib.sha256(cert).hexdigest() != previous["keyring_sha256"]:
                    raise ValueError("Previous published keyring digest mismatch")
                gpg("--import", input=cert)
            renew(old)
            if new:
                renew(new)
            stage = None
            if new:
                stage = previous.get("rotation_started") if previous.get("next_fingerprint") == new else None
                stage = int(stage or NOW)
            rotation_ready = bool(new and NOW - stage >= ROTATION_GRACE)
            signer = new if rotation_ready else old
            binary = public_key(old) + (public_key(new) if new and new != old else b"")
            keyhash = hashlib.sha256(binary).hexdigest()
            needs = (not previous or previous.get("upstream") != upstream
                     or previous.get("keyring_sha256") != keyhash
                     or previous.get("signer") != signer
                     or NOW - int(previous.get("published_at", 0)) >= REFRESH
                     or os.getenv("FORCE", "").lower() == "true")
            if not needs:
                print("Current release is fresh; no deployment.")
                output(False)
                return
            if previous and subprocess.run(["dpkg", "--compare-versions", upstream, "lt", previous["upstream"]]).returncode == 0:
                raise ValueError("Refusing upstream version downgrade")
            if DIST.exists():
                shutil.rmtree(DIST)
            folder = DIST / "pool/main/f"
            folder.mkdir(parents=True)
            deb = folder / Path(urllib.parse.urlsplit(url).path).name
            download(url, deb)
            raw = run("dpkg-deb", "-f", str(deb)).decode()
            fields = dict(re.findall(r"^([A-Za-z0-9-]+): (.+)$", raw, re.M))
            package, version, architecture = (fields[k] for k in ("Package", "Version", "Architecture"))
            if (not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", package) or package == KEYRING
                or architecture != "amd64" or not re.fullmatch(r"(?:[0-9]+:)?" + re.escape(upstream) + r"(?:[-+~][a-zA-Z0-9.+~:]+)?", version)):
                raise ValueError("Unexpected DEB metadata")
            digest = hash_file(deb)
            if previous:
                if package != previous["package"]:
                    raise ValueError("Vendor package name changed")
                if subprocess.run(["dpkg", "--compare-versions", version, "lt", previous["package_version"]]).returncode == 0:
                    raise ValueError("Refusing package version downgrade")
                if version == previous["package_version"] and digest != previous["sha256"]:
                    raise ValueError("Same package version has different content; investigate")
            keyver = int(previous.get("keyring_version", 0))
            if previous.get("keyring_sha256") != keyhash:
                keyver = max(NOW, keyver + 1)
            keyring_deb(temp, binary, keyver)
            (DIST / "futunn-archive-keyring.gpg").write_bytes(binary)
            apt_metadata(signer)
            manifest = dict(upstream=upstream, package=package, package_version=version,
                            source=url, sha256=digest, keyring_sha256=keyhash,
                            keyring_version=keyver, signer=signer, fingerprint=old,
                            next_fingerprint=new, rotation_started=stage,
                            rotation_ready=rotation_ready, published_at=NOW)
            (DIST / "latest.json").write_text(json.dumps(manifest, indent=2) + "\n")
            shutil.copyfile("scripts/index.html", DIST / "index.html")
            (DIST / ".nojekyll").touch()
            print(f"Prepared {package} {version}; signing fingerprint {signer}")
            output(True)
        finally:
            subprocess.run(["gpgconf", "--kill", "gpg-agent"], check=False)

if __name__ == "__main__":
    main()
