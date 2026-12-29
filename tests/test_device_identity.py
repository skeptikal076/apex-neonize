"""Device identity must default to a phone, never to a browser.

Upstream neonize does:

    DeviceProps(os="Neonize", platformType=DeviceProps.SAFARI)
        if self.device_props is None else self.device_props

so a client constructed without props registers as Safari with an unknown OS
string. The sending side reads that when deciding which devices to encrypt a
payload for, and omits a browser identity from ``viewOnceMessageV2`` and
own-account messages. Those then arrive as ``<unavailable>`` nodes: no
ciphertext, no media key, and no way to download the media afterwards -- which
is what broke ``#vv`` on a live bot in December 2026.

These tests pin the phone default, the env override, and the pairing identity,
because a silent regression here costs media with no error anywhere.
"""

import os

import pytest

from neonize.proto.waCompanionReg.WAWebProtobufsCompanionReg_pb2 import DeviceProps
from neonize.utils import device


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in device.PLATFORM_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_default_is_android_phone():
    props = device.build_device_props()

    assert props.platformType == DeviceProps.ANDROID_PHONE


def test_default_is_not_safari():
    """The upstream default, and the reason media went missing."""
    props = device.build_device_props()

    assert props.platformType != DeviceProps.SAFARI


def test_default_os_is_a_phone_os():
    props = device.build_device_props()

    assert props.os == "Android"
    assert props.os != "Neonize"


def test_app_version_is_populated():
    """An all-zero version is rejected or deprioritised by WhatsApp."""
    props = device.build_device_props()

    assert props.version.primary > 0
    assert props.version.secondary > 0


def test_never_returns_none():
    """None is what upstream turns into Safari, so it must not be reachable."""
    assert device.build_device_props() is not None


def test_env_override_is_honoured(monkeypatch):
    monkeypatch.setenv("NEONIZE_UA_PLATFORM", "ios_phone")

    assert device.build_device_props().platformType == DeviceProps.IOS_PHONE


def test_second_env_var_is_honoured(monkeypatch):
    monkeypatch.setenv("BOT_DEVICE_PLATFORM", "android_tablet")

    assert device.build_device_props().platformType == DeviceProps.ANDROID_TABLET


def test_first_env_var_wins(monkeypatch):
    monkeypatch.setenv("NEONIZE_UA_PLATFORM", "ios_phone")
    monkeypatch.setenv("BOT_DEVICE_PLATFORM", "android_phone")

    assert device.build_device_props().platformType == DeviceProps.IOS_PHONE


def test_explicit_argument_beats_env(monkeypatch):
    monkeypatch.setenv("NEONIZE_UA_PLATFORM", "ios_phone")

    props = device.build_device_props("android_phone")

    assert props.platformType == DeviceProps.ANDROID_PHONE


def test_unknown_platform_falls_back_to_default():
    """A typo in an env var must not stop the bot connecting."""
    props = device.build_device_props("not-a-platform")

    assert props.platformType == DeviceProps.ANDROID_PHONE


def test_resolve_platform_returns_a_known_enum_name():
    assert device.resolve_platform("safari") == "SAFARI"
    assert device.resolve_platform(None) == "ANDROID_PHONE"


def test_props_serialise_for_the_go_core():
    assert isinstance(device.build_device_props().SerializeToString(), bytes)


def test_platform_table_values_exist_on_the_proto():
    """Every name in the table must be a real enum value."""
    for name in device.PLATFORMS.values():
        assert hasattr(DeviceProps, name), name


def test_no_browser_default_remains_in_the_clients():
    """Guard the wiring, not just the builder."""
    import neonize
    import neonize.aioze.client

    root = os.path.dirname(neonize.__file__)

    for name in ("client.py", os.path.join("aioze", "client.py")):
        with open(os.path.join(root, name), encoding="utf-8") as handle:
            text = handle.read()

        assert "platformType=DeviceProps.SAFARI" not in text, name
        assert "build_device_props()" in text, name
