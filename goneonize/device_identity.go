package main

import (
	"os"
	"strings"

	waWa6 "go.mau.fi/whatsmeow/proto/waWa6"
	"go.mau.fi/whatsmeow/store"
	"google.golang.org/protobuf/proto"
)

// applyPhoneIdentity presents this companion as an Android phone instead of
// WhatsApp Web. It only changes the identity when explicitly enabled.
//
// The *only* thing changed is the user agent. In particular this deliberately
// leaves `DeviceProps.platformType` and the client version triple alone:
//
//   - `DeviceProps` is the companion-registration blob, not the payload the
//     server classifies the client by. Rewriting it as well was tried and it
//     makes WhatsApp answer `Client outdated (405)`.
//   - The version triple is a *web* revision (`2.3000.x`). Replacing it, or
//     letting `SetWAVersion` write a different shape into it, was also tried
//     and produced the same 405.
//
// What WhatsApp reads for the phone/browser decision is
// `BaseClientPayload.UserAgent.Platform`, which whatsmeow defaults to `WEB`
// with `Device: "Desktop"`. A client the sender considers a browser is omitted
// when it encrypts `viewOnceMessageV2` and own-account payloads, so those
// arrive as `<unavailable>` nodes with no ciphertext and the media is gone
// before it can be downloaded.
//
// Opt-in through `NEONIZE_UA_PLATFORM=android`, read once at process start, so
// it must be set in the environment the process was launched with.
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
