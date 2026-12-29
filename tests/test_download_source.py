"""The prebuilt native library must come from this fork, not from upstream.

Upstream ships a ``py3-none-any`` wheel with no ``.so`` in it. On first import
``neonize/_binder.py`` sees the missing binary and calls ``download()``, which
fetches ``neonize-linux-<arch>.so`` from the GitHub release named in
``download.__GIT_RELEASE_URL__``.

If that URL still points at ``krypton-byte/neonize`` then every fresh install
gets *upstream's* Go core -- which has no ``applyPhoneIdentity()`` and therefore
registers the session as WhatsApp Web. The Python layer is patched, the Go core
is not, and view-once silently stops working again. That is the exact failure
this fork exists to prevent, so the URL is pinned by a test rather than left to
a comment.
"""

import os
import re

from neonize import download


def _read(name):
    root = os.path.dirname(os.path.dirname(download.__file__))
    with open(os.path.join(root, name), encoding="utf-8") as handle:
        return handle.read()


def test_release_url_is_this_fork():
    assert download.__GIT_RELEASE_URL__ == "https://github.com/skeptikal076/apex-neonize"
    assert "krypton-byte" not in download.__GIT_RELEASE_URL__


def test_download_url_is_built_from_the_fork_url():
    """Guard the construction too, not just the constant."""
    source = _read("neonize/download.py")
    assert "{__GIT_RELEASE_URL__}/releases/download/" in source


def test_goneonize_version_matches_the_go_core():
    """The .so reports GetVersion(); a mismatch triggers a re-download."""
    go = _read(os.path.join("goneonize", "version.go"))
    found = re.search(r'version := "([\w.]+)"', go)
    assert found, "goneonize/version.go has no version string"
    assert found.group(1) == download.__GONEONIZE_VERSION__


def test_version_is_not_the_stock_release():
    """0.15.0 is what upstream publishes; a fork must not collide with it."""
    assert download.__GONEONIZE_VERSION__ != "0.15.0"


def test_mismatch_replaces_the_binary():
    """A stale or stock .so is deleted so the next attempt re-downloads."""
    source = _read(os.path.join("neonize", "_binder.py"))
    assert "binary_path.unlink()" in source
    assert "replacing" in source
