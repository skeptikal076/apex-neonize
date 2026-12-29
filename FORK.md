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
apex-neonize @ git+https://github.com/skeptikal076/apex-neonize.git@main
```

The distribution name is unchanged (`neonize`) so existing imports keep
working. If a fork needs to install side by side with upstream, rename it in
`pyproject.toml` first.

## Rebuilding the Go core

`goneonize/` is included, so the `.so` can be rebuilt when a change genuinely
needs it:

```sh
cd goneonize
go build -buildmode=c-shared -o ../neonize/neonize-linux-arm64.so
```

Nothing in this fork currently requires that. Every change so far is in the
Python layer, and the prebuilt `.so` from `0.15.0` works as-is.

## Staying close to upstream

The delta is deliberately small and each hunk carries a comment saying why.
When upstream changes a patched area, take their version and reapply the
`build_device_props()` call; the reasoning lives in `neonize/utils/device.py`
and in the tests, not in the diff.

## Licence

Same as upstream. See `LICENSE`.
