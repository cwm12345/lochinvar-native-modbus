# Changelog

## [0.1.5](https://github.com/KB1RMA/lochinvar-native-modbus/compare/esphome-v0.1.4...esphome-v0.1.5) (2026-12-17)


### Features

* add Settings Last Read, a timestamp of the last settings read ([ac42403](https://github.com/KB1RMA/lochinvar-native-modbus/commit/ac42403d42168720a2a96b844dd6c02e9fa699f1))
* read more settings, the DHW counters, the pump block and vacation mode ([352ea36](https://github.com/KB1RMA/lochinvar-native-modbus/commit/352ea36be1d868cac41dd248c37eb12ec01101f4))
* read more settings, the DHW counters, the pump block and vacation mode ([008fa58](https://github.com/KB1RMA/lochinvar-native-modbus/commit/008fa58db052d51d669fdb72e15dfed1f1c8da57))


### Bug Fixes

* address review of Settings Last Read ([fecddec](https://github.com/KB1RMA/lochinvar-native-modbus/commit/fecddeca17f6e50aa53ba7db7de96c5f42c5b85e))

## [0.1.4](https://github.com/KB1RMA/lochinvar-native-modbus/compare/esphome-v0.1.3...esphome-v0.1.4) (2026-12-07)


### Bug Fixes

* ESPHome: a late Modbus reply is no longer published as the next read's value. After a reboot one could show the inlet temperature as Outdoor Temperature until the next poll. ([74fa0de](https://github.com/KB1RMA/lochinvar-native-modbus/commit/74fa0dec551cbd529cad527c5705a70753321b3d))
* ESPHome: settings and lifetime counters also drop a reply of the wrong length, so a late reply can't publish a wrong counter value that Home Assistant would count as a meter reset. ([74fa0de](https://github.com/KB1RMA/lochinvar-native-modbus/commit/74fa0dec551cbd529cad527c5705a70753321b3d))
* ESPHome: the package now polls the boiler with 2 requests every 5 s (was 9) and 4 every 5 min (was 11), each with its own reply length, and waits up to 600 ms for a reply (was 250 ms). ([74fa0de](https://github.com/KB1RMA/lochinvar-native-modbus/commit/74fa0dec551cbd529cad527c5705a70753321b3d))

## [0.1.3](https://github.com/KB1RMA/lochinvar-native-modbus/compare/esphome-v0.1.2...esphome-v0.1.3) (2026-12-07)


### Features

* expose ramp delay, timing and offset settings ([#29](https://github.com/KB1RMA/lochinvar-native-modbus/issues/29)) ([f964f0c](https://github.com/KB1RMA/lochinvar-native-modbus/commit/f964f0c160ca053565b1dd5f54535b2292abb6db))

## [0.1.2](https://github.com/KB1RMA/lochinvar-native-modbus/compare/esphome-v0.1.1...esphome-v0.1.2) (2026-11-04)


### Features

* expose outdoor reset, DHW and switch-time settings ([1761134](https://github.com/KB1RMA/lochinvar-native-modbus/commit/176113485378330fd697732b207b85210bef046b))


### Bug Fixes

* container: a Modbus exception on one slow block now only clears that block's settings or counters; the other slow blocks keep updating ([1761134](https://github.com/KB1RMA/lochinvar-native-modbus/commit/176113485378330fd697732b207b85210bef046b))

## [0.1.1](https://github.com/KB1RMA/lochinvar-native-modbus/compare/esphome-v0.1.0...esphome-v0.1.1) (2026-10-25)


### Features

* publish the target temperature, SH1 reset target and dual-sensor differences ([#9](https://github.com/KB1RMA/lochinvar-native-modbus/issues/9)) ([25b4ebf](https://github.com/KB1RMA/lochinvar-native-modbus/commit/25b4ebffd6cc36b5e56fa79596c693a20cb10ec2))

## 0.1.0 (2026-10-25)


### Features

* add Delta T sensor and drop zero temperature readings ([33313db](https://github.com/KB1RMA/lochinvar-native-modbus/commit/33313db257d121c9ad7c5543b2fbfb15a6759c68))
* ESP32-S3 USB host bridge as ESPHome packages ([9d1b504](https://github.com/KB1RMA/lochinvar-native-modbus/commit/9d1b5041456610b8726eba1e4be00b0d97c49997))
* **esphome:** release the package on its own, pulled from github://KB1RMA/lochinvar-native-modbus/esphome/packages/boiler.yaml@esphome-vX.Y.Z ([e155fad](https://github.com/KB1RMA/lochinvar-native-modbus/commit/e155fadc69eb882d8d818d8e22c8b2cc4c02b949))
* **mqtt:** add a read-only Modbus RTU to MQTT bridge with Home Assistant discovery, published as ghcr.io/kb1rma/lochinvar-native-modbus for amd64, arm64 and arm/v7 ([e155fad](https://github.com/KB1RMA/lochinvar-native-modbus/commit/e155fadc69eb882d8d818d8e22c8b2cc4c02b949))
* **mqtt:** read settings from flags, environment variables, _FILE variables (Docker secrets) or a KEY=VALUE config file, with TLS and a private CA through MQTT_CA_FILE ([e155fad](https://github.com/KB1RMA/lochinvar-native-modbus/commit/e155fadc69eb882d8d818d8e22c8b2cc4c02b949))
* **mqtt:** reopen the serial port after 3 minutes of silence, backing off to 30 minutes, counted by Link Reconnects ([e155fad](https://github.com/KB1RMA/lochinvar-native-modbus/commit/e155fadc69eb882d8d818d8e22c8b2cc4c02b949))
* show status code 7 as Ignition ([1afa557](https://github.com/KB1RMA/lochinvar-native-modbus/commit/1afa5578575e4671ec65ae4f5a974f1d833cd816))


### Bug Fixes

* clear readings when the boiler link drops ([c169d22](https://github.com/KB1RMA/lochinvar-native-modbus/commit/c169d223739361708c71e246d667535be99b9390))
* **esphome:** keep Failed Ignitions from counting reads of the ignition counters taken during prepurge or ignition ([e155fad](https://github.com/KB1RMA/lochinvar-native-modbus/commit/e155fadc69eb882d8d818d8e22c8b2cc4c02b949))
* **esphome:** restart the ESP after 3 minutes of a dead boiler link, counted by a new Link Watchdog Restarts sensor ([e155fad](https://github.com/KB1RMA/lochinvar-native-modbus/commit/e155fadc69eb882d8d818d8e22c8b2cc4c02b949))
* show Heat Demand and Flame Present as On/Off ([bdaf418](https://github.com/KB1RMA/lochinvar-native-modbus/commit/bdaf41842860d770962baa107c6b104329b6ab11))
