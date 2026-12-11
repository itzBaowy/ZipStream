# ZipStream

Download and extract ZIP files directly from the internet to your drive, without saving a second full copy of the archive. The Windows portable app includes its Python runtime and dependencies.

## Download

Get the Windows x64 portable ZIP from [the latest release](https://github.com/itzBaowy/ZipStream/releases/latest). Extract the small application package and open `ZipStream.exe`. Windows 10/11 is supported; no Python installation or administrator privileges are required.

## Quick start

1. Generate a **direct ZIP download URL** on the PC that will run ZipStream.
2. Paste it into **Direct ZIP download URL**.
3. Enter a destination such as `D:\Games`, or click **Browse**.
4. Click **Check link** to inspect the archive size and available space.
5. Click **Start / Resume**.

**Need a URL? Read [How to get a direct ZIP link](docs/DIRECT_DOWNLOAD_LINKS.md)** for AnkerGames/FileKeeper, IDM, and Chrome/Edge. The same instructions are available inside **Help / Get a link**.

The app displays total progress, current-file progress, current and average throughput, and an estimated remaining time. Throughput measures extracted output, so it can differ from compressed network throughput.

## Stop and resume

- **Stop and keep files** preserves completed files and `.remotezip-part` files. Resume into the same destination.
- During a live network interruption, ZipStream reconnects at the exact compressed byte and keeps the decompression state alive.
- After an application restart, it must download and replay the beginning of the partial member to reconstruct that state and compare the saved data. Recovery uses network data again; overall progress can stay unchanged during this stage.
- Replace an expired URL with a fresh URL for the **exact same ZIP version**. Completed files are checked by size and CRC.
- Existing files with different contents are not overwritten. Only one writer may use a destination at a time.

## Supported archives and requirements

| Item | Support |
| --- | --- |
| Operating system | Windows 10/11 x64 |
| Archives | Unencrypted ZIP and ZIP64 |
| Compression methods | Store (0), Deflate (8), Zstandard (93) |
| Server | HTTP/HTTPS byte ranges with correct HTTP 206 responses |
| Free space | Remaining extracted data plus a 5 GiB reserve |
| Not supported | RAR, 7z, password-protected ZIPs, other ZIP methods, HTML landing pages |

Game updates and runtime data may need additional space. Download speed depends on the host, connection, CPU, and drive.

ZipStream includes no game files, embedded personal download URLs, or login credentials. It does not launch downloaded games, scripts, or installers.

See the [user guide](USER_GUIDE.txt), [changelog](CHANGELOG.md), and [bundled-component notices](LICENSES).

## Build

Use Windows x64 with Python 3.12. Run `build.cmd`, or:

```powershell
python -m venv .build-env
.build-env\Scripts\python.exe -m pip install -r requirements.txt
.build-env\Scripts\python.exe -m PyInstaller --onefile --windowed --noupx --name ZipStream --collect-all zstandard src/zipstream.py
```

The executable is written to `dist/ZipStream.exe`.

## Verify

```powershell
.build-env\Scripts\python.exe src/zipstream.py --self-test --report self-test.json
dist\ZipStream.exe --self-test --report exe-test.json
dist\ZipStream.exe --ui-smoke --report ui-test.json
```

The 13 integration checks cover archive extraction and CRC, multiple Zstandard frames, early network termination, partial recovery, existing-file preservation, path validation, expired URLs, insufficient space, and destination locking. Release executables are tested too. Each release includes SHA-256 checksums.

## Project history

The original `v1.0.0` commit (`982b295`) is retained unchanged from the former GTA6Installer repository. English interface, documentation, and release changes are recorded as subsequent commits in [the history](https://github.com/itzBaowy/ZipStream/commits/main/).
