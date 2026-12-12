# Setup all needed things

## clone this repo to the board

```bash
git clone https://github.com/s-light/light-desk.git
cd light-desk
```

## one-command setup

Once the hardware below is wired, `./setup_pb2.py` runs every step in
order (sudoers, i2c/venv, overlays, olad config, the fader->OSC
service) - idempotent, safe to re-run any time, and it tells you when
a reboot is needed instead of failing confusingly. Run a single step
with `./setup_pb2.py STEP_NAME`, or see all step names with
`./setup_pb2.py --list-steps`. The sections below explain what each
step actually does and why - `lightdesk_setup.py` holds the shared
implementation (also used by `pb1/setup_pb1.py`).

## install ola

```bash
sudo apt install ola
```

(also done by `./setup_pb2.py`'s "packages" step, as part of the
one-command setup above)

## configure ola

copy these config files to the correct places.

## HW connections

Fader ADC (Adafruit ADS7830, I2C) to the PocketBeagle 2 P1 header:

| ADS7830 pin | Qwick Kabel | PB2 P1 pin | signal   |
| :---------- | :---------- | :--------- | :------- |
| VIN         | red         | P1.14      | VDD_3V3  |
| GND         | black       | P1.22      | GND      |
| SDA         | blue        | P1.33      | I2C1_SDA |
| SCL         | yellow      | P1.36A     | I2C1_SCL |

> [!WARNING]
> Double-check pin numbers against the official PocketBeagle 2 pinout /
> silkscreen before wiring power - getting VIN/GND swapped can damage the
> board. The ADS7830 STEMMA QT breakout already has SDA/SCL pull-ups on
> board, so no extra resistors are needed for a single device on the bus.

Each 100mm slide potentiometer is a 3-terminal voltage divider: both end
terminals go to the ADS7830's own supply rails (VIN and GND, so the divider
tracks the ADC's reference), and the wiper goes to one ADS7830 input channel
(IN0-IN7, one fader per channel).

### Buttons (GPIO)

6 momentary buttons -> plain GPIO on the P2 header, no device-tree overlay
needed (see README.md's "7x momentary buttons" note - only the first 6 of
those 7 pins are wired/used so far):

| button | PB2 P2 pin |
| :----- | :--------- |
| 1      | P2.27      |
| 2      | P2.28      |
| 3      | P2.29      |
| 4      | P2.30      |
| 5      | P2.31      |
| 6      | P2.32      |

Each button wires one leg to the pin, the other leg to GND; read with an
internal pull-up so an unpressed button reads high and a press pulls the
pin low. `scripts/ads7830_to_osc.py` intends to read them via Blinka's
`board`/`digitalio` (same stack as the ADC) and send each as OSC
`/button/N`, 1.0 on press / 0.0 on release - see that script's docstring
for the `--button-pins`/`--button-debounce` options.

> [!WARNING]
> Confirmed broken on real hardware: `board.P2_27` etc. don't exist.
> `import board` raises `NotImplementedError: Board not supported
> BEAGLEBONE_POCKETBEAGLE_2.` - `adafruit-platformdetect` correctly
> identifies the board id, but Blinka's `board` module (9.2.0) has no
> `board_imports.json` entry mapping that id to a pin-name module, so the
> whole `board`/`digitalio` approach is a dead end here regardless of pin
> names. `scripts/buttons_debug_print.py` reads the buttons directly via
> `libgpiod` (the `python3-libgpiod` system package, run with the system
> `python3` - the venv doesn't see it) instead, resolving each `P2.NN`
> name against the kernel's named gpio lines (see `gpioinfo`); confirmed
> running on real hardware, though the actual wiring/pull-up polarity
> still needs a physical button press to confirm. `ads7830_to_osc.py`'s
> button code needs the same fix before it'll work.

### DMX outputs (UART)

5 of the PocketBeagle 2's UARTs are usable as DMX outputs via olad's
uartdmx plugin (see `ola-config/ola-uartdmx.conf`) - that's the ceiling on
this board, not an arbitrary choice: it only has 7 UART instances total,
`uart2` has no pin-mux entry anywhere in the device tree (not routable to
any header pin), and `uart6` is reserved as the console/debug-probe UART
(see next section). 4 of the 5 need a device tree overlay to reach a
header pin at all; `uart0` is already enabled by the stock base DTS.

| universe | ttyS  | UART  | PB2 TXD pin | PB2 RXD pin | needs the overlay? |
| :------- | :---- | :---- | :---------- | :---------- | :------------------ |
| 1        | ttyS1 | UART1 | P1.08       | P1.06       | yes                  |
| 2        | ttyS3 | UART3 | P2.08       | P2.06       | yes                  |
| 3        | ttyS4 | UART4 | P1.20       | P2.20       | yes                  |
| 4        | ttyS5 | UART5 | P2.33       | P2.24       | yes                  |
| 5        | ttyS7 | UART0 | P1.30       | P1.32       | no (already enabled) |

> [!WARNING]
> These are 3.3V TTL UART pins, not the RS485 differential signal DMX
> actually runs on - each one needs an RS485 transceiver (e.g. MAX485/
> SN75176) between the PB2 pin and the DMX XLR, wired per the pinout in
> `README.md`'s DMX section. uartdmx only transmits, so RXD only matters
> if you want to test the line or add RDM later.

#### RS485 level shifting (verified working)

Confirmed on real hardware with one channel: old DIY opto-isolated
RS485 boards (no schematic available - designed years ago) built around
a `MAX485E` driver, a `6N137` optocoupler on the unused RX/receive side,
and a dual `HCPL-2631` optocoupler carrying TX and the combined `DE`/`RE`
enable line ("EN"). Both optos' LED inputs were sized for 5V logic, so
driving them straight from a PB2 UART's 3.3V TX needs a level shift up
first - the opto LED still gets *some* current at 3.3V, just not enough
to guarantee the fast, clean switching DMX's 250kbaud timing wants.

- **TX**: PB2 UART TX (3.3V) -> `TXB0108` (3.3V side to 5V side) -> opto
  input. TXB0108/TXB0104-family auto-direction-sensing shifters have a
  reputation for being finicky, but that's mainly on genuinely
  bidirectional lines (e.g. I2C) where the sensing logic has to guess
  direction on every transition; a UART TX line only ever drives one
  way, which sidesteps that failure mode.
- **EN** (`DE`+`/RE` tied together on the isolated board, active-high =
  permanent transmit / receiver disabled): doesn't need to toggle at
  all, so instead of routing it through the shifter it's tied directly
  to the isolated board's own 5V rail on the input side. Cheaper than it
  sounds like it should be to get right - without a schematic, the
  opto stage's polarity (does driving the input high actually produce
  the intended high, or does an open-collector-with-pull-up output stage
  invert it) had to be confirmed by testing rather than assumed.
- **RX**: the `6N137` side is unused - this setup is transmit-only, no
  RDM.

Same approach should carry over to the other 4 channels; TXB0108 has
8 channels, so one chip covers all 5 PB2 TX lines.

`uart6` (ttyS2) is deliberately left alone - it's the Linux console
(`console=ttyS2` in `extlinux.conf`) and doubles as a reliable
last-resort access route via a debug probe on its own header, independent
of network/SSH access.

#### building the overlay

```bash
./setup_pb2.py overlays
```

Builds `overlays/k3-am62-pocketbeagle2-light-desk-uart-dmx.dtso` (and
the I2C1 overlay below) using the device-tree source/build tooling the
board image already ships (no cross-compiling needed - see
`lightdesk_setup.compile_and_install_overlay_extlinux()`), installs
the resulting `.dtbo` to `/boot/firmware/overlays/`, and adds it to
the `fdtoverlays` line of whichever label
`/boot/firmware/extlinux/extlinux.conf`'s `default` currently points
at (the "microSD (default)" label, unless you changed it) - without
touching any other label. Idempotent; auto-detects the
`/opt/source/dtb-*.x` tree matching `uname -r`.

Does **not** reboot - do that yourself once it finishes, then confirm with
`ls -la /dev/ttyS1 /dev/ttyS3 /dev/ttyS4 /dev/ttyS5` and
`dmesg | grep -i uart`, and re-run `./setup_pb2.py ola` to patch the
newly-available UARTs.

## known issues

- **I2C1 (P1.33/P1.36, the ADS7830's bus) needs a pin-mux overlay.** The
  stock base DTS sets `&main_i2c1 { status = "okay"; }` but never assigns
  it `pinctrl-0`, so `/dev/i2c-1` exists but its pins are never actually
  routed to the header - confirmed via
  `/sys/kernel/debug/pinctrl/pinctrl-maps` (i2c0/i2c2/i2c3 each have a mux
  group there, i2c1 has none) and a full `i2cdetect` scan finding nothing
  on that bus. Same class of gap as the UART overlay above.
  - **Fix**: `./setup_pb2.py overlays` builds and installs
    `overlays/k3-am62-pocketbeagle2-light-desk-i2c1-adc.dtso`, same
    overlay step as the UART one above. Needs a reboot to take effect;
    verify with `i2cdetect -y 1` (look for the ADS7830 at 0x48-0x4b) -
    **confirmed working on real PB2 hardware** (both the bus and live
    fader reads via `scripts/ads7830_debug_print.py`).
  - **`i2cdetect`'s summary table can lie**: on this board's OMAP I2C
    driver, `i2cdetect -y N` silently drops the whole `0x40-0x4f` row
    (blank, not even `--`) instead of showing a normal probe result. That
    made the ADS7830 (0x48) look absent even once the overlay above had
    it working. Always double check a suspiciously-blank row with
    `i2cget -y N 0x48` directly before concluding a device isn't there.
  - **Blinka *does* support the PocketBeagle 2** in current versions
    (`adafruit-platformdetect` reads the board EEPROM and correctly
    returns `BEAGLEBONE_POCKETBEAGLE_2`) - the older "Blinka doesn't know
    about PB2" issues
    ([Adafruit_Blinka#1031](https://github.com/adafruit/Adafruit_Blinka/issues/1031))
    are stale. What actually breaks board detection here is that the
    EEPROM's `nvmem` sysfs node is root-only (`0600`) by default, so
    *any* import of `busio` (even via `adafruit_extended_bus.ExtendedI2C`,
    which never touches `board.I2C()`) crashes with `PermissionError`
    trying to read it - `busio` unconditionally runs board detection at
    import time. `./setup_pb2.py`'s "i2c" step installs a udev rule
    (`RUN+=` chmod/chgrp, since this is a bare sysfs attribute with no
    `/dev` node for `GROUP=`/`MODE=` to apply to) making it group-readable.
  - Building `scripts/requirements.txt` into the venv also needs `swig`
    and a system `liblgpio.so` (`adafruit-blinka` depends on the `lgpio`
    Python bindings on generic Linux boards, and those link against a C
    library that neither Debian nor PyPI ship prebuilt - see
    [joan2937/lg](https://github.com/joan2937/lg)). The same "i2c" step
    builds and installs it from source before the pip install.

## run the fader -> OSC bridge as a service

```bash
./setup_pb2.py i2c
./setup_pb2.py fader-osc
```

Sets up everything `scripts/ads7830_to_osc.py` needs and installs it as
`ads7830-to-osc.service`: an `i2c` group + udev rule (so the script doesn't
need to run as root to reach `/dev/i2c-*`), a venv in `scripts/.venv` with
`scripts/requirements.txt` installed, and the enabled+running systemd
service itself. See `ads7830-to-osc.service` for how to check status/logs
or override the OSC host/port/I2C bus afterwards. Safe to re-run - or just
run `./setup_pb2.py` with no arguments to do this and everything else in
one go.

## back up the SD card / move it to a smaller card

A raw `dd` of a 32GB card won't fit on a 16GB one, but the card's real
content is small (~5GB used), so it can be restored onto a smaller card
without any boot-config changes:

- `fstab` and `extlinux.conf` only use device names (`/dev/mmcblk1pN`),
  never UUIDs, and the bootloader (`tiboot3.bin`, `tispl.bin`,
  `u-boot.img`) lives inside the FAT `BOOT` partition, not in raw
  sectors - so a file-level copy boots fine.
- Method (verified on real hardware, 32GB -> 16GB):
  1. Back up the whole source card:
     `sudo sh -c 'dd if=/dev/sdX bs=4M status=progress | zstd -T0 -3 > backup.img.zst'`
     (~3GB for a mostly empty 32GB card).
  2. Decompress to a *sparse* image (`zstd -d --sparse`) and loop-mount it
     read-only (`losetup -r -P`).
  3. Raw-copy the start of the image up to the end of partition 2
     (partition table + `BOOT` + swap) to the new card - same UUIDs and
     PARTUUIDs as the original.
  4. Rewrite the partition table so partition 3 fills the new card
     (`sfdisk`), `mkfs.ext4` it with the original label/UUID, and
     `rsync -aHAX` the rootfs across (mount the source with
     `ro,noload`).
  5. Verify with a dry-run `rsync` and `e2fsck -fn`.
- The decompressed sparse image is **not actually sparse on disk** if the
  source had non-zero free blocks (it took the full ~30GB here) - delete
  it once the card is written, the `.zst` has the same data.
- The restore script and backup live in `backup_sdcard/`, which is
  git-ignored (the backup is multi-GB); the script isn't part of the repo.
