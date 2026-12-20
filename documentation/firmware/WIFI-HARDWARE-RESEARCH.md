# SoundBridge Wi-Fi hardware research

These are historical manufacturer statements, not hardware inspections.

*Update 17 December 2026:* the firmware carries Wi-Fi firmware for the Philips
BGW200 and BGW211 modules and for Agere Hermes II chips (used in CompactFlash
Wi-Fi cards); see [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 5. That shows what the
software supports, not which chip a given unit or card has.

*Update 20 December 2026:* the bundled CompactFlash card has now been identified
from external sources as the **USI CF-B-AG-01**, an Agere Hermes-II 802.11b card.
This closes the gap between the firmware's `ID_AGERE_MICROCODE` resources and the
physical hardware. See [The CompactFlash Wi-Fi card](#the-compactflash-wi-fi-card-usi-cf-b-ag-01) below.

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

## The CompactFlash Wi-Fi card: USI CF-B-AG-01

The CompactFlash Wi-Fi card that shipped with the M500, M1000 and M2000 is
marked **CF-B-AG-01**. External sources identify it as follows (web research,
20 December 2026; these are third-party listings and regulatory filings, not a
hardware inspection of our own card):

- **Manufacturer:** Universal Scientific Industrial (USI). Retail and parts
  listings give the part number as "USI CF-B-AG-01" and associate it with Roku
  SoundBridge model number SB1001.
- **Chipset:** **Agere Hermes-II**, 802.11b, 11 Mbps, in a CompactFlash Type-I
  form factor. The FCC filing names the product the "USI WLAN **H2** CF Card" —
  "H2" being Hermes-II. [HPC:Factor](https://www.hpcfactor.com/hcl/detail.asp?hcdid=609)
  independently lists the Roku SoundBridge CF card as using an Agere chipset.
- **FCC ID:** `IXMCF-B-AG-01`. The FCC test report (applicant Universal
  Scientific Industrial Co., Ltd.) is dated 25 June 2003, with testing earlier
  that month — consistent with the mid-2000s SoundBridge era.
- **Reading the part code:** `CF` CompactFlash · `B` 802.11b · `AG` Agere ·
  `01` revision. The sibling `CF-B-AG-02` is a later revision of the same design
  (also used in Psion handhelds).
- **Capabilities (period sources):** 802.11b only, backward-compatible with
  802.11g networks. Early reviews note no 802.11g and no encryption beyond WEP
  on the card itself; WPA on SoundBridge came later and depended on software
  version (see below). Approved for use in the USA and Canada.
- **Fitting (from the user manual):** insert into the CF slot on the left side,
  Roku label and the two status lights facing away from the user, with gentle
  pressure. Use either the Wi-Fi card **or** wired Ethernet, never both at once.

**Why this matters for the firmware.** This is the physical counterpart of the
`ID_AGERE_MICROCODE_1`–`_4` resources. The firmware holds a four-part Agere
"Hermes II" image containing the string `HERMES 2` and the driver banner
"Agere Systems WaveLAN 802.11 END Driver v1.1.0" ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md),
section 8). On start-up the main program detects an Agere CF card, feeds it that
image once, and frees it. So a unit using the CF-B-AG-01 runs the Agere microcode
from `update.rok`; the built-in Philips BGW200/BGW211 paths are for units with an
on-board radio instead of the CF card.

Sources (third-party, for reference): the card's
[HPC:Factor hardware entry](https://www.hpcfactor.com/hcl/detail.asp?hcdid=609),
a [techinfodepot wiki page for USI CF-B-AG-01](https://techinfodepot.shoutwiki.com/wiki/USI_CF-B-AG-01),
the [FCC filing for IXMCF-B-AG-01](https://fcc.report/FCC-ID/IXMCF-B-AG-01/349110.pdf),
and the [SoundBridge Wikipedia article](https://en.wikipedia.org/wiki/SoundBridge)
for the 802.11b/g note. Listings (eBay, retailers) corroborate the SB1001
association but are not durable references.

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
