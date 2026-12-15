# BF531/BF532/BF533 reset and SDRAM retention findings

## Bottom line

The [hardware reference](bf533_hwr_Rev3.4.pdf) maps processor address
`0x0000 0000` to the start of external SDRAM on the BF531, BF532, and BF533.
It documents watchdog reset as resetting the core and peripherals, but
describes `RAISE 1` as a core-only reset. It does **not** promise that SDRAM
contents survive either reset, nor that a loader can read address zero early
afterward. That depends on the actual board, SDRAM power/refresh state,
controller state, reset path, and loader execution.

## Documented facts

- **Address zero is the SDRAM region in the documented processor maps.** The
  BF533, BF532, and BF531 memory-map figures each place SDRAM at
  `0x0000 0000`; the SDRAM region is programmable from 16 to 128 MiB. The
  asynchronous-memory banks begin at `0x2000 0000`, not at address zero.
  (Manual pp. 6-3–6-5; PDF pp. 245–247. Also pp. 17-2–17-3; PDF pp. 700–701.)

- **Watchdog reset resets the core and peripherals.** The reset table excludes
  the RTC block and most of the dynamic power-management controller. The
  reference says the watchdog reset source can be read from `SWRST`; it also
  says a watchdog reset proceeds into the boot-mode sequence, configured by
  BMODE and the No Boot on Software Reset control. (Manual pp. 3-12, 3-15;
  PDF pp. 150, 153.)

- **`RAISE 1` is documented as a core-only reset.** It resets only core state;
  peripherals do not recognize this reset. The manual cautions that system
  resources may be undetermined or unreliable depending on activity during
  the reset. (Manual pp. 3-13, 3-17; PDF pp. 151, 155.)

- **The documented reset/boot entry is not address zero.** For BMODE `00`,
  reset-vector execution starts at `0x2000 0000` (asynchronous Bank 0); for
  the other listed BMODE settings it starts at `0xEF00 0000` (boot ROM).
  When No Boot on Software Reset is set, the manual describes execution from
  L1 for non-`00` BMODE, and from `0x2000 0000` for BMODE `00`. These
  descriptions do not establish that a loader actually reads SDRAM address
  zero. (Manual pp. 3-16, 4-40–4-41; PDF pp. 154, 198–199.)

- **SDRAM access requires controller preparation.** After power-up and before
  a read or write, software must configure the SDRAM mode and trigger the
  controller's power-up sequence. The manual describes setting refresh-rate
  and bank configuration, timing/clock settings, and the power-up-start
  enable, then accessing enabled SDRAM. Until that sequence has started, an
  access to SDRAM address space generates an internal bus error. The bank
  enable bit (`EBE`) is documented with reset value zero; the manual also
  says the SDRAM clock/control enable is on by default at reset. (Manual
  pp. 17-26, 17-33–17-35, 17-45, 17-48, 17-54; PDF pp. 724, 731–733, 743,
  746, 752.)

- **Self-refresh is a supported, conditional retention mechanism.** The
  controller can issue self-refresh when software sets `SRFS` and pending
  transfers finish; in self-refresh the SDRAM performs refresh internally.
  The reference also requires stable SDRAM power and the specified clocking
  before its power-up sequence. These are operating requirements, not a
  statement that either reset automatically preserves or enters
  self-refresh. (Manual pp. 17-35, 17-37–17-38; PDF pp. 733, 735–736.)

## Conditional implications (not guarantees)

- If the board has SDRAM mapped as documented, the device remains powered,
  its contents have been maintained by valid refresh or self-refresh, and no
  reset/loader code overwrites the location, a value at address zero **could**
  remain there. The manual does not establish any of those board- or
  software-specific conditions. (Address mapping: Manual pp. 6-3–6-5 and
  17-2–17-3; PDF pp. 245–247 and 700–701. Refresh/self-refresh requirements:
  Manual pp. 17-35, 17-37–17-38, 17-48; PDF pp. 733, 735–736, 746.)

- After a watchdog reset, the documented peripheral reset means an early
  address-zero read cannot be presumed to work. If the EBIU/SDRAM controller
  is in its documented reset configuration, `EBE` is clear and the SDRAM
  power-up sequence has not started, conditions under which the manual says
  an SDRAM access will not occur successfully. The reference does not
  explicitly spell out watchdog-specific EBIU register values or the
  external SDRAM's state. (Manual pp. 3-12, 17-45, 17-54; PDF pp. 150, 743,
  752.)

- After `RAISE 1`, peripherals are not reset by that event, so retaining
  controller configuration and continued SDRAM operation are conceivable;
  however, the warning about potentially unreliable system resources rules
  out treating this as a guarantee. The manual does not say whether a
  particular `RAISE 1` leaves address-zero data valid, or whether the
  subsequent core path performs a loader read. (Manual pp. 3-13, 3-17;
  PDF pp. 151, 155.)

## Unknowns and limits

- This processor reference cannot identify the actual board/device model,
  whether external SDRAM is fitted or populated at address zero, its wiring,
  power continuity, refresh/self-refresh behavior during the reset, or any
  board-level reset signals. It documents processor address maps and
  controller functions, not a particular board implementation. (Manual
  pp. 6-3–6-5, 17-2–17-3, 17-26, 17-35–17-38; PDF pp. 245–247, 700–701,
  724, 733, 735–736.)
- It does not specify the exact EBIU register state after watchdog reset,
  data retention across either reset, or a particular loader's first
  instructions, memory accesses, cache configuration, or writes.
  The reset descriptions distinguish core/peripheral scope, while the
  controller section documents initialization and reset register values;
  neither passage gives watchdog-specific EBIU state or a loader's
  board-specific startup behavior. (Manual pp. 3-12–3-18,
  17-34–17-45, 17-54; PDF pp. 150–156, 732–743, 752.)
- Therefore, it supports neither “the value survives” nor “the value is
  cleared.” Establishing whether a loader can read it requires board-specific
  reset/power evidence and the loader's actual control flow and SDRAM setup.
  (Manual pp. 3-12–3-17, 17-35–17-38, 17-54; PDF pp. 150–155, 733,
  735–736, 752.)

All page references above are to the supplied *ADSP-BF531/ADSP-BF532/ADSP-BF533
Blackfin Processor Hardware Reference*, Rev. 3.4. “Manual page” means the
printed page number; “PDF page” means the 1-based page index in the supplied
PDF.
