# How to get a direct ZIP download link

ZipStream needs the address that returns the **ZIP file itself**. A game page or file-host landing page is not the download URL. A valid link can contain a long signature and does not have to end in `.zip`.

Generate the link on the PC that will run ZipStream, using the same network. Hosts may issue short-lived or IP-restricted URLs. Copy the **entire URL**, including every query parameter.

## AnkerGames / FileKeeper

1. Open the game page and choose **Download**.
2. Choose a file mirror such as **FileKeeper**, if available, and follow the host page.
3. Reach the final file-download button. FileKeeper commonly labels it **Free download**.
4. Use one of the methods below to capture the final ZIP URL. Site labels and mirrors can change.

If an advertisement opens in a separate tab, return to the intended file-host tab. The correct file should have the ZIP filename and expected size.

## Method A: Internet Download Manager (IDM)

1. Click the host's final download button and let IDM capture the ZIP.
2. Choose **Download Later**, or pause the download if it has started.
3. In IDM's main window, right-click that ZIP and choose **Properties**.
4. Copy the entire **Address / URL** field.
5. Paste it into ZipStream, choose a destination, and click **Check link**.

The [official IDM Properties documentation](https://www.internetdownloadmanager.com/support/properties.html) describes the dialog containing the file URL. If IDM saved a landing-page or session-dependent URL, use Method B to capture the final request instead.

## Method B: Chrome or Edge, without extra software

1. On the **file-host tab with the final download button**, press **F12** to open DevTools. Do this before starting the download.
2. Select **Network**, choose **All**, and enable **Preserve log**.
3. Click the host's real download button. If navigation opens another file-host tab, open DevTools on that tab before pressing its final button.
4. Once the ZIP starts downloading, press **Ctrl+J** and **pause** the browser download so it does not compete with ZipStream.
5. Return to the original host tab's **Network** panel and find the **final GET request for the ZIP**, after any redirects.
6. Open **Headers** to identify it. Useful clues include HTTP `200` or `206`, a ZIP/binary content type, and a `Content-Disposition` header naming the intended ZIP. The actual download domain may differ from the website domain.
7. Right-click that request and choose **Copy → Copy URL**. Select the URL option rather than a cURL or PowerShell command.
8. Paste the URL into ZipStream, choose a destination, and click **Check link**. A successful check displays **Valid ZIP link**.
9. Click **Start / Resume**.

If the request is missing, clear the Network filter, keep DevTools open on the correct tab, and retry the final download button. If IDM intercepts the download, Method A may be simpler.

In the previously tested AnkerGames/FileKeeper flow, the final file came from a `fetchio.cc` host. Filtering for `fetchio` can help with that mirror, but this domain is only an example; it is not required and may change.

Official references: [Chrome Network tools](https://developer.chrome.com/docs/devtools/network/reference/#copy) and [Edge Network tools](https://learn.microsoft.com/en-us/microsoft-edge/devtools/network/reference#copy-network-requests-to-the-clipboard).

## Check the result in ZipStream

| Result | What to do |
| --- | --- |
| **Valid ZIP link** | Confirm the extracted size and destination, then start. |
| HTML response or invalid ZIP | Capture the final file request instead of the landing page. |
| HTTP 401/403/410 | Generate a fresh link on the same PC and network. |
| No byte-range support | Use another mirror that supports HTTP Range. |
| Encrypted or unsupported archive | Choose an unencrypted Store, Deflate, or Zstandard ZIP. |
| Not enough space | Free space or choose another destination. Existing files are considered when resuming. |

For an expired URL, use a new link to the **same archive version** and keep the same destination. ZipStream verifies completed files and compares any saved partial prefix during recovery.
