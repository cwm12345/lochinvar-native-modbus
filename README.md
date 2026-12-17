# lochinvar-native-modbus

See what your Lochinvar boiler is doing, right in Home Assistant. No add-on board needed.

![A Knight Fire Tube boiler's SMART SYSTEM display. The PC Connection port is the square USB jack on the left, below the USB Memory Drive slot.](docs/images/smart-system-display.jpg)

Many Lochinvar boilers have a **PC Connection** USB port next to the display. Lochinvar's own service
software uses it. This project plugs into that port and reads the boiler's live data: temperatures,
flame signal, firing rate, status and lifetime counters. It sends them to Home Assistant over MQTT
or the ESPHome API, and the sensors show up on their own.

It is **read-only**. It can't change a setting or turn anything on or off.

> **This is not an official Lochinvar project.** Lochinvar did not make it and does not support it.
> We worked out the data by watching a real boiler and comparing it to the boiler's own screen.
> Use it at your own risk.

## Will it work on my boiler?

Look at your boiler's display. If it looks like the photo above, it probably works. You want:

- a large screen with a dial and two **Select** buttons, branded **SMART SYSTEM**,
- a square USB port labeled **PC Connection** (not the flat **USB Memory Drive** slot).

It has been tested on two **Knight Fire Tube** boilers: a floor model (KHB) and a wall-hung model
(WHB). Other boilers with this same display should work but are not tested yet: Knight KHN and WHN, Knight
XL, and Armor. Older 2-line text displays and the Crest's touchscreen won't work. See [Which boilers this works on](#which-boilers-this-works-on) for the full list.

## Pick a way to run it

Both ways give you the same sensors.

| | ESPHome package | Docker container |
|---|---|---|
| **Runs on** | A small, low-cost ESP32-S3 board | A Linux computer near the boiler, like a Raspberry Pi |
| **Talks to Home Assistant by** | Wi-Fi, with the ESPHome API or MQTT | Your network, with MQTT |
| **Good if** | You use ESPHome, or run Home Assistant OS | You already have a small server by the boiler |
| **Extra work** | One solder blob on the board | Needs Linux. Docker Desktop on a Mac or PC can't reach the USB port |
| **Set it up** | [esphome/README.md](esphome/README.md) | [mqtt/README.md](mqtt/README.md) |

```
Boiler's PC Connection port --USB cable--> ESP32-S3 or Docker host --> Home Assistant
```

## What you need

- A boiler with the SMART SYSTEM display and a **PC Connection** port (see above).
- A USB cable. The boiler end is USB-B, the square kind on a printer cable. The other end must fit
  your ESP32 board or computer.
- An ESP32-S3 board, or a computer that runs Docker.
- Home Assistant. For MQTT you also need a broker, such as the Mosquitto add-on.

## What you get

All of these show up in Home Assistant under one device.

| Group | Entities |
|---|---|
| **Temperatures** | Outlet, Inlet, Exhaust and Outdoor Temperature (°F), Delta T (outlet minus inlet), Target Temperature (what the boiler aims for during a call for heat), and SH1 Reset Target (the heating set point after outdoor reset) |
| **Burner** | Firing Rate (%), Flame Signal (µA), Flame Present, Fan Speed (rpm), Boiler Pump Output (%) |
| **Status** | Boiler Status: `Restarting` (for a few seconds after a setting is saved at the display), `Standby`, `Demand`, `Demand, held off`, `Prepurge`, `Ignition`, `Running`, `Post-purge`, `Pump delay`, `Anti-cycle`, `Link lost`, `Unavailable` (the boiler sent an error) or `Unknown (n)` (a code we haven't seen). Also Heat Demand, Burner Request and Anti-Cycle on their own. |
| **Settings** (read every 5 min) | SH1, SH2, SH3 and DHW Setpoint, High Limit Auto Reset and Manual Reset, the SH1 and SH3 outdoor reset curves (Outdoor Low and High, the set point at each, Outdoor Shutdown and its diff), DHW Boiler Setpoint, Offset and Diff, Tank Setpoint Diff, DHW Max Fan Speed, the SH to DHW and DHW to SH Switch Times, Outdoor 1, 2 and 3 Shift, Boost Temperature, SH and DHW Night Setback Offset, Freeze Pump On, Freeze Burner On and Freeze Burner Diff, Vacation Mode, BMS Power Mode (on = BMS TYPE POWER, off = SETPOINT), BAS Timeout, and the Service Reminder months, hours and cycles |
| **Timing and ramp** (read every 5 min) | SH1, SH2 and SH3 Offset and Diff, Anti-Cycle Time and Diff, Service Mode Delay, the Boiler, DHW and System Pump Delays, Ramp Delay Enabled, and the time and firing rate limit of each of the 6 ramp delay steps |
| **Pumps** (read every 5 min) | Boiler Pump Delta T, Boiler Pump Max Volts and Standby Volts (the 0-10 V signal to a variable-speed boiler pump), DHW Circ Pump Offset and Diff, Mod Factor |
| **Counters** (read every 5 min) | Power On Hours, SH Run Time, SH Cycles, DHW Run Time, DHW Cycles, Ignitions, Ignition Attempts, Failed Ignitions |
| **Health** | Outlet and Flue Sensor Difference (each sensor has two parts, and the boiler faults if they disagree), Boiler Link OK, Controller Online, a count of link restarts, and Settings Last Read (when the installer settings, r1152-r1196, were last read) |

Firing Rate uses the boiler's own scale: 10 % is the fan's slowest speed and 100 % its fastest.
The ramp delay limits use a different one, a share of the fastest fan speed. So a 60 % step limit
shows as about 55 % Firing Rate, and a 15 % limit is below the lowest fire. The step 6 limit holds
until the call for heat ends, so it caps every burn. Ours is 87 %, which shows as 85 %.

Live values update every 5 seconds. A few raw values that we haven't figured out yet are hidden by
default. You can turn them on if you want to help map them.

### Ideas for using it

- **Short cycling:** count burns per hour with Boiler Status. Ours fired 21 times in 5 hours one night.
- **Failed ignitions:** alert when Failed Ignitions goes up. Don't alert on the total. Ours already
  read 109 when we started.
- **Calling but not heating:** alert when Heat Demand is on and Flame Present stays off for 15+
  minutes. Up to about 11 minutes is normal.
- **Sensor trouble:** alert when Outlet or Flue Sensor Difference climbs above a few degrees.
  Normal is under 1 °F. This can warn you before the boiler locks out.
- **Graphs:** firing rate against outdoor temperature shows how your outdoor reset curve works.

### Example dashboard

![A live boiler diagram in Home Assistant. It shows supply, return, flue and outdoor temperatures, the pumps, delta T, and today's run time and burns.](docs/images/dashboard.png)

This diagram is part of a full example dashboard. It is laid out like the boiler's own screen, and
the pipes animate while a pump runs. Copy it from [docs/dashboard](docs/dashboard/README.md).

## It only reads, unless you opt in to writes

A boiler is a gas appliance, so this matters. Modbus has commands that read values and commands that
write them. Out of the box, this project only ever sends the read command (function 03).

- The ESPHome package has no switches, buttons, number boxes or other controls.
- The Docker container builds its own Modbus messages, and the only kind it can build is a read.
- Automatic checks run on every change. They fail if anything that could write to the boiler is added
  outside the optional writes package.

**Optional writes (ESPHome only).** A separate package, `writes.yaml`, can change a short list of settings:
the SH1-SH3 and DHW set points, the SH1 outdoor reset curve, Boost Temperature, two pump settings and
Vacation Mode. You only get it if you add it to your config yourself, and it writes nothing until you turn
on its **Allow Writes** switch. Limits, fans, ignition and freeze protection aren't on its list. See
[Changing settings](esphome/README.md#changing-settings-opt-in-writes) before you add it.

The boiler's display and buttons keep working as normal while the bridge is plugged in.

## Limits and known problems

- **Little control.** The optional writes package changes a short list of settings, and only from
  ESPHome. Nothing here turns the boiler on or off. If you need that, see
  [Not the MODB-I-O board](#not-the-modb-i-o-board).
- **No lockout codes yet.** Our boiler hasn't locked out, so we don't know how lockouts look. A
  lockout should show as "Unknown (n)" in Boiler Status. Please open an issue if you see one.
- **The USB link sometimes drops.** On the ESP32, it stayed up through 24 burns in a row, then dropped
  once in the middle of a burn. On a Mac, it dropped at almost every ignition. We think electrical
  noise from the burner is the cause. When it drops, readings show as unavailable and Boiler Status
  reads "Link lost". After 3 minutes, the ESP restarts itself, or the container reopens the port.
  If that doesn't bring it back, unplug the USB cable and plug it back in.
- **The display is about 10 seconds behind.** When you compare the two while the burner is changing,
  expect small differences.
- **Some values are educated guesses.** The [register map](registers/controller.yaml) marks every value
  as known, a guess, or unknown. Guesses stay hidden unless noted.
- **A controller update could break it.** Lochinvar doesn't document this port, so new controller
  software could move things around.

## Not the MODB-I-O board

Lochinvar sells an add-on board called MODB-I-O. It has its own documented register list. This
project does **not** use that board, and their registers don't match. If you have a MODB-I-O board, see
[cwm12345/lochinvar-modbus](https://github.com/cwm12345/lochinvar-modbus).

| | MODB-I-O board | This project |
|---|---|---|
| Cost | You buy the board and wire it in | Free. A USB cable into the display |
| Registers | Documented by Lochinvar | Worked out by us. A few are still guesses |
| Data | Its own register list | Flame signal, burner stage, fan, pump, counters and more |
| Control | Can turn the boiler on or off and change the set point | Read-only by default. An opt-in ESPHome package changes a short list of settings |
| Fault codes | Has status and lockout codes | Lockout codes not found yet |
| Wiring | RS-485: long runs, handles electrical noise | USB: short cable. The link has dropped a few times |
| Updates | Lochinvar documents its registers | A controller update could move the registers |

Use this project if you want detailed monitoring for free. Get the MODB-I-O board if you need to
control the boiler, need official fault codes, or are wiring it into a building system.

## Which boilers this works on

This project uses the same port as Lochinvar's Windows service program for the SMART SYSTEM control
(called "WinPro", or "SMART SYSTEM 938"). What matters is your control and display, not the model year.
A control can be swapped for a newer one.

| Your boiler | Will it work? |
|---|---|
| **Knight Fire Tube** (floor KHB and wall WHB, models 55-285 in our manuals plus the WHB399, Series 100-101, 110-111 and 120-121) with the SMART SYSTEM display and a USB "PC Connection" port | **Tested** on a KHB155N and a WHB399N. Firmware "SIT 547_00 May 15 2018 938FT". Lochinvar's manuals for these models match what we see |
| Other boilers with the same display and port: Knight floor fire tube (KHN), Knight Wall Hung fire tube (WHN), Knight XL, Armor | **Not tested.** WinPro covers all of them, so the port is probably the same. Some values may be at other addresses, or missing on models without that feature. Try it, compare with the display, and tell us |
| Older Knight boilers (about 2005-2012: KBN, KBL, Knight Wall Mount WBN, early Knight XL) with a **2-line text display** and a **phone-style RJ11 jack** for the PC | **Not supported.** That jack is a different kind of serial port, and we don't know what it speaks. Don't plug a phone line into it |
| Any boiler with Lochinvar's MODB-I-O board, or the optional ModBus/BACnet module | **Different project.** See [Not the MODB-I-O board](#not-the-modb-i-o-board) |
| Crest and other boilers with the SMART TOUCH touchscreen | **Not supported.** A different control |

**To check yours:**

1. Compare the display with the photo at the top.
2. Find the software version in the installer menu (Software Version). Ours ends in **938FT**. 938 is
   the SMART SYSTEM platform, and FT means Fire Tube. The logger below also saves it, in registers 30-44.
3. Once the bridge is running, compare its readings with the display. Check outlet and inlet
   temperature, flame current, fan speed, and the History screen counters. If they don't match,
   please open an issue.

### Tested boilers

| Boiler (from the rating plate) | Controller firmware | Bridge | Checked against the display | Reported by |
|---|---|---|---|---|
| Knight Fire Tube KHB155N (155,000 BTU/hr, natural gas), floor, Series 100, built 2023 | SIT 547_00 May 15 2018 938FT | ESPHome and Docker | Temperatures, status, counters and settings. This is the boiler the map comes from | [KB1RMA](https://github.com/KB1RMA) |
| Knight Fire Tube WHB399N (399,000 BTU/hr), wall-hung | SIT 547_00 May 15 2018 938FT | ESPHome | Temperatures, counters and settings. The pump block and Vacation Mode were first mapped on this one | [cwm12345](https://github.com/cwm12345) |

Both boilers have the same firmware, and every address we've checked is the same on both.

Thanks to [cwm12345](https://github.com/cwm12345) for the first outside contribution
([#40](https://github.com/KB1RMA/lochinvar-native-modbus/pull/40)). They tested it on a second boiler
and mapped more than 20 new settings and counters. They also wrote
[lochinvar-modbus](https://github.com/cwm12345/lochinvar-modbus) for the MODB-I-O board.

**Got it working on a boiler that isn't listed?** Please
[open an issue](https://github.com/KB1RMA/lochinvar-native-modbus/issues/new), even if everything just
works. A report that it works is just as useful as a bug. Tell us:

- the model and series from the rating plate,
- the firmware string (Software Version in the installer menu),
- which bridge you use (ESPHome or Docker),
- what you checked against the display, and anything that didn't match.

We'll add your boiler to the table.

## Common questions

**Can I log my Lochinvar boiler's data?** Yes. Home Assistant keeps the history of every sensor, so
you can graph temperatures, firing rate and status over days or weeks.

**How do I tell if my Lochinvar boiler is short cycling?** Watch Boiler Status, or the Ignitions
counter. Count how many times it reaches `Running` in an hour. Lots of short burns with `Anti-cycle`
in between means it is short cycling.

**Do I need the MODB-I-O board?** No. This project uses the USB port that is already on the display.
See [Not the MODB-I-O board](#not-the-modb-i-o-board).

**Can it change my set point or turn the boiler on?** Not out of the box. It is read-only on purpose.
The optional writes package can change the set points and a few other settings, but it can't turn the
boiler on or off. See [It only reads, unless you opt in to writes](#it-only-reads-unless-you-opt-in-to-writes).

**Will it work on my Armor, Knight XL, KHN or WHN?** Probably, if it has the same display and port.
We haven't tested those yet. See [Which boilers this works on](#which-boilers-this-works-on).

**I changed a setting on the boiler. When does Home Assistant show it?** Within 5 minutes. The
settings are read every 5 minutes, not just at startup. Home Assistant only records a reading when it
changes, so a setting's "last updated" time can be days old even though it was just read. Check
Settings Last Read to see when the installer settings (r1152-r1196) were last read. The other
settings reads don't change it.

**Does it show lockout or fault codes?** Not yet. Our boiler hasn't locked out, so we haven't seen
one. See [Limits and known problems](#limits-and-known-problems).

## How it works

Inside the controller, behind the PC Connection port, is a USB-to-serial chip (an FTDI FT232R). The
controller speaks **Modbus RTU** over it: 19200 baud, 8N1, device ID 1. You ask for a numbered
"register", and it answers with a number. For example, register 62 holds the outlet temperature.

Lochinvar doesn't publish what each register means. So we recorded every register for hours while the
boiler ran, and matched the changes to what the display showed. The result is the
[register map](registers/controller.yaml). Both bridges read from it, and the tests check that they
agree with it.

The full story is in the [reverse-engineering log](docs/reverse-engineering-log.md). You don't need
it to use the project.

## Help map more registers

There is still a lot to learn, like what a lockout looks like. If you have one of these boilers, you
can help. You need a Mac or Linux laptop with Python 3 and a USB cable. The logger needs no extra
packages.

1. Plug the boiler's PC Connection port into the laptop.
2. Start the logger. It reads every register once a second (the slow ones once a minute) and saves
   only the changes:

   ```bash
   python3 -I tools/probe/08_long_capture.py
   ```

   On a Mac, run it as `caffeinate -is python3 -I tools/probe/08_long_capture.py` with the laptop on
   power, so it doesn't sleep. On Linux, add `--port /dev/ttyUSB0`, because it only finds the Mac's
   device name by itself. Use `--hours N` to stop after N hours.
3. While it runs, type what the display says (like "prepurge" or "firing 40%") and press Enter. Your
   notes get saved with a timestamp.

Logs go into `captures/`, which is not part of the repo, so they stay on your computer. Afterwards,
`tools/analysis/backtest.py` checks the register map against your log. To share what you found, open
an issue and describe it. Please don't post whole log files.

## For developers

| Path | What it is |
|---|---|
| `registers/controller.yaml` | The register map. This is the main source of truth. |
| `esphome/` | The ESPHome package, its transports, and a complete device config |
| `mqtt/` | The Docker container: a read-only Modbus to MQTT bridge in Go |
| `docs/` | The reverse-engineering log and early notes |
| `tools/probe/` | Read-only scripts that read the boiler from a laptop |
| `tools/analysis/` | Scripts that check the map against saved logs |
| `tools/check_registers.py` | Checks the register map for mistakes |
| `tools/check_esphome.py` | Checks the ESPHome files: no writes outside the opt-in package, every register in the map, versions match |
| `tools/test_writes.py` | Compiles the opt-in writes package's safety checks and runs them against made-up boiler reads |

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/python tools/check_registers.py && .venv/bin/python tools/check_esphome.py
```

```bash
.venv/bin/esphome compile esphome/lochinvar.yaml
```

The container has its own steps in [mqtt/README.md](mqtt/README.md#developing). GitHub Actions runs all
of these on every pull request.

**Releases.** The two parts release on their own, using
[release-please](https://github.com/googleapis/release-please). The ESPHome package gets tags like
`esphome-vX.Y.Z`. The container gets tags like `mqtt-vX.Y.Z`, plus the image
`ghcr.io/kb1rma/lochinvar-native-modbus`. Which part a change releases depends on the files it
touches. A `feat:` or `fix:` under `esphome/` or `mqtt/` releases that part. Other types, like
`chore:` or `docs:`, don't release. Changes to `esphome/tests/` and to shared files (the map, docs,
tools) release neither. If a change affects what a bridge does, change both bridges.

Pull requests are squash-merged. Their titles must follow
[Conventional Commits](https://www.conventionalcommits.org/), like `feat: add a sensor` or
`fix: correct the outlet temperature`.
