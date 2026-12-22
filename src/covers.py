# SPDX-License-Identifier: GPL-3.0-only
"""Single-use cover worker. Only a fixed-size RGB thumbnail leaves this process."""

import base64
import http.client
import io
import ipaddress
import json
import os
import resource
import socket
import stat
import sys
import time
from urllib.parse import quote, unquote, urlsplit

from PIL import Image, ImageOps

MAX = 6 * 1024 * 1024
PIXELS = 12_000_000
Image.MAX_IMAGE_PIXELS = PIXELS

# A failed source may still have a usable local fallback. Keep paths and
# signed artwork URLs out of logs.
COVER_ERRORS = (
    OSError,
    ValueError,
    SyntaxError,
    OverflowError,
    http.client.HTTPException,
    Image.DecompressionBombError,
)


def local(uri):
    if not isinstance(uri, str) or not uri or len(uri) > 4096:
        return None
    try:
        u = urlsplit(uri)
        if u.scheme not in ("", "file") or u.netloc or uri.startswith("//"):
            return None
        path = unquote(u.path) if u.scheme else uri
        if not path.startswith("/") or "\x00" in path:
            return None
        path = os.path.normpath(path)
        if path.startswith(("/proc/", "/sys/", "/dev/", "/net/")):
            return None
        return path
    except ValueError:
        return None


def allowed_directory(path):
    # Check the mount table once per directory. Walk with descriptor-relative
    # opens so that no component can be redirected through a symlink.
    with open("/proc/self/mountinfo") as f:
        for line in f:
            left, right = line.split(" - ", 1)
            mount = left.split()[4].replace(r"\040", " ")
            fs = right.split()[0]
            if (path + "/").startswith(mount.rstrip("/") + "/") and fs.startswith(
                (
                    "nfs",
                    "cifs",
                    "smb",
                    "fuse",
                    "9p",
                    "autofs",
                    "ceph",
                    "afs",
                    "davfs",
                    "proc",
                    "sysfs",
                    "devtmpfs",
                )
            ):
                return False
    return True


def read_local(directory, names):
    if not allowed_directory(directory):
        return None
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_PATH
    root = os.open("/", flags)
    try:
        for part in directory.split("/"):
            if not part:
                continue
            if part in (".", ".."):
                return None
            child = os.open(part, flags, dir_fd=root)
            os.close(root)
            root = child
        for name in names:
            if not name or "/" in name or name in (".", ".."):
                continue
            try:
                st = os.stat(name, dir_fd=root, follow_symlinks=False)
                if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= MAX:
                    continue
                fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=root)
                with os.fdopen(fd, "rb") as stream:
                    opened = os.fstat(fd)
                    if not os.path.samestat(st, opened) or not stat.S_ISREG(opened.st_mode):
                        continue
                    return decode(stream.read(MAX + 1))
            except (OSError, ValueError, SyntaxError):
                continue
    finally:
        os.close(root)


def decode(data, media=""):
    if not 0 < len(data) <= MAX:
        raise ValueError("Size")
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(
        b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
    ):
        fmt = "PNG"
    elif data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        fmt = "JPEG"
    elif (
        data[:4] == b"RIFF"
        and data[8:12] == b"WEBP"
        and int.from_bytes(data[4:8], "little") + 8 == len(data)
    ):
        fmt = "WEBP"
    else:
        raise ValueError("Unsupported image")
    if (
        media.startswith("image/")
        and media.replace("image/jpg", "image/jpeg") != "image/" + fmt.lower()
    ):
        raise ValueError("Mismatched image type")
    with Image.open(io.BytesIO(data), formats=[fmt]) as probe:
        if (
            probe.width * probe.height > PIXELS
            or max(probe.size) > 8192
            or getattr(probe, "n_frames", 1) != 1
        ):
            raise ValueError("Image dimensions or animation")
        probe.verify()
    with Image.open(io.BytesIO(data), formats=[fmt]) as im:
        im.draft("RGB", (240, 240))
        im.thumbnail((320, 320))
        img = ImageOps.fit(im.convert("RGB"), (144, 144))
        pal = img.resize((24, 24)).quantize(colors=5)
        main = max(pal.getcolors())[1] * 3
        color = pal.getpalette()[main : main + 3]
        return img.tobytes(), tuple(color)


def read_cover(art, track, remote=False, allow_http=False):
    if remote and art[:8].lower().startswith(("http://", "https://")):
        try:
            u = urlsplit(art)
            if u.username is not None:
                return None
            if u.scheme == "http":
                if u.port not in (80, None):
                    return None
                upgraded = u._replace(scheme="https", netloc=u.hostname).geturl()
                try:
                    return download(upgraded)
                except (OSError, http.client.HTTPException):
                    if allow_http:
                        return download(art, True)
            else:
                return download(art)
        except COVER_ERRORS:
            pass
    if art.startswith("data:image/") and len(art) < MAX and ";base64," in art:
        try:
            kind, content = art.split(";base64,", 1)
            return decode(base64.b64decode(content, validate=True), kind[5:])
        except COVER_ERRORS:
            pass
    candidates = {}
    path = local(art)
    if path:
        candidates[os.path.dirname(path)] = [os.path.basename(path)]
    song = local(track)
    if song:
        candidates.setdefault(os.path.dirname(song), []).extend(
            name + "." + ext
            for name in ("cover", "folder", "Cover", "Folder", "front")
            for ext in ("jpg", "png", "jpeg", "webp")
        )
    for directory, names in candidates.items():
        try:
            result = read_local(directory, names)
            if result:
                return result
        except COVER_ERRORS:
            continue
    return None


def public_connection(address, timeout, source_address=None):
    host, port = address
    until = time.monotonic() + timeout
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for family, kind, proto, _, addr in infos:
        ip = ipaddress.ip_address(addr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            continue
        if (
            getattr(ip, "ipv4_mapped", None)
            or getattr(ip, "sixtofour", None)
            or getattr(ip, "teredo", None)
        ):
            continue
        left = until - time.monotonic()
        if left <= 0:
            break
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(left)
            sock.connect(addr)
            return sock
        except OSError:
            sock.close()
    raise OSError("No reachable public artwork address")


def download(url, allow_http=False):
    # Keep the original hostname for TLS verification. No proxies, cookies,
    # redirects, follow-up searches or requests to the song's playback URL.
    if len(url) > 8192 or any(ord(ch) < 32 for ch in url):
        raise ValueError()
    u = urlsplit(url)
    if (
        u.scheme not in (("http", "https") if allow_http else ("https",))
        or not u.hostname
        or u.username is not None
    ):
        raise ValueError()
    if u.port not in (None, 443 if u.scheme == "https" else 80):
        raise ValueError()
    if (
        "." not in u.hostname
        or "%" in u.hostname
        or u.hostname.endswith((".local", ".localhost", ".internal", ".home.arpa"))
    ):
        raise ValueError()
    conn = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(
        u.hostname, timeout=2.5
    )
    conn._create_connection = public_connection
    path = quote(u.path or "/", safe="/%:!$&'()*+,;=@-._~")
    if u.query:
        path += "?" + quote(u.query, safe="/?%:!$&'()*+,;=@-._~")
    try:
        deadline = time.monotonic() + 4
        conn.request(
            "GET",
            path,
            headers={"Accept": "image/jpeg,image/png,image/webp", "Connection": "close"},
        )
        with conn.getresponse() as reply:
            if reply.status != 200 or (reply.length is not None and reply.length > MAX):
                raise ValueError()
            media = reply.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
            if media not in (
                "",
                "application/octet-stream",
                "image/png",
                "image/webp",
                "image/jpeg",
                "image/jpg",
            ):
                raise ValueError("Unexpected content type")
            data = bytearray()
            while len(data) <= MAX:
                if time.monotonic() > deadline:
                    raise TimeoutError()
                chunk = reply.read1(65536)
                if not chunk:
                    break
                data.extend(chunk)
            if len(data) > MAX:
                raise ValueError()
            return decode(data, media)
    finally:
        conn.close()


if __name__ == "__main__":
    # The parent independently enforces a wall-clock deadline, including DNS.
    resource.setrlimit(resource.RLIMIT_CPU, (3, 4))
    limit = 256 * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    try:
        args = json.loads(sys.stdin.buffer.read(7 * 1024 * 1024))
        item = read_cover(*args)
        if item:
            sys.stdout.buffer.write(bytes(item[1]) + item[0])
    except COVER_ERRORS:
        sys.exit(1)
