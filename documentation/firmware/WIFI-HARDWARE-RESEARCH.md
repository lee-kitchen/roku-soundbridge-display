# SoundBridge Wi-Fi hardware research

These are historical manufacturer statements, not hardware inspections.
The exact chip, card manufacturer and part number have not been established.

*Update 17 December 2026:* the firmware carries Wi-Fi firmware for the Philips
BGW200 and BGW211 modules and for Agere Hermes II chips (used in CompactFlash
Wi-Fi cards); see [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 5. That shows what the
software supports, not which chip a given unit or card has.

## Physical hardware

- **M500 and M2000:** Roku's [software v2.1 guide](../manuals/all_v2.1.pdf#page=66)
  lists these models with a CompactFlash Wi-Fi slot and an 802.11b
  CompactFlash adapter (printed pages 64–65).
- **Original M1000 and M1001:** Roku's archived
  [SoundBridge FAQ](https://web.archive.org/web/20090621020302/http://soundbridge.roku.com/soundbridge/faq.php)
  says the original M1000 used a CompactFlash-style Wi-Fi card. It says
  the later redesign has Wi-Fi on the main board and is identified by an
  M1001 model sticker and rear-facing jacks. The original has side-facing
  jacks and removable end caps.
- **R1000 SoundBridge Radio:** Roku's archived
  [Radio specifications](https://web.archive.org/web/20090619082347/http://soundbridge.roku.com/soundbridgeradio/specs.php)
  list 802.11b Wi-Fi compatible with an 802.11g network. The page does not
  identify a chipset or establish the radio's physical implementation.
- **M400/M400PX:** no manufacturer source identifying the Wi-Fi hardware
  was established in this search.

## Security qualifications

Roku's archived [comparison table](https://web.archive.org/web/20090621020250/http://soundbridge.roku.com/compare.php)
lists WPA support for the M1001 and R1000, without specifying the cipher
or a minimum software version. Roku's
[software v2.5 guide](../manuals/m1001-userguide-v2.5.pdf#page=29) says
that version did not support WPA. These statements date from different
periods; they do not prove which update, adapter or mode works on a given
unit. Neither source establishes WPA2 support.

The local firmware contains references to several wireless chip families
and WPA-related modes, but their presence does not establish a model-to-chip
mapping or operational compatibility. See [network and Wi-Fi findings](NETWORK-AND-WIFI.md).
