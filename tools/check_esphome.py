#!/usr/bin/env python3
"""Check the ESPHome configs against registers/controller.yaml, enforce read-only (except the opt-in
writes package), and check versions.

Every YAML file under esphome/ (except secrets) is checked on its own, so the packages are checked
whether or not a device config includes them.
"""
import json
import re
import sys
from dataclasses import dataclass, replace
from functools import reduce
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ESPHOME = ROOT / "esphome"
PACKAGE = ESPHOME / "packages" / "boiler.yaml"
WRITE_COMPONENTS = {"switch", "number", "select", "output", "button", "light", "fan", "cover", "climate", "lock", "valve"}
# Any of these keys on a modbus entity would let it send something other than a function 03 read.
WRITE_KEYS = {"custom_command", "write_lambda", "use_write_multiple", "write_multiply"}
# packages/writes.yaml is the one opt-in file allowed to write, through template numbers and switches, its own
# WHITELIST table and the Allow Writes switch, and only to these registers. Never high limits, fans, ignition or
# freeze. No other file may include it, except the configs in esphome/tests/ that CI builds.
WRITES = ESPHOME / "packages" / "writes.yaml"
ALLOW = "ctl_allow_writes"
CONTROL_REGISTERS = {1163, 1164, 1165, 1166, 1167, 1181, 1252, 1262, 1286, 1287, 1288, 1289, 1608, 1700}
# The modbus_client actions that send something other than a function 03 read. In writes.yaml a write's
# start_address is a block start (whole-block CRC writes) or the whitelisted register controls_write
# checked and left in ctl_pending_reg. Nowhere else may write at all.
CLIENT_WRITES = {"modbus_client.write_single_register", "modbus_client.write_multiple_registers",
                 "modbus_client.write_single_coil", "modbus_client.write_multiple_coils",
                 "modbus_client.read_write_multiple_registers", "modbus_client.send"}
CLIENT_READS = {"modbus_client.read_holding_registers"}
BLOCK_STARTS = {1152, 1219, 1600}
PENDING = "<lambda return id(ctl_pending_reg);>"
# C++ that would write around the checks above.
RAW_WRITE = re.compile(r"ModbusCommandItem|create_write|queue_pdu|write_single_register\(|write_multiple_registers\(")


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor("!secret", lambda loader, node: f"<secret {node.value}>")
Loader.add_constructor("!include", lambda loader, node: f"<include {node.value}>")
Loader.add_constructor("!lambda", lambda loader, node: f"<lambda {node.value}>")


def known_addresses(regmap):
    addrs = {}
    for section in ("live", "status", "counters", "settings", "info"):
        for entry in regmap[section]:
            base = entry["address"] if isinstance(entry["address"], list) else [entry["address"]]
            for a in base + entry.get("mirrors", []):
                addrs[a] = entry
    return addrs


def client_actions(node):
    """Every modbus_client.* action anywhere in a config, as (name, settings)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(k, str) and k.startswith("modbus_client"):
                yield k, v
            yield from client_actions(v)
    elif isinstance(node, list):
        for item in node:
            yield from client_actions(item)


def check_client(path, cfg):
    """modbus_client may only read holding registers, except writes.yaml's checked writes."""
    errors = []
    if "modbus_client" in cfg:
        errors.append("a bare modbus_client device is not allowed (lambdas could write through it)")
    if RAW_WRITE.search(path.read_text()):
        errors.append("C++ write call in a lambda; writes go through the modbus_client actions only")
    for name, conf in client_actions(cfg):
        if name in CLIENT_READS:
            continue
        if path != WRITES or name not in CLIENT_WRITES - {"modbus_client.send", "modbus_client.write_single_coil",
                                                            "modbus_client.write_multiple_coils",
                                                            "modbus_client.read_write_multiple_registers"}:
            errors.append(f"{name} is not allowed here (read-only)")
            continue
        start = conf.get("start_address")
        if name == "modbus_client.write_multiple_registers" and start not in BLOCK_STARTS:
            errors.append(f"{name}: start_address {start} is not a checksummed block start")
        if name == "modbus_client.write_single_register" and start != PENDING:
            errors.append(f"{name}: start_address must be the checked id(ctl_pending_reg), not {start}")
    return errors


def check_writes(path, cfg, known):
    """writes.yaml may write, but only through template entities, only to CONTROL_REGISTERS, only while the
    Allow Writes switch is on, and never at boot."""
    errors = []
    for comp in WRITE_COMPONENTS & cfg.keys():
        if comp not in ("number", "switch"):
            errors.append(f"write-capable component present: {comp}")
        for ent in cfg[comp]:
            if ent.get("platform") != "template":
                errors.append(f"{ent.get('name')}: {comp} must be a template (writes go through controls_write)")
    switches = {ent.get("id"): ent for ent in cfg.get("switch", [])}
    allow = switches.pop(ALLOW, None)
    if allow is None:
        errors.append(f"no {ALLOW} switch")
    elif (allow.get("optimistic") is not True or allow.get("restore_mode") not in ("RESTORE_DEFAULT_OFF", "ALWAYS_OFF")
          or {"turn_on_action", "turn_off_action", "lambda"} & allow.keys()):
        errors.append(f"{ALLOW} must be optimistic, start off (RESTORE_DEFAULT_OFF or ALWAYS_OFF) and have no actions")
    for sid, ent in switches.items():
        # Any other restore mode runs turn_on/turn_off_action in setup, which would write at boot.
        if ent.get("restore_mode") != "DISABLED":
            errors.append(f"{ent.get('name')}: switch must have restore_mode: DISABLED (no write at boot)")
    text = path.read_text()
    table = re.search(r"WHITELIST\[\] = \{(.*?)\n\s*\};", text, re.S)
    if not table:
        return errors + ["no WHITELIST table"]
    gate = text[table.end():table.end() + 900]
    if f"id({ALLOW}).state" not in gate:
        errors.append(f"the whitelist check must also require id({ALLOW}).state")
    if "id(ctl_fw_ok)" not in gate:
        errors.append("the whitelist check must also require the firmware check, id(ctl_fw_ok)")
    regs = {int(r) for r in re.findall(r"\{(\d+),", table.group(1))}
    sane = re.search(r"SANE\[\] = \{(.*?)\n\s*\};", text, re.S)
    if not sane:
        errors.append("no SANE table (what each register can hold before it is written)")
    elif (have := {int(r) for r in re.findall(r"\{(\d+),", sane.group(1))}) != regs:
        errors.append(f"SANE and WHITELIST must list the same registers: {sorted(have ^ regs)}")
    if bad := regs - CONTROL_REGISTERS:
        errors.append(f"WHITELIST has registers outside CONTROL_REGISTERS: {sorted(bad)}")
    if bad := regs - known.keys():
        errors.append(f"WHITELIST registers not in registers/controller.yaml: {sorted(bad)}")
    # Every write action must sit under an `if` whose condition requires id(ctl_go), set only by
    # controls_commit when every check passed.
    def writes_under(node, guarded):
        bad = 0
        if isinstance(node, dict):
            for k, v in node.items():
                if k.startswith("modbus_client.write") and not guarded:
                    bad += 1
                g = guarded
                if k == "if" and isinstance(v, dict) and "id(ctl_go)" in str(v.get("condition", "")):
                    g = True
                bad += writes_under(v, g)
        elif isinstance(node, list):
            bad += sum(writes_under(x, guarded) for x in node)
        return bad
    if n := writes_under(cfg.get("script", []), False):
        errors.append(f"{n} modbus_client write(s) not under an `if` that requires id(ctl_go)")
    called = {int(r) for r in re.findall(r"reg: (\d+)", text)}
    if bad := called - regs:
        errors.append(f"controls_write called for registers not in WHITELIST: {sorted(bad)}")
    return errors


def check_config(path, cfg, known):
    errors = []
    if path == WRITES:
        errors += check_writes(path, cfg, known)
    elif "tests" not in path.relative_to(ESPHOME).parts and "writes.yaml" in path.read_text():
        errors.append("only esphome/tests/ may include packages/writes.yaml; users add it themselves")
    errors += check_client(path, cfg)
    for comp in cfg:
        if comp in WRITE_COMPONENTS and path != WRITES:
            errors.append(f"write-capable component present: {comp}")
    for platform_list in (cfg.get("sensor", []), cfg.get("binary_sensor", []), cfg.get("text_sensor", [])):
        for ent in platform_list:
            if ent.get("platform") != "modbus_controller":
                continue
            for key in WRITE_KEYS & ent.keys():
                errors.append(f"{ent['name']}: {key} is not allowed (read-only)")
            if ent.get("register_type") != "holding":
                errors.append(f"{ent['name']}: register_type must be holding (function 04 is rejected)")
            addr = ent["address"]
            if addr not in known:
                errors.append(f"{ent['name']}: address {addr} not in registers/controller.yaml")
            elif known[addr]["confidence"] == "unknown" and not ent.get("disabled_by_default"):
                errors.append(f"{ent['name']}: unknown register {addr} must be disabled_by_default")
    return [f"{path.relative_to(ROOT)}: {e}" for e in errors]


_DWORD_TYPES = ("U_DWORD", "S_DWORD", "U_DWORD_R", "S_DWORD_R", "FP32", "FP32_R")
_REUSE_ORDER = {"auto": 0, True: 1, False: 2}  # ESPHome's sort order at one address
_MAX_REGISTERS = 125  # most registers one function 03 read may ask for
_MAX_OFFSET = 255  # an entity's byte offset in the reply is a uint8_t


@dataclass(frozen=True)
class Read:
    start: int
    count: int
    members: tuple
    shared: bool = False  # another entity starts at `start` too
    forced: bool = False  # a member has `reuse_previous_range: false`

    @property
    def end(self):
        return self.start + self.count


def _width(ent):
    return 2 if ent.get("value_type") in _DWORD_TYPES else 1


def _add(reads, ent):
    """reads plus one entity, the way RangeBuilder in ESPHome 2026.11.2 (modbus_controller.cpp) places it:
    reuse the previous entity's register, extend the read (across a gap with `reuse_previous_range: true`),
    fall inside a read whose start address is shared, share the start address, or start a new read."""
    addr, width = ent["address"], _width(ent)
    reuse = ent.get("reuse_previous_range", "auto")
    if not reads:
        return (Read(addr, width, (ent,), forced=reuse is False),)
    r, prev = reads[-1], reads[-1].members[-1]
    fits = (addr - r.start) * 2 <= _MAX_OFFSET
    if reuse is not False and (
        (addr == r.end - _width(prev) and prev["address"] + _width(prev) == r.end and width == _width(prev))
        or (r.shared and not r.forced and r.start <= addr and addr + width <= r.end and fits)
    ):
        return reads[:-1] + (replace(r, members=r.members + (ent,)),)
    if (
        reuse is not False
        and (addr >= r.end if reuse is True else addr == r.end)
        and addr + width - r.start <= _MAX_REGISTERS
        and fits
    ):
        return reads[:-1] + (replace(r, count=addr + width - r.start, members=r.members + (ent,)),)
    if addr == r.start:
        return reads[:-1] + (
            replace(r, count=max(r.count, width), members=r.members + (ent,), shared=True,
                    forced=r.forced or reuse is False),
        )
    return reads + (Read(addr, width, (ent,), forced=reuse is False),)


def _sort_key(ent):
    return ent["address"], _REUSE_ORDER[ent.get("reuse_previous_range", "auto")]


def read_ranges(cfg):
    """The reads each modbus_controller sends, as {controller id: (Read, ...)} (see _add)."""
    ents = [
        ent
        for platform in ("sensor", "binary_sensor", "text_sensor")
        for ent in cfg.get(platform, []) or []
        if ent.get("platform") == "modbus_controller"
    ]
    return {
        ctrl: reduce(_add, sorted((e for e in ents if e["modbus_controller_id"] == ctrl), key=_sort_key), ())
        for ctrl in {e["modbus_controller_id"] for e in ents}
    }


def check_reply_lengths(cfg):
    """ESPHome gives a late reply to whichever read is waiting (slave address and function code are all it
    checks), so every read on the bus must have a reply length no other read has, and every entity must
    drop a reply of any other length (see "Reply length" in boiler.yaml)."""
    reads = [read for ctrl_reads in read_ranges(cfg).values() for read in ctrl_reads]
    lengths = [2 * read.count for read in reads]

    def span(read):
        return f"r{read.start}-r{read.end - 1}"

    def guard(read):
        return f"if (data.size() != {2 * read.count}) return "

    shared = [
        f"read {span(read)}: another read on the bus also returns {2 * read.count} bytes"
        for read in reads
        if lengths.count(2 * read.count) > 1
    ]
    unguarded = [
        f"{ent['name']}: lambda must start with `{guard(read)}...` (read {span(read)})"
        for read in reads
        for ent in read.members
        if not ent.get("lambda", "").lstrip().startswith(guard(read))
    ]
    return shared + unguarded


def check_versions():
    """release-please bumps these together; a mismatch means one was edited by hand. The ESPHome package
    is the "esphome" component (tags esphome-vX.Y.Z); the MQTT bridge in mqtt/ is checked by its tests."""
    expected = json.loads((ROOT / ".release-please-manifest.json").read_text())["esphome"]
    errors = []
    project = yaml.load(PACKAGE.read_text(), Loader=Loader)["esphome"]["project"]["version"]
    if project != expected:
        errors.append(f"{PACKAGE.relative_to(ROOT)}: project version {project} != manifest {expected}")
    readme = ESPHOME / "README.md"
    refs = re.findall(r"@esphome-v([^\s#]+)\s*# x-release-please-version", readme.read_text())
    if not refs:
        errors.append(f"{readme.relative_to(ROOT)}: no package refs marked x-release-please-version")
    for ref in refs:
        if ref != expected:
            errors.append(f"{readme.relative_to(ROOT)}: package ref esphome-v{ref} != manifest {expected}")
    return errors


def main() -> int:
    regmap = yaml.safe_load((ROOT / "registers" / "controller.yaml").read_text())
    known = known_addresses(regmap)
    errors, n = [], 0

    for path in sorted(ESPHOME.rglob("*.yaml")):
        if path.name.startswith("secrets") or ".esphome" in path.parts:
            continue
        cfg = yaml.load(path.read_text(), Loader=Loader) or {}
        errors += check_config(path, cfg, known)
        errors += [f"{path.relative_to(ROOT)}: {e}" for e in check_reply_lengths(cfg)]
        n += sum(1 for e in cfg.get("sensor", []) if e.get("platform") == "modbus_controller")
    errors += check_versions()

    for e in errors:
        print("ERROR:", e)
    print(f"{n} modbus sensors checked, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
