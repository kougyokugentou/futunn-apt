# Futunn APT (unofficial)

An automated, GPG-signed APT repository for Futu NiuNiu's original AMD64 Linux desktop package. This project is independent of Futu and is not endorsed by it. Automation code is GPL-3.0; vendor binaries remain subject to their original licensing terms. Public binary redistribution is assumed permitted by the repository operator; confirm this before launch.

**Repository:** https://kougyokugentou.github.io/futunn-apt

## Maintainer setup (one time)

1. Commit these files to the default branch of `kougyokugentou/futunn-apt`; retain the existing GPL-3.0 LICENSE.
2. In **Settings → Pages → Build and deployment**, select **GitHub Actions**.
3. Create a short-lived fine-grained personal access token at https://github.com/settings/personal-access-tokens/new. Select only `kougyokugentou/futunn-apt` and grant **Repository permissions → Secrets: Read and write** (Metadata read is implicit). Do not grant Contents write or administration permissions. Use the shortest expiration offered.
4. In the repository **Settings → Secrets and variables → Actions → New repository secret**, name it `BOOTSTRAP_TOKEN` and paste the token. Never paste it in a file, issue, workflow log, or chat.
5. Open **Actions → Provision or rotate signing key → Run workflow**, select `initial`. The workflow generates a dedicated Ed25519 OpenPGP key on the runner and saves it as the encrypted `APT_SIGNING_KEY` secret. Verify that the run succeeded and record the public fingerprint. Do not share or export the secret key.
6. Revoke the bootstrap token at GitHub and delete the `BOOTSTRAP_TOKEN` secret. Routine publishing needs neither a PAT nor a local machine.
7. Run **Actions → Publish signed APT repository → Run workflow**. The build may take several minutes to download and publish the original ~458 MB package. Confirm that the deployment succeeded and verify the public fingerprint against the bootstrap result.
8. Review and protect the default branch and deployment environment. Do not give untrusted workflows, contributors or fork code access to the signing secrets. Consider pinning GitHub Actions to verified immutable commit SHAs instead of their major-version tags before relying on the archive in production. Do not add pull-request or pull_request_target triggers to either signing workflow.

The workflows are deliberately restricted to the default branch. The publisher runs daily at 10:23 UTC. GitHub may disable scheduled workflows in inactive public repositories; monitor workflow status and re-enable if necessary. No .deb files are placed in Git history. The only retained vendor package is the current release, deployed as a Pages artifact.

## Installing on Mint 27 / Ubuntu

Check the repository operator's published public fingerprint against an independently obtained trusted fingerprint before trusting the repository. The first installation of the keyring is a trust bootstrap, not an APT-authenticated step.

```bash
curl --fail --silent --show-error --proto '=https' \
  https://kougyokugentou.github.io/futunn-apt/futunn-archive-keyring.gpg \
  -o futunn-archive-keyring.gpg
gpg --show-keys --with-fingerprint futunn-archive-keyring.gpg
```

Only after verifying the expected fingerprint, install the public key and add a scoped DEB822 source:

```bash
sudo install -m 0644 futunn-archive-keyring.gpg /usr/share/keyrings/futunn-archive-keyring.gpg
sudo tee /etc/apt/sources.list.d/futunn.sources >/dev/null <<'SOURCES'
Types: deb
URIs: https://kougyokugentou.github.io/futunn-apt
Suites: stable
Components: main
Architectures: amd64
Signed-By: /usr/share/keyrings/futunn-archive-keyring.gpg
SOURCES
sudo apt update
sudo apt install futunn-archive-keyring
```

Then install the application using its actual `package` field in [latest.json](https://kougyokugentou.github.io/futunn-apt/latest.json). The publisher intentionally discovers the package name from the original DEB; do not assume a name from the filename. Existing installations with that same package name can receive updates through APT. Keep `futunn-archive-keyring` installed and updated. Neither a global trusted key nor `trusted=yes` is required.

## How it works

- Uses Futu's observed, undocumented latest-release endpoint with Linux client type 114. Checks the success response and permits only exact AMD64 desktop filenames from the two known HTTPS vendor CDN hosts, including every redirect.
- Downloads to an ephemeral working directory; does not run the vendor installer during repository generation. Checks architecture, package version, name, version monotonicity, size, and SHA-256 digest. Rejects changed bytes for a previously published identical version.
- Generates a conventional `stable/main` archive with Packages and Packages.gz, SHA-256 and SHA-512 Release checksums, a 21-day metadata validity window, detached and inline OpenPGP signatures, and an APT-installable public-keyring package.
- Checks daily, publishes on package/key changes, and refreshes metadata every seven days even without a new version. Use the manual force input to rebuild. A failed build stops before deployment.
- Only the original vendor DEB is redistributed, unmodified. The archive signature authenticates the mirror operator's publication, not Futu itself. No vendor signature/checksum endpoint was verified; the initial source trust relies on HTTPS and the allowed vendor hosts. A compromised vendor or maintainer can still publish a malicious package.
- The Pages manifest is an operational state file obtained from the HTTPS Pages origin; APT trusts only the signed Release and package hashes. It is not independently signed. On first publication no previous manifest is expected. Inspect any unanticipated 404s or stale metadata before forcing a rebuild.

## Signing key lifecycle

### Automatic certificate renewal

The encrypted GitHub secret holds a dedicated primary signing/certification key (not a personal key). The key has no separate passphrase, because the secret store is the protection boundary. The publisher uses a temporary GPG home and removes it after processing. When fewer than 730 days remain until expiration, the publisher renews the certificate for five years, keeping the same fingerprint. Renewed public certificates are carried forward from the previous publication and included in the updated keyring package. APT clients must update the keyring before their installed certificate expires. A workflow outage that extends past the previous certificate's expiry may require independently verified manual trust repair.

### Planned key replacement

Routine releases and renewal require no manual intervention. Generating a wholly new key pair requires a deliberate authorization to store the replacement secret; the base workflow token cannot write secrets. This workflow automates the remainder:

1. Create a new narrowly scoped temporary PAT and `BOOTSTRAP_TOKEN` as above.
2. Dispatch **Provision or rotate signing key**, selecting `stage-rotation`. It generates and stores `APT_NEXT_SIGNING_KEY` without overwriting the old key. Record the new public fingerprint; revoke and delete the temporary token.
3. Run **Publish** (or wait for the scheduled build). The archive continues signing with the old key while publishing both public certificates in the keyring package. The 90-day overlap starts with the first successful Pages publication containing the new key.
4. After 90 days, the publisher automatically switches to the new signer. Clients who have not updated their keyring during the overlap may need to manually install a verified keyring.
5. When the published manifest reports `rotation_ready: true` and the new `signer`, create another short-lived bootstrap token, then dispatch `promote-rotation`. It copies the next signing key into `APT_SIGNING_KEY` and removes `APT_NEXT_SIGNING_KEY`. Revoke/delete the temporary token and run Publish again; the old public key is retired. Do not promote early.

If a key is compromised, stop distribution and do not rely on a transition signed by the compromised key. Publish a verified replacement fingerprint through a separate trusted channel and have users re-bootstrap trust. There is no safe unattended trust recovery from a compromised signing key. Key rotation cannot be completely zero-touch without keeping an additional privileged credential; this design avoids that ongoing exposure.

## Testing

`python3 scripts/test_publish.py` runs an offline integration test using synthetic DEBs and disposable GPG signing keys. It does not access the vendor. A normal Linux system with Python 3.10+, dpkg-dev, GnuPG and a functioning gpg-agent is required.

## Limitations

- AMD64 only. No claim of compatibility with every Debian or Ubuntu release.
- The archive is unofficial. The vendor API and package format may change.
- GitHub Pages has a maximum site size of 1 GB and soft bandwidth limits. Older vendor versions are intentionally not retained. After a new deployment, users with stale APT indexes may need to run apt update before installing.
- The first live GitHub Actions run must be checked before advising anyone to rely on this repository.
