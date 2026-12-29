# apex-neonize

A fork of [neonize](https://github.com/krypton-byte/neonize) `0.15.0`, kept for
one bot. It exists because upstream makes a decision that silently costs us
media, and because we would rather own that decision than work around it.

Everything else is untouched. Upstream remains the source of truth for the
library; this repo is a thin, tracked delta on top of a known-good tag.

## Why this fork exists

Upstream, in both `neonize/client.py` and `neonize/aioze/client.py`:

```python
deviceprops = (
    DeviceProps(os="Neonize", platformType=DeviceProps.SAFARI)
    if self.device_props is None
    else self.device_props
).SerializeToString()
```

A client constructed without `props` registers as **Safari** with the OS string
`"Neonize"`. That is not cosmetic. The *sending* side reads the recipient's
device list when deciding which devices to encrypt a payload for, and it treats
a browser identity as one that does not need `viewOnceMessageV2` or
own-account messages. Those arrive as `<unavailable>` nodes instead:

```
event=unavailable_payload ... from_me=True own_account=True unavailable=True
```

No ciphertext means no plaintext, no media key and no `directPath`, so the
media can never be downloaded afterwards. On the bot this showed up as
`#vv` failing with:

```
shape=field=imageMessage url=0 direct=0 key=0 length=0 viewonce=True
```

The reveal code was fine. It was being asked to download a message that had
never been sent to the device.

`NEONIZE_UA_PLATFORM` looked like the knob to fix this. It is not read by
`0.15.0` at all -- the only `NEONIZE_*` string compiled into the Go core is
`NEONIZE_BOT_TAG` -- so setting it did nothing. That is why the problem
survived a config change that appeared to address it.

## What changed

`neonize/utils/device.py` (new) owns the decision:

- `build_device_props()` returns a phone identity, `ANDROID_PHONE` by default,
  with `os="Android"` and a populated app version.
- It never returns `None`, because `None` is what upstream turns into Safari.
- `NEONIZE_UA_PLATFORM`, then `BOT_DEVICE_PLATFORM`, then an explicit argument
  override the platform. An unrecognised value logs and falls back rather than
  raising: a typo in an env var must not stop a bot connecting.
- The identity actually registered is logged at INFO, so the answer is in the
  log rather than inferred from a binary.

Three call sites use it:

| Site | Before | After |
|---|---|---|
| `client.py` connect | `SAFARI` when no props | `build_device_props()` |
| `aioze/client.py` connect | `SAFARI` when no props | `build_device_props()` |
| pairing, both clients | `ClientType.FIREFOX` | derived from props, `OTHER` for phones |

Pairing matters because it announces a device type to WhatsApp too, and it
disagreed with the props used to connect.

## Tests

`tests/test_device_identity.py` covers the default, the overrides, the version
fields, the enum table, and the wiring -- including a check that
`platformType=DeviceProps.SAFARI` never reappears in either client.

```sh
pytest tests/test_device_identity.py
```

The wiring test imports the installed package, so run it against this tree:

```sh
pip install -e . && pytest tests/test_device_identity.py
```

## Using it

```sh
pip install git+https://github.com/skeptikal076/apex-neonize.git@main
```

or pin it in `requirements.txt`:

```
neonize @ git+https://github.com/skeptikal076/apex-neonize.git@main
```

Pin a commit rather than a branch for a production bot, so an upstream pull
cannot move underneath a running deploy:

```
neonize @ git+https://github.com/skeptikal076/apex-neonize.git@<sha>
```

The distribution name is unchanged (`neonize`) so existing imports keep
working. If a fork needs to install side by side with upstream, rename it in
`pyproject.toml` first.

### The native library is downloaded, so the download must point here

The wheel is `py3-none-any` and ships **no** `.so`. On first import
`neonize/_binder.py` sees the missing binary and calls `download()`, which
fetches `neonize-linux-<arch>.so` from the GitHub release named in
`neonize/download.py`:

```python
__GONEONIZE_VERSION__ = "0.15.1"
__GIT_RELEASE_URL__ = "https://github.com/skeptikal076/apex-neonize"
```

Both of those used to point at upstream (`krypton-byte/neonize`, `0.15.0`).
That meant a fresh deploy installed **this** fork's Python layer and
**upstream's** Go core, which has no `applyPhoneIdentity()`. The session then
registers as WhatsApp Web and view-once quietly stops working — the exact bug
the fork exists to fix, reintroduced by the installer.

A release therefore has to be published for the version in
`__GONEONIZE_VERSION__`, with the patched `.so` attached. The release workflow
does that on push to `main` (it used to watch `master`, which this repo does not
use, so nothing was ever published).

If the `.so` on disk reports a different `GetVersion()` than
`__GONEONIZE_VERSION__`, `_binder.py` deletes it and re-downloads rather than
failing. A mismatch means the binary is stale or is not ours, and both are
fixed by fetching the right one.

## Rebuilding the Go core

`goneonize/` is included, so the `.so` can be rebuilt when a change genuinely
needs it:

```sh
cd goneonize
CGO_ENABLED=1 go build -buildmode=c-shared -ldflags=-s -o ../neonize/neonize-linux-arm64.so .
```

Build the **package** (`.`), not `main.go`. Upstream's own `tools/goneonize.py`
passes `main.go`, which omits `spr.go` and fails with `undefined: getClient`.

This fork does require it: `applyPhoneIdentity()` lives in
`goneonize/device_identity.go` and only takes effect when compiled into the
`.so`. See `DEVICE-IDENTITY.md` for the patch itself, the `NEONIZE_UA_PLATFORM`
switch, and the two things not to add (both cause `Client outdated (405)`).

## Staying close to upstream

The delta is deliberately small and each hunk carries a comment saying why.
When upstream changes a patched area, take their version and reapply the
`build_device_props()` call; the reasoning lives in `neonize/utils/device.py`
and in the tests, not in the diff.

## Licence

Same as upstream. See `LICENSE`.
