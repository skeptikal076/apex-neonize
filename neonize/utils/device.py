"""Device identity registered with WhatsApp.

A linked device has to tell WhatsApp what kind of device it is during the
handshake, and that answer is not cosmetic: the *sending* side reads it when
deciding which devices to encrypt a payload for. Register as something the
sender considers a browser, and it will quietly omit you from
``viewOnceMessageV2`` and own-account messages. They then arrive as
``<unavailable>`` nodes -- no ciphertext, so nothing to decrypt, no media key,
and no way to download the media afterwards.

Upstream neonize defaults to ``DeviceProps(os="Neonize", platformType=SAFARI)``
when the caller passes no props, which is exactly that failure mode. This
module picks a phone identity instead, and lets the caller override it without
editing the library.
"""

from __future__ import annotations

import logging
import os

from ..proto.waCompanionReg.WAWebProtobufsCompanionReg_pb2 import DeviceProps

log = logging.getLogger(__name__)

__all__ = (
    "DEFAULT_PLATFORM",
    "build_device_props",
    "resolve_platform",
)

#: Platform used when the caller does not ask for one.
DEFAULT_PLATFORM = "android_phone"

#: Human-friendly names mapped onto ``DeviceProps.PlatformType``.
#:
#: Only phone entries are offered by default. A browser identity is supported
#: for completeness and for reproducing upstream behaviour, but it is the
#: reason view-once payloads go missing, so it is never the default.
PLATFORMS = {
    "android_phone": "ANDROID_PHONE",
    "android": "ANDROID_PHONE",
    "android_tablet": "ANDROID_TABLET",
    "ios_phone": "IOS_PHONE",
    "ios": "IOS_PHONE",
    "ios_catalyst": "IOS_CATALYST",
    "ipad": "IPAD",
    "safari": "SAFARI",
    "chrome": "CHROME",
    "firefox": "FIREFOX",
    "desktop": "DESKTOP",
    "cloud_api": "CLOUD_API",
}

#: Operating-system string reported alongside the platform.
OS_NAMES = {
    "ANDROID_PHONE": "Android",
    "ANDROID_TABLET": "Android",
    "ANDROID_AMBIGUOUS": "Android",
    "IOS_PHONE": "iOS",
    "IOS_CATALYST": "iOS",
    "IPAD": "iOS",
}

#: App version advertised with the platform.
#:
#: A stale-looking version is deprioritised by WhatsApp, and an all-zero one
#: is rejected outright on some flows, so this is populated rather than left
#: empty. It only needs to be plausible, not exact.
DEFAULT_APP_VERSION = (2, 26, 1, 0, 0)

#: Environment variables consulted for the platform, in order.
PLATFORM_ENV_VARS = ("NEONIZE_UA_PLATFORM", "BOT_DEVICE_PLATFORM")


def resolve_platform(platform: str | None = None) -> str:
    """Return the ``DeviceProps.PlatformType`` name to register as.

    Resolution order is explicit argument, then ``NEONIZE_UA_PLATFORM``, then
    ``BOT_DEVICE_PLATFORM``, then :data:`DEFAULT_PLATFORM`. An unrecognised
    value is reported and replaced with the default rather than raising --
    a bot that cannot connect because of a typo in an env var is worse than a
    bot that connects as the wrong phone model.
    """
    candidates = []

    if platform:
        candidates.append(platform)

    for name in PLATFORM_ENV_VARS:
        value = os.environ.get(name)

        if value:
            candidates.append(value)

    for candidate in candidates:
        key = str(candidate).strip().lower()
        attr = PLATFORMS.get(key)

        if attr:
            return attr

        log.warning(
            "neonize: unknown device platform %r; expected one of %s",
            candidate,
            ", ".join(sorted(PLATFORMS)),
        )

    return PLATFORMS[DEFAULT_PLATFORM]


def build_device_props(
    platform: str | None = None,
    app_version: tuple[int, int, int, int, int] | None = None,
) -> DeviceProps:
    """Build the ``DeviceProps`` to register with, defaulting to a phone.

    Always returns a value: there is no ``None`` branch, because ``None`` is
    what upstream turns into the Safari identity this module exists to avoid.
    """
    attr = resolve_platform(platform)
    platform_type = getattr(DeviceProps, attr)

    version = app_version or DEFAULT_APP_VERSION
    primary, secondary, tertiary, quaternary, quinary = version

    props = DeviceProps(
        os=OS_NAMES.get(attr, "Android"),
        platformType=platform_type,
        version=DeviceProps.AppVersion(
            primary=primary,
            secondary=secondary,
            tertiary=tertiary,
            quaternary=quaternary,
            quinary=quinary,
        ),
    )

    log.info(
        "neonize: device identity platform=%s os=%s version=%d.%d.%d",
        attr,
        props.os,
        primary,
        secondary,
        tertiary,
    )

    return props
