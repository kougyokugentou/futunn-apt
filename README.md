# Futu NiuNiu APT Repository

An unofficial APT repository for Futu NiuNiu (富途牛牛) on Linux.

Install Futu NiuNiu through APT and receive updates alongside your regular system updates, without manually downloading new Debian packages.

## Features

- Automatic daily checks for new releases
- Original, unmodified packages from Futu
- GPG-signed APT repository
- Integration with Linux Mint Update Manager
- Automatic signing-key certificate renewal

## Compatibility

- Linux Mint 27
- Ubuntu 26.04
- x86-64 (AMD64)

Other Debian-based distributions may work but have not been tested.

## Installation

### 1. Download the signing key

```bash
curl -fsSL https://kougyokugentou.github.io/futunn-apt/futunn-archive-keyring.gpg \
  -o futunn-archive-keyring.gpg
```

Verify the key fingerprint before proceeding:

```bash
gpg --show-keys --with-fingerprint futunn-archive-keyring.gpg
```

Current signing key fingerprint:

```
8F1B 0C3B 368D 6F57 D74A  5D19 975D AF52 4B88 DFA1
```

Install the verified key:

```bash
sudo install -m 0644 futunn-archive-keyring.gpg \
  /usr/share/keyrings/futunn-archive-keyring.gpg
```

### 2. Add the repository

```bash
sudo tee /etc/apt/sources.list.d/futunn.sources >/dev/null <<'EOF'
Types: deb
URIs: https://kougyokugentou.github.io/futunn-apt
Suites: stable
Components: main
Architectures: amd64
Signed-By: /usr/share/keyrings/futunn-archive-keyring.gpg
EOF
```

### 3. Install Futu NiuNiu

```bash
sudo apt update
sudo apt install ftnn futunn-archive-keyring
```

If Futu NiuNiu is already installed, APT will manage future versions
through this repository.

Keep `futunn-archive-keyring` installed to receive signing-key updates.

## Updating

Futu NiuNiu updates will be available through your distribution's
software update manager or through APT:

```bash
sudo apt update
sudo apt upgrade
```

## Uninstalling

To remove Futu NiuNiu and this repository:

```bash
sudo apt remove ftnn futunn-archive-keyring
sudo rm /etc/apt/sources.list.d/futunn.sources
sudo apt update
```

## Links

- [APT Repository](https://kougyokugentou.github.io/futunn-apt/)
- [Current Release Information](https://kougyokugentou.github.io/futunn-apt/latest.json)
- [Official Futu Linux Download](https://www.futunn.com/en/download/linux)
- [Report an Issue](https://github.com/kougyokugentou/futunn-apt/issues)
- [Maintainer Documentation](maintainerReadme.md)

## Disclaimer

This is an independent, unofficial project and is not affiliated with,
endorsed by, or maintained by Futu.

The application packages are distributed without modification.
Repository signatures authenticate this repository, not Futu itself.

## License

The repository automation code is licensed under the
[GNU General Public License v3.0](LICENSE).

Futu NiuNiu remains proprietary software and is subject to its
original licensing terms.
