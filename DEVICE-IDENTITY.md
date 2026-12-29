# Device identity: `NEONIZE_UA_PLATFORM=android`

A linked device has to tell WhatsApp what kind of device it is, and that answer
is not cosmetic. The *sending* side reads it when deciding which devices to
encrypt a payload for. A device the sender classifies as a browser is omitted
from `viewOnceMessageV2` and own-account payloads, so those arrive as
`<unavailable>` nodes: no ciphertext, no media key, no `directPath`, and no way
to download the media afterwards. On the bot that looked like `#vv` returning
`url=0 direct=0 key=0 length=0` for a message that had never actually been
delivered.

## The patch

`goneonize/device_identity.go`, called from `Neonize()` in
`goneonize/main.go` **before** the client is created:

```go
func applyPhoneIdentity() {
	if store.BaseClientPayload == nil || store.BaseClientPayload.UserAgent == nil {
		return
	}

	if strings.ToLower(strings.TrimSpace(os.Getenv("NEONIZE_UA_PLATFORM"))) != "android" {
		return
	}

	userAgent := store.BaseClientPayload.UserAgent
	userAgent.Platform = waWa6.ClientPayload_UserAgent_ANDROID.Enum()
	userAgent.Device = proto.String("Pixel 7")
	userAgent.Manufacturer = proto.String("Google")
	userAgent.OsVersion = proto.String("14")
	userAgent.OsBuildNumber = proto.String("14")

	store.BaseClientPayload.WebInfo = nil
}
```

It is opt-in: without `NEONIZE_UA_PLATFORM=android` the function returns
immediately and whatsmeow's stock web identity is left untouched.

It must be compiled into the native library. Setting the variable from the
Python layer alone does nothing, because the decision is made in Go before the
first registration payload is built.

## Why `BaseClientPayload` and not `DeviceProps`

whatsmeow ships this default:

```go
var BaseClientPayload = &waWa6.ClientPayload{
    UserAgent: &waWa6.ClientPayload_UserAgent{
        Platform:     waWa6.ClientPayload_UserAgent_WEB.Enum(), // 14
        Device:       new("Desktop"),
        Manufacturer: new(""),
        OsVersion:    new("0.1"),
    },
    WebInfo: &waWa6.ClientPayload_WebInfo{
        WebSubPlatform: waWa6.ClientPayload_WebInfo_WEB_BROWSER.Enum(),
    },
}
```

`DeviceProps` is the *companion registration* blob. `BaseClientPayload` is the
payload the server actually classifies the client by. Setting
`DeviceProps.platformType` while the client payload still says `WEB` / `Desktop`
tells WhatsApp two contradictory things and changes nothing useful.

The patch therefore touches the user agent only.

## What not to add

Two additions were tried and both make WhatsApp reject the connection with
`Client outdated (405)` before pairing completes:

- **Rewriting `DeviceProps.platformType`** to `ANDROID_PHONE`. Leave it alone.
- **Rewriting the client version triple**, or calling `store.SetWAVersion` with
  a value of a different shape. The triple is a *web* revision (`2.3000.x`) and
  must stay as whatsmeow ships it.

The working patch changes five user-agent fields and clears `WebInfo`. Anything
beyond that is a regression.

## Verifying it is active

The variable has to be in the binary, or the patch is not compiled in:

```sh
strings site-packages/neonize/neonize-linux-arm64.so | grep NEONIZE_UA_PLATFORM
```

A missing match means the stock upstream binary is installed. This happens
silently: a `py3-none-any` wheel ships no `.so`, so on first import
`neonize/download.py` fetches `neonize-linux-<arch>.so` from the upstream GitHub
release and **overwrites whatever is there**, including a patched binary.

Keep a copy of the patched `.so` outside `site-packages`, and compare md5 after
any reinstall.

## Propagation lag after pairing

The identity is read when the session is created. Pairing with
`NEONIZE_UA_PLATFORM=android` already set stamps the session as a phone. The
sequence that was used and verified:

1. `NEONIZE_UA_PLATFORM=android` in `.env` (and exported in `start.sh`).
2. Clear the session store so a fresh pair happens.
3. Start: `pairing_mode` → `pairing_complete` → `identity_ready`, no 405.

**Then wait.** After a fresh pair, messages from *other* senders are not
delivered to the new device for a while. The session itself looks healthy — no
`unavailable_payload`, no errors — but inbound from other people is simply
absent, and the bot's own messages (which the phone encrypts against the known
device list) still arrive.

That gap is long enough to look like a broken patch. It was, for about 40
minutes in the first verified run. Do not re-pair, do not revert, do not change
anything. The test that distinguishes it from a real failure is a **plain text
message from another member**: if plain text also fails to arrive, the device
list has not propagated yet. If plain text arrives and view-once does not, that
is a real failure.

Log lines confirming success:

```
event=device_props platform=16 os=Android version=2.26.1
event=pairing_complete
event=identity_ready
```

and afterwards, `msg_trace` lines with `from_me=False` for other senders, and
`#vv` returning the media instead of `vv_empty_payload`.

## Rebuilding

`goneonize/go.mod` requires `go 1.26.0`. Build the **package**, not `main.go` —
upstream's `tools/goneonize.py` passes `main.go`, which omits `spr.go` and fails
with `undefined: getClient`.

```sh
cd goneonize
CGO_ENABLED=1 go build -buildmode=c-shared -ldflags=-s -o neonize-linux-arm64.so .
```

## History, briefly

The first attempt at this lived in the Python layer
(`neonize/utils/device.py`, `DeviceProps` default `ANDROID_PHONE`). It fixed a
real default and made `NEONIZE_UA_PLATFORM` meaningful, but it could not affect
view-once delivery, because the decision is made from `BaseClientPayload` in Go.
That Python module remains useful for `DeviceProps` sanity and for reporting the
identity in the log, but the working fix is the Go function above.

