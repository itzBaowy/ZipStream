"""English in-app help. Contains instructions, never live download credentials."""

USAGE = """GET STARTED

1. Generate a direct ZIP download link on this PC.
2. Paste it into the Direct ZIP download URL field.
3. Enter an absolute destination path, such as D:\\Games, or click Browse.
4. Click Check link to inspect the archive and free space.
5. Click Start / Resume.

You need enough free space for the remaining extracted files plus a 5 GiB reserve. ZipStream does not save a second full ZIP archive.

STOP AND RESUME

Click Stop and keep files and wait for the current network operation to end. Use the same destination when resuming.

If the connection drops while ZipStream remains open, it reconnects at the exact compressed byte and preserves the live decompression state.

After restarting the app, ZipStream must replay the beginning of the current file from the network to reconstruct that state and compare it with the saved partial file. Overall progress can stay unchanged during recovery. Restart recovery therefore uses network data again.

An expired link can be replaced with a fresh link to the exact same ZIP version. Existing completed files are checked using their size and CRC.

SUPPORTED FILES

Unencrypted ZIP/ZIP64 using Store, Deflate or Zstandard. The server must support HTTP byte ranges. RAR, 7z, encrypted ZIPs and HTML landing pages are not supported.

ZipStream never launches the downloaded files. Current speed measures extracted output over roughly 15 seconds and may differ from compressed network throughput.
"""

DIRECT_LINKS = """WHAT TO COPY

Copy the URL that returns the ZIP file itself, rather than the game page or a file-host landing page. A valid URL may be long, contain a signature, and have no .zip extension.

Generate the link on the PC that will run ZipStream. Download links can expire or be restricted to one IP address. Keep the full URL, including all query parameters.

METHOD 1: IDM

1. Open the file host's actual download button. For AnkerGames, choose an available file mirror and follow its download page.
2. Let IDM capture the ZIP download, then choose Download Later or pause the download.
3. Open IDM's main window, right-click that ZIP and choose Properties.
4. Copy the entire Address / URL field.
5. Paste it into ZipStream, choose a destination and click Check link.

METHOD 2: CHROME OR EDGE

1. Reach the host page with the final download button. On FileKeeper this is usually Free download. Open DevTools on that tab, before pressing the button.
2. Press F12, select Network and All, then enable Preserve log.
3. Click the real download button. If a separate advertisement tab opens, return to the file-host tab.
4. Once the ZIP starts downloading, press Ctrl+J and pause the browser download to avoid downloading it twice.
5. Return to the host tab's Network panel. Locate the final GET request for the ZIP, rather than an earlier redirect or an advertisement.
6. Select the request and inspect Headers. Helpful clues are HTTP 200/206, a ZIP or binary content type, and Content-Disposition containing the intended ZIP filename. The download domain can differ from the website domain.
7. Right-click that request, then Copy > Copy URL. Do not choose Copy as cURL or Copy as PowerShell.
8. Paste the URL into ZipStream, choose a destination and click Check link. A successful check displays Valid ZIP link.

If you cannot find the request, clear the Network filter, keep DevTools open on the correct tab, and retry the final download button. Browser versions and site labels may vary.

COMMON PROBLEMS

HTML / invalid ZIP: the copied address points to a web page. Capture the final file request instead.
HTTP 401/403/410: generate a fresh link on the same PC and network.
No byte-range support: that server cannot be used with this version of ZipStream; use another mirror if available.
Check link reports encryption or an unsupported method: choose a supported unencrypted ZIP release.
"""
