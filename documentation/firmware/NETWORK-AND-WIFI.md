# Network and Wi-Fi findings

These are static observations from the supplied firmware. Text appearing in
the image does **not** prove that every device, wireless card or user-interface
configuration supports the corresponding feature. No device or access point
was tested.

## What is present

| Area | Evidence in the decoded main image | Interpretation |
| --- | --- | --- |
| Wi-Fi scanning | `Wireless network scanning...` at `0x27166E` | A scanning-related diagnostic is present. |
| WPA software | `wpa_supplicant v0.4.9` at `0x274EE2` | A version string for WPA supplicant code is present. Its full configuration and enabled features are not established. |
| Personal authentication | `WPA2-PSK` at `0x274AA6` and `WPA-PSK` at `0x274AB2` | WPA2 and WPA pre-shared-key mode names appear. This is not a successful connection test. |
| Enterprise authentication | WPA/WPA2 IEEE 802.1X/EAP names at `0x274B4A` and `0x274B62` | Names are present in the image; whether the SoundBridge UI or any particular card supports enterprise configuration is unknown. |
| Encryption | `CCMP (AES)` at `0x27150E`, and TKIP and WEP names nearby | Multiple cipher names are present. Actual enabled combinations depend on software and hardware. |
| WPA handshake | `WPA: 4-Way Handshake failed` at `0x2717DA` | A diagnostic for a WPA authentication step is present. |
| Network configuration | DHCP and link-local diagnostics | The image contains references to obtaining network addresses. |
| Wi-Fi module firmware | Resources `ID_BGW200_MICROCODE` ("WLAN SOFTWARE BUILD VERSION 7.14.05.26.06", Philips, 26 May 2006), `ID_BGW211_MICROCODE` (11 July 2006) and `ID_AGERE_MICROCODE_1` to `_4` (Agere Hermes II, contains "HERMES 2") | Added 17 December 2026; see [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 5. Firmware for these chips is present; which one a particular unit or card uses is not established. 20 December 2026: the BGW modules are loaded over the SPI port, and register 13 tells BGW211 from BGW200 ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 8). The CompactFlash card that drives the Agere path is identified as the USI CF-B-AG-01 ([WIFI-HARDWARE-RESEARCH.md](WIFI-HARDWARE-RESEARCH.md)). |

These offsets refer to [main.bin](main.bin), the **decompressed** main
payload. They are not offsets in the original `update.rok`.

WPA-PSK and WPA2-PSK are authentication mode names; TKIP and CCMP/AES are
cipher names. A named mode and a named cipher cannot automatically be assumed
to work together on a given device. WEP and TKIP are obsolete and should not
be treated as preferred modern security settings.

## User-guide evidence

The [software v2.1 user guide](../manuals/all_v2.1.pdf#page=66)
lists the M500, M1000 and M2000 alongside a CompactFlash Wi-Fi slot
(printed page 64) and an 802.11b CompactFlash wireless adapter (printed
page 65). This supports removable Wi-Fi hardware for those models; it
does not establish which security modes every compatible card and firmware
version supports. Roku's archived FAQ additionally distinguishes the
original CF-card M1000 from the revised M1001 with Wi-Fi on its main board;
see [Wi-Fi hardware research](WIFI-HARDWARE-RESEARCH.md) for the source.

The [software v2.5 user guide](../manuals/m1001-userguide-v2.5.pdf#page=29)
explicitly says that software version 2.5 did not support WPA and suggests
checking for updates. This is a version-specific statement, not proof that
later firmware supports WPA on any particular model or adapter. Roku's later
archived comparison lists WPA for the M1001 and R1000, without specifying
the cipher or minimum software version; see
[Wi-Fi hardware research](WIFI-HARDWARE-RESEARCH.md). The shared firmware's
WPA strings alone cannot settle support for a particular model or card.

## What the interface text says

The separately extracted
[interface text](rom-map/resources/IDR_SOUNDBRIDGE_STRINGS.txt) contains
messages for:

- Configuring Wi-Fi, finding networks and connecting.
- An unsupported encryption choice for a wireless card, authentication
  failure, and a missing wireless card.
- Status descriptions for WEP, WPA-TKIP and WPA-CCMP.
- An Ethernet-related message saying the wireless port is disabled and
  referring to unplugging Ethernet and restarting the device. This is a
  message in the image, not proof of behaviour on every model.

One message describes entering a WPA password or WEP key. It is an old UI
description; the precise input validation and accepted characters have not
been verified in code or on a device.

## Hardware-related evidence

The main image has BGW200/BGW211 wireless-related messages. Extracted
resources include `ID_BGW200_MICROCODE`, `ID_BGW200_PARSER_CODE` and
`ID_BGW211_MICROCODE`; other resources and messages refer to Agere and Atmel
wireless components. These names suggest the image contains support for
multiple hardware paths, not that any specific physical unit has them or that
their WPA capabilities are identical.

## Limits and next steps

- The loader's printable strings did not yield explicit WPA or Wi-Fi
  references in a simple text scan. That absence does not prove it cannot
  perform network-related operations.
- The firmware strings alone do not establish support for modern router
  configurations, WPA3, a specific radio band, enterprise Wi-Fi, or a
  particular access point.
- To assess a real connection, the useful next evidence would be the exact
  SoundBridge model, wireless card if known, router security mode and the
  device's displayed error. Do not share a Wi-Fi password.
- Changing an extracted message or configuration-looking string does not
  automatically change wireless support. The current tool only rebuilds an
  unchanged update; edited firmware has not been validated.
