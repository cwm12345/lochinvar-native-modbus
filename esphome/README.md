# ESPHome package

Run the bridge on a small ESP32-S3 board plugged into the boiler's **PC Connection** port. The board
sends the readings to Home Assistant over Wi-Fi, using the ESPHome API or MQTT. This is the easiest
way if you run Home Assistant OS.

For what you get and which boilers work, see the [main README](../README.md). If you'd rather use a
computer you already have by the boiler, see the [Docker container](../mqtt/README.md).

```
Boiler's PC Connection port  --USB cable-->  ESP32-S3  --Wi-Fi-->  Home Assistant
```

## What you need

- A Lochinvar boiler with the SMART SYSTEM display and a USB **PC Connection** port. See
  [Will it work on my boiler?](../README.md#will-it-work-on-my-boiler)
- An **ESP32-S3** board whose native USB port can act as a USB host and supply 5 V. We used an
  ESP32-S3-DevKitC-1 clone. Its two USB ports are labeled **USB** and **COM**.
- A USB cable from the board's USB port to the boiler. The boiler end is USB-B (the square printer
  kind). The board end is usually USB-C or micro-USB.
- A second USB cable and power supply for the board.
- A soldering iron and a little solder.
- A recent ESPHome. Our automatic checks build with ESPHome 2026.10.0. Device Builder (the ESPHome
  add-on or dashboard) is the easiest way to use it.

## Wiring it up

1. Bridge the **USB-OTG** solder pad on the board. Put a small blob of solder across its two halves.
2. Plug the boiler's USB cable into the board's **USB** port (sometimes labeled "OTG").
3. Power the board through its other port (labeled **COM** or **UART**).

> [!IMPORTANT]
> Don't skip the solder pad. The boiler's USB chip gets its power from the ESP32's USB port, and out of
> the box that port sends no power. Powering the board through COM does not fix this. Without the pad,
> the boiler never shows up and the log says "Channel not initialised".

You don't need to set the baud rate or device ID. The package does that (19200 baud, 8N1, ID 1).

The boiler's display keeps working as normal. You can't use Lochinvar's WinPro software on the port at
the same time, because the ESP is using it.

## Setting it up

The bridge is an [ESPHome package](https://esphome.io/components/packages.html). Your config holds
your board, Wi-Fi and Home Assistant settings. Two lines then pull in the boiler part from GitHub. You
never copy the sensors into your own file.

### Quick start with ESPHome Device Builder

1. Wire the board as above.
2. In Device Builder, click **New device**. Name it something like `boiler` and pick **ESP32-S3**.
   Device Builder fills in the board, Wi-Fi, API and OTA parts for you.
3. Click **Edit** and add these lines at the end of the file:

   ```yaml
   packages:
     transport: github://KB1RMA/lochinvar-native-modbus/esphome/packages/usb-ft232.yaml@esphome-v0.1.5 # x-release-please-version
     boiler: github://KB1RMA/lochinvar-native-modbus/esphome/packages/boiler.yaml@esphome-v0.1.5 # x-release-please-version
   ```

4. Make sure the `esp32:` block uses the ESP-IDF framework (`type: esp-idf`). The USB host needs it.
5. Click **Install**. The first time, plug the board's **COM** port into your computer and choose
   "Plug into this computer". After that, updates go over Wi-Fi.
6. In Home Assistant, go to **Settings > Devices & services**. The new device shows up there.
   Click **Configure** to add it. If it asks for a key, copy the `key:` line from the device's
   config.

Within a few seconds you should see Boiler Link OK turn on and the temperatures fill in. Check them
against the boiler's display.

### Full example (Home Assistant API)

This is a complete config. Everything below `packages:` comes from this project.

```yaml
esphome:
  name: boiler
  friendly_name: Boiler

esp32:
  variant: esp32s3
  framework:
    type: esp-idf          # required for the USB host

logger:

api:
  encryption:
    key: !secret api_key

ota:
  - platform: esphome

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password

packages:
  transport: github://KB1RMA/lochinvar-native-modbus/esphome/packages/usb-ft232.yaml@esphome-v0.1.5 # x-release-please-version
  boiler: github://KB1RMA/lochinvar-native-modbus/esphome/packages/boiler.yaml@esphome-v0.1.5 # x-release-please-version
```

Entities are named after your `friendly_name`, like `sensor.boiler_outlet_temperature` and
`binary_sensor.boiler_heat_demand`. The [main README](../README.md#what-you-get) lists them all.

The package sets its own clock with SNTP (`time:` with id `boiler_time`), for Settings Last Read. It
needs to reach an NTP server (`pool.ntp.org` by default). Without one, Settings Last Read stays
unknown and nothing else changes. At the first sync after boot it reads the installer settings once
more, so Settings Last Read doesn't wait 5 minutes.

### Using MQTT instead of the API

Swap the `api:` block for `mqtt:`. Home Assistant then finds the sensors by itself, using MQTT
discovery (on by default).

```yaml
mqtt:
  broker: !secret mqtt_broker
  username: !secret mqtt_username
  password: !secret mqtt_password
```

### Pinning and updating

The `@esphome-v...` at the end of each line locks you to one release, so your setup won't change by
surprise. To update, change the version in **every** line and click **Install**. See
[CHANGELOG.md](CHANGELOG.md) for what changed.

### Changing the package

You can override anything in the package from your own config, the usual ESPHome way. For example,
add filters to a sensor by its `id` (like `outlet_temp`), or change `update_interval`. Look in
[`packages/boiler.yaml`](packages/boiler.yaml) for the ids. Please don't add anything that writes to
the boiler.

### Choosing a transport

The `transport` line picks how the ESP32 reaches the boiler:

- `usb-ft232.yaml`: the ESP32-S3 talks to the boiler's USB port. **This is the tested way.**
- `uart.yaml`: uses the ESP32's own serial pins. This has not been tested. It only helps if you reach
  the boiler's serial line some other way. To pick the pins, set `uart_tx_pin` and `uart_rx_pin`
  under `substitutions:`. They default to GPIO17 and GPIO16.

### Building from a copy of this repo

Use [`lochinvar.yaml`](lochinvar.yaml). It loads the packages from your copy instead of GitHub. Copy
`secrets.example.yaml` to `secrets.yaml` and fill in your Wi-Fi and MQTT details.

## Troubleshooting

| What you see | What to check |
|---|---|
| Log says "Channel not initialised" | The USB-OTG pad isn't bridged, or the cable is in the COM port |
| Boiler Link OK stays off | Is the cable in **PC Connection**, not USB Memory Drive? Try another cable. |
| Boiler Link OK turns off later | The link dropped. See below. |
| Temperatures look a few degrees off | The display lags about 10 s. Compare while the burner is steady. |
| Boiler Status reads "Unknown (n)" | A status we haven't seen yet, maybe a lockout. Please open an issue with the number and what the display says. |

## When the link drops

Sometimes the boiler stops answering. When it does:

- the readings show as unavailable,
- Boiler Link OK turns off,
- Boiler Status reads "Link lost".

If the link stays down for 3 minutes, the ESP restarts itself. "Link Watchdog Restarts" counts how
often that happened. If restarts don't bring it back, unplug the boiler's USB cable and plug it back
in.

## Changing settings (opt-in writes)

Everything above only reads. If you also want to change a few settings from Home Assistant, there is a
separate package for that, `packages/writes.yaml`. You only get it if you add it yourself, so read this
first.

Add it under the other two packages:

```yaml
packages:
  transport: github://KB1RMA/lochinvar-native-modbus/esphome/packages/usb-ft232.yaml@esphome-v0.1.5 # x-release-please-version
  boiler: github://KB1RMA/lochinvar-native-modbus/esphome/packages/boiler.yaml@esphome-v0.1.5 # x-release-please-version
  writes: github://KB1RMA/lochinvar-native-modbus/esphome/packages/writes.yaml@esphome-v0.1.5 # x-release-please-version
```

Then turn on **Allow Writes**. It's with the device's configuration entities in Home Assistant, and it
starts off. While it's off, every change is refused and the ESP log says so. It keeps its setting across
restarts, and turning it on or off sends nothing to the boiler. Turn it off any time you want the boiler
left alone.

What you can change:

| Setting | Register | Range | How it's written |
|---|---|---|---|
| DHW Tank Setpoint | r1286 | 110-140 °F | One register |
| SH1, SH2 and SH3 Setpoint | r1287-r1289 | 70-140 °F | One register |
| Vacation Mode | r1700 | Off or on | One register |
| SH1 outdoor reset curve: Outdoor Low, Setpoint at Outdoor Low, Outdoor High, Setpoint at Outdoor High, Outdoor Shutdown | r1163-r1167 | Per setting, inside the display's own ranges | Whole settings block |
| DHW Boiler Setpoint | r1181 | 120-180 °F | Whole settings block |
| Boost Temperature | r1252 | 0-30 °F | Whole settings block |
| Boiler Pump Delta T | r1262 | 10-40 °F | Whole settings block |
| Boiler Pump Standby Volts | r1608 | 0-3.0 V | Whole pump block |

Nothing else can be written. High limits, fan speeds, ignition and freeze protection are never on the list,
and a value outside its range is refused. (A block write does send the rest of its block back too, unchanged,
exactly as just read.) The boiler's own limits apply too: the tank setpoint can't go above
TANK MAX SETPT, the SH setpoints (and the setpoints on the SH1 curve) stay between MIN and MAX SH SETPT, and
the SH1 curve has to stay in order (Outdoor Low below Outdoor High, and so on).

What to expect:

- Before every write, the ESP reads the setting again. If the boiler already holds that value, nothing is
  written. If the current value isn't something that setting can hold, or the controller's firmware string
  doesn't say it's a 938 control, the write is refused: that would mean a different register layout.
- A one-register setting changes right away and doesn't restart anything, so there's no limit on how
  often (vacation mode on an away automation is fine). The boiler does keep them (vacation mode survives a
  power cycle), so don't drive them from a control loop.
- Most settings sit in a block guarded by a checksum, and the boiler ignores a write to one register
  there. So the ESP reads the whole block, checks its checksum, changes the one value, works out the new
  checksum and writes the block back. The boiler then saves and restarts its control for about 2 s, the
  same as when you save a setting at the display. The link drops for up to a minute and the readings come
  back by themselves. If a zone is calling, the restart also makes the burner light once and run up to its
  off point (15 s to 2 min on ours), even if it was holding off: one more ignition per block change.
  Because each one is a save and a restart, block changes wait while the burner is lit
  or about to light (Flame Present, Burner Request), and are limited to one every 10 minutes, none in the
  first 10 minutes after the ESP starts. A change that comes too soon or while the burner is on is refused
  and the log says why; try again later. Don't put these on a frequent automation.
- If the checksum read from the boiler doesn't add up, nothing is written. A block sent with a wrong
  checksum is acknowledged and dropped by the boiler, so it changes nothing.
- One change at a time: each waits for the one before it to finish.
- The settings here are read every 5 minutes (and right after a change), so a change made at the display
  shows up within 5 minutes.
- The number in Home Assistant is what the boiler reports after the write, not what you typed, and the
  ESP log says whether the write took. If the read right after a block write fails (the restart), it's
  tried again every 30 s.
- Nothing is written when the ESP starts up. If you use MQTT, don't send retained commands to these
  entities: the broker would send a retained command again every time the ESP reconnects.

This was worked out and tested on a WHB399N with firmware SIT 547_00. Other models or firmware could
differ, so watch the display the first time you change something. The Docker container can't write
at all.

## Files

| Path | What it is |
|---|---|
| `packages/boiler.yaml` | The package: Modbus setup and every entity. Read-only. |
| `packages/writes.yaml` | Optional: changes a short list of settings. See [Changing settings](#changing-settings-opt-in-writes). |
| `packages/usb-ft232.yaml` | Transport: the ESP32-S3 as USB host for the boiler's FT232R chip |
| `packages/uart.yaml` | Transport: the ESP32's own UART pins (untested) |
| `lochinvar.yaml` | A complete device config built from the packages |
| `tests/` | Extra configs that the automatic checks build |
