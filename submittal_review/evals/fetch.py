"""Downloads. Only https, size capped, and checked against a hash whenever one is known."""

import hashlib
import urllib.request
from pathlib import Path

AGENT = "Mozilla/5.0 (compatible; submittal-review-agent)"


def download(url: str, to: Path, *, sha256: str = "", max_mb: float = 200) -> Path:
    if to.exists() and (not sha256 or hashlib.sha256(to.read_bytes()).hexdigest() == sha256):
        return to
    if not url.startswith("https://"):
        raise ValueError(f"not https: {url}")
    to.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=180) as response:  # noqa: S310 (https only, checked above)
        data = response.read(int(max_mb * 1e6) + 1)
    if len(data) > max_mb * 1e6:
        raise ValueError(f"over {max_mb} MB: {url}")
    if sha256 and hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"the file at {url} is not the one that was labeled")
    partial = to.with_suffix(to.suffix + ".part")
    partial.write_bytes(data)
    partial.rename(to)
    return to
