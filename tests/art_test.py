# SPDX-License-Identifier: GPL-3.0-only
"""Offline transport tests. The server response and network transport are simulated."""

import io
import socket
import tempfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from covers import decode, public_connection, read_cover

calls = []
url = "https://art.example.org/album/abc.png?token=123%2Babc"


class ImageReply(io.BytesIO):
    status = 200
    length = None

    def getheader(self, k, default):
        return "image/png"


class Stub:
    status = 200

    def __init__(self, host, timeout):
        self.host = host

    def request(self, method, path, headers):
        calls.append((self.host, method, path))

    def getresponse(self):
        reply = ImageReply(Path("lyra.png").read_bytes())
        reply.status = Stub.status
        return reply

    def close(self):
        pass


with patch("http.client.HTTPSConnection", Stub):
    assert len(read_cover(url, "spotify:track:id", True)[0]) == 62208
    assert read_cover(url.replace("https:", "http:"), "different", True)
    assert not read_cover("", url, True)
    assert not read_cover("https://user:secret@art.example.org/x", "", True)
    assert not read_cover(url, "", False)
    assert calls == [("art.example.org", "GET", "/album/abc.png?token=123%2Babc")] * 2
    Stub.status = 302
    assert not read_cover(url + "x", "", True)
    assert len(calls) == 3
for ip in ("127.0.0.1", "192.168.0.1", "169.254.169.254", "::1", "fe80::1"):
    with (
        patch("socket.getaddrinfo", return_value=[(socket.AF_INET, 1, 6, "", (ip, 443))]),
        patch("socket.socket") as sock,
    ):
        try:
            public_connection(("art.example.org", 443), 1)
        except OSError:
            pass
        else:
            raise AssertionError("Unexpected local connection")
        sock.assert_not_called()
print("Artwork request, HTTPS upgrade, redirects, offline switch and private network checks passed")


for kind in ("JPEG", "PNG", "WEBP"):
    buf = io.BytesIO()
    Image.new("RGB", (48, 48), "orange").save(buf, kind)
    raw = buf.getvalue()
    assert len(decode(raw)[0]) == 144 * 144 * 3
    for bad in (raw + b"unrelated data", raw[:-7], b"not an image", b"<svg/>"):
        try:
            decode(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid format")
    try:
        decode(raw, "image/jpeg" if kind == "PNG" else "image/png")
    except ValueError:
        pass
    else:
        raise AssertionError("Mismatched MIME")
with tempfile.TemporaryDirectory() as temp:
    dest = Path(temp) / "link.png"
    dest.symlink_to(Path("lyra.png").resolve())
    assert not read_cover(dest.as_uri(), "")
    dest.unlink()
    dest.write_text("non-image")
    assert not read_cover(dest.as_uri(), "")
print("Content, dimensions, format and path checks passed")
