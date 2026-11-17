---
topic: pogo
version: 1.1.0
---

# Convention: Pogo Set

Every bench board with free headers carries the same three pogos and one button pin on the same pins in every repo, so a module plugs into any board and any example.
Checked by the `family-resemblance` skill (`/family-resemblance pogo`); this file is the single source of the pogo rules and pins, the reasoning is in rustyfarian-peripherals ADR-015.
The switched supply and the charging dock come from rustyfarian-power `docs/features/xiao-c6-bench-v1.md`.

## Who It Applies To

- A **consumer** is a repo whose examples or bench checks use an I2C module, a 3-pin part (sensor, PIR, IR receiver, WS2812) or the bench button.
- A repo whose parts sit only on board-fixed pins (the CrowPanel knob and screen) is not a consumer.
- A **dock** repo is one whose bench board charges its battery through a charging dock; *Charging Dock* applies to it.

## Family Values

```toml
[pogo]
i2c = ["GND", "3V3", "SDA", "SCL"]   # Qwiic order, 100 kHz, 4.7 kΩ pull-ups on the rig
pogo_3v3 = ["GND", "3V3", "SIG"]
pogo_5v = ["GND", "5V", "SIG"]       # SIG is 3V3 logic; marked red or keyed
button = ["GND", "3V3", "SIG"]       # optional pogo form of the button pin; wake input, active-low

[pogo.c3]
i2c = [6, 7]                         # SDA, SCL
pogo_3v3 = 4                         # ADC1_CH4
pogo_5v = 1                          # ADC1_CH1; shared with EC11 B, so the EC11 goes on another C3 rig
button = 3
supply_5v = "5V pin (USB VBUS)"

[pogo.c6]
i2c = [21, 22]
pogo_3v3 = 2                         # ADC1_CH2
pogo_5v = 3                          # ADC1_CH3; J1 15/14/13 = GND / 5V / GPIO 3
button = 4                           # MTMS strap sets only the SDIO edge
supply_5v = "J1 pin 14"

[pogo.esp32]
i2c = [21, 22]
pogo_3v3 = 34                        # ADC1_CH6, input-only, no internal pull-up
pogo_5v = 25                         # ADC2_CH8
button = 4                           # touch channel T0
supply_5v = "VIN pin"

[pogo.esp32-feather]
i2c = [22, 20]                       # STEMMA QT socket, power switched by GPIO 2
pogo_3v3 = 34                        # A2
pogo_5v = 25                         # A1
button = 4                           # A5; on-board SW38 (GPIO 38) stays an extra button
supply_5v = "USB pin"
```

Keys are bench catalogue keys (`conventions/bench.md`); a board without a `[pogo.<key>]` table carries no pogo set.

## The Pogos and the Button Pin

- The **I2C pogo** runs at 3V3 and 100 kHz; the rig adds 4.7 kΩ pull-ups from SDA and SCL to 3V3.
- The **3V3 pogo** powers its part from 3.3 V and takes analog or digital signals; its pin is on ADC1 and wakes the chip from deep sleep; output is not promised, because ESP32 GPIO 34 is input-only.
- The **5V pogo** powers its part from 5 V; its pin is output-capable, works both ways and wakes the chip; analog is not promised.
- The **button pin** is the board's wake input, read active-low; each rig solders the B3F, attaches it from the pin to GND, or puts it on a button pogo.
- A **button pogo** takes a B3F from SIG to GND or a touch module.
- All signal pins carry 3V3 logic straight to the GPIO; the rig carries no level translator.
- The 5V pogo is marked red or keyed: a 3V3 module plugged into it gets 5 V.
- The 3V3 and button pogos share one layout, so swapping those two harms nothing.
- The 5V pogo is fed from the board's `supply_5v`; where that is USB VBUS it is dead on battery power, so a 5 V part stops when USB is unplugged.

## Switched Supply

- No rig has bench-run a switched rail yet (rustyfarian-power `xiao-c6-bench-v1`, *State*): the rules below are the design, and a bench result that contradicts one changes it here first.
- A board may feed the I2C pogo from a switched 3V3 rail, so a deep-sleep current figure excludes the modules.
- The 3V3 pogo may share that rail only while it carries a part the chip only drives, such as a status LED, on a board whose 3V3 pogo pin can output; a part that wakes the chip stays on always-on 3V3.
- The rig's I2C pull-ups then go to the switched rail, never to always-on 3V3, or SDA and SCL back-power the switched-off modules.
- While the rail is off, the signal pins of a switched pogo carry no pull, awake or asleep, for the same reason.
- Both tiers turn the I2C pull-ups on by default: esp-hal for a pin singleton, esp-idf-hal through `I2cConfig::default()`.
- So hand the driver an esp-hal `Flex` pin without a pull or an `I2cConfig` with `sda_enable_pullup(false)` and `scl_enable_pullup(false)`, or drop the bus before switching the rail off.
- The rail switch is off when its gate pad is released (a P-MOSFET with a gate pull-up to 3V3), so deep sleep needs no pad hold.
- A switched 5 V rail pulls its P-MOSFET gate up to 5 V and turns it on through an NPN or N-MOSFET, because a 3.3 V pad cannot turn off a P-MOSFET whose source sits at 5 V.
- The NPN base or N-MOSFET gate carries a pull-down, so a released pad means off on the 5 V rail too.
- The board page names the gate pin and the switched pogos.

## Modules

- An I2C module goes on the I2C pogo, whatever else it carries.
- An I2C module runs from the pogo's 3V3 and pulls SDA and SCL up to 3V3 only; one that needs a 5 V supply or carries pull-ups to 5 V stays off the pogo set.
- A 3-pin part that runs at 3.3 V goes on the 3V3 pogo, never on the 5V pogo; the wake button or a touch module may sit on the button pogo instead.
- A module adapts itself to the port, because only the module knows its direction.
- A WS2812 module goes on the 5V pogo, because its supply is specified from 3.5 V.
- A WS2812 module takes 3V3 data; a marginal part carries a 74AHCT1G125 or powers its first pixel through a diode.
- A 5 V push-pull output carries a divider on the module.
- An open-collector output is pulled up to 3V3, never to 5 V; on ESP32 GPIO 34 the module brings that pull-up.
- A B3F on the button pin needs a pull-up that holds through deep sleep: the internal RTC/LP pull-up where the firmware tier keeps it on, else 10 kΩ from SIG to 3V3 on the rig.
- The rig's 10 kΩ sits on the button pin only, because on the 3V3 pogo it would distort analog parts (a potentiometer, a 49E Hall sensor).
- An open-collector module that wakes the chip brings its own pull-up to 3V3.
- The internal pull-up through deep sleep is bench-checked on the ESP32 only (rustyfarian-power `esp32-feather/anylow`, both tiers, passed on GPIO 25).
- Rigs on the other chips carry the 10 kΩ until a bench run proves the internal pull-up.
- A B3F is wired across diagonal legs, because a diagonal pair is never one of the two internally joined pairs; the meter beeps only while it is pressed.
- A TTP223-style touch module is set active-low on the button pogo and stays active-high on the 3V3 pogo.
- A bare capacitive pad is not portable: the C3 and C6 have no touch sensor peripheral.

## Adding a Board

- Add the catalogue key in `conventions/bench.md` first, then a `[pogo.<key>]` table here.
- Take the I2C pins from the repo's board profile.
- Skip USB, UART and flash pins, the pins of the board's other bench parts, and strapping pins that select the boot mode; C6 GPIO 4 (MTMS) sets only the SDIO edge, so it qualifies.
- The 3V3 pogo pin is ADC1 and wake-capable; the 5V pogo pin is output-capable and wake-capable.
- The button pin is wake-capable and does not select the boot mode, because a wake while it is held re-reads the straps.
- Wire each rig as fully as its pins allow (`conventions/bench.md` → Rigs); when its own parts take the pogo pins, another rig of the chip carries the pogo set.
- A rig that cannot carry the three pogos and the button pin, being fully wired or short of pins, gets no table; its own repo documents its wiring.
  - The CrowPanel (`s3`) is such a rig: only GPIO 4 and 12 are free (on its FPC), and its I2C connector is shifted to 5 V.
  - The XIAO ESP32-C6 (`c6-xiao`) is such a rig: GPIO 0–2 are its only header pins with ADC1 and wake, and its battery sense and dock detect need two of them.
  - The XIAO is the C6 power rig (battery, dock, button, switched I2C); the `c6` DevKitC-1 is the C6 pogo rig.
  - The `c6` pins do not carry over to the XIAO: GPIO 3 enables its RF switch and GPIO 4 is not on its header.

## Charging Dock

A 2-pin charging dock is not a pogo of the set: its contacts feed a battery board's `5V` pin from a 5 V dock supply.

- No rig has bench-run a dock yet (rustyfarian-power `xiao-c6-bench-v1`, *State*): the rules below are the design, and a bench result that contradicts one changes it here first.
- The contacts go to `5V` and GND, never to the battery pads, so an undocked device carries no live contacts.
- Meter `5V` on battery power alone before relying on that; it must read about 0 V.
- The device side carries a Schottky in series (anode at the contact) and a 5 V TVS across the contacts.
- The contacts are keyed or asymmetric, so the device cannot dock reversed.
- Where `5V` is wired straight to USB VBUS (XIAO ESP32-C6), the Schottky protects the dock but not a USB host: a dock above the host's VBUS back-feeds it.
- A bench dock run cuts USB VBUS with a USB power blocker; a hub is no substitute, because its downstream ports rarely block reverse current.
- On the bench a PPK2 in source mode at 5.0 V stands in for the dock and logs the charge current.
- A dock-detect divider runs from `5V` to an ADC1, wake-capable pin; 100 kΩ over 150 kΩ keeps 5.25 V under 3.3 V.
- The divider sees any external power, so USB alone also reads as docked.

## Checks

| ID  | Check                                                                                  | Applies to |
|:----|:---------------------------------------------------------------------------------------|:-----------|
| P01 | A board with a `[pogo.<key>]` table has a page listing its pogos and button pin        | consumer   |
| P02 | Examples use an I2C, 3-pin or button part on its table pin, never another GPIO         | consumer   |
| P03 | Docs put an I2C module on the I2C pogo, a 3V3 3-pin part on 3V3, a 5 V part on 5V      | consumer   |
| P04 | No wiring note puts 5 V on a signal pin                                                | consumer   |
| P05 | A deep-sleep example wakes from the board's button pin                                 | consumer   |
| P06 | A switched pogo's I2C pull-ups go to the switched rail, not to always-on 3V3           | consumer   |
| P07 | A dock wiring note shows the series Schottky and cuts VBUS for bench dock runs         | dock       |
