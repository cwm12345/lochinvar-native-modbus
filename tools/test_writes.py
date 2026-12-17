#!/usr/bin/env python3
"""Test the safety checks in esphome/packages/writes.yaml without a boiler.

The checks are C++ lambdas inside the YAML. This takes the two that decide whether a write goes out (the
gate at the top of controls_write, and controls_commit, which checks the fresh read and builds the
words to send), compiles them unchanged into a small program with stand-ins for the ESP (globals,
the Allow Writes switch, millis(), logging), and runs scenarios a real boiler rarely reaches: a lower
TANK MAX, SH limits, an out-of-order curve, a bad CRC, a value the register can't hold, the cooldown.

Needs a C++17 compiler: $CXX, or c++ / g++ / clang++ on PATH, or `pip install ziglang`.
Timing (the modbus_client actions and their replies) is not covered here; that needs a boiler.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WRITES = ROOT / "esphome" / "packages" / "writes.yaml"


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor("!lambda", lambda loader, node: node.value)
Loader.add_constructor("!secret", lambda loader, node: node.value)
Loader.add_constructor("!include", lambda loader, node: node.value)


def first_lambda(cfg, script_id):
    script = next(s for s in cfg["script"] if s["id"] == script_id)
    return next(a["lambda"] for a in script["then"] if isinstance(a, dict) and "lambda" in a)


CPP_TYPES = {"int": "int", "bool": "bool", "uint32_t": "uint32_t", "std::vector<uint16_t>": "std::vector<uint16_t>"}


def program(cfg):
    decls, resets = [], []
    for g in cfg["globals"]:
        t = CPP_TYPES[g["type"]]
        decls.append(f"static {t} {g['id']};")
        resets.append(f"  {g['id']} = {t}({g.get('initial_value', '')});")
    return r"""
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

static std::string log_text;
static void log_line(const char *fmt, ...) {
  char b[512];
  va_list a;
  va_start(a, fmt);
  vsnprintf(b, sizeof b, fmt, a);
  va_end(a);
  log_text += b;
  log_text += " | ";
}
#define ESP_LOGI(tag, ...) log_line(__VA_ARGS__)
#define ESP_LOGW(tag, ...) log_line(__VA_ARGS__)
#define id(x) x
static uint32_t now_ms = 0;
static uint32_t millis() { return now_ms; }
struct Switch { bool state = false; };
static Switch ctl_allow_writes, ctl_vacation;
""" + "\n".join(decls) + r"""
static void reset() {
""" + "\n".join(resets) + r"""
}
static void gate(int reg, int raw) {
""" + first_lambda(cfg, "controls_write") + r"""
}
static void commit() {
""" + first_lambda(cfg, "controls_commit") + r"""
}
static void dump(const std::vector<uint16_t> &v) {
  std::cout << v.size();
  for (auto x : v) std::cout << ' ' << x;
  std::cout << '\n';
}
// One case per line on stdin:
//   gate REG RAW ALLOW FW_OK BLOCK_SENT LAST_MS NOW_MS
//   commit REG VAL BASE N W0 W1 ...
int main() {
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::string op;
    in >> op;
    reset();
    log_text.clear();
    if (op == "gate") {
      int reg, raw, allow, fw, sent;
      uint32_t last, now;
      in >> reg >> raw >> allow >> fw >> sent >> last >> now;
      ctl_allow_writes.state = allow;
      ctl_fw_ok = fw;
      ctl_block_sent = sent;
      ctl_last_block_ms = last;
      now_ms = now;
      gate(reg, raw);
      std::cout << ctl_pending_reg << ' ' << ctl_pending_val << '\n';
    } else {
      int reg, val, base, n;
      in >> reg >> val >> base >> n;
      std::vector<uint16_t> v(n);
      for (auto &x : v) in >> x;
      ctl_pending_reg = reg;
      ctl_pending_val = val;
      ctl_snap = v;
      ctl_snap_base = base;
      commit();
      std::cout << (ctl_go ? 1 : 0) << '\n';
      dump(ctl_write_a);
      dump(ctl_write_b);
    }
    std::cout << log_text << '\n';
  }
}
"""


def compiler():
    for c in [os.environ.get("CXX"), "c++", "g++", "clang++"]:
        if c and shutil.which(c):
            return [c]
    try:
        import ziglang  # noqa: F401

        return [sys.executable, "-m", "ziglang", "c++"]
    except ImportError:
        sys.exit("no C++ compiler: set CXX, install g++ or clang++, or pip install ziglang")


# --- boiler values, the way the control stores them


def temp(f):
    return 0x8000 | (9468 + round(f * 25))


def crc_bytes(data):
    """CRC-16/MODBUS (init 0xFFFF, poly 0xA001 reflected)."""
    c = 0xFFFF
    for x in data:
        c ^= x
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return c


assert crc_bytes(b"123456789") == 0x4B37  # the standard check value


def crc16(words):
    """Over registers fed low byte first, the way the control stores its block CRCs."""
    return crc_bytes(bytes(b for w in words for b in (w & 0xFF, w >> 8)))


def main_block(**over):
    """r1152-r1289 (138 registers) like our boiler's, with a valid CRC in r1284."""
    regs = {
        1163: temp(25), 1164: temp(180), 1165: temp(70), 1166: temp(70), 1167: temp(70),
        1181: temp(150), 1187: temp(60), 1188: temp(140), 1189: temp(60), 1190: 0x8000 | 14215,  # 189.88 F
        1252: 0, 1262: 20 * 25, 1286: temp(125), 1287: temp(110), 1288: temp(76), 1289: temp(120),
        1152: 0x1804, 1153: 900,
    }
    crc = over.pop("crc", None)
    regs.update({int(k[1:]): v for k, v in over.items()})
    v = [regs.get(1152 + i, 7 * i % 256) for i in range(138)]
    v[132] = crc16(v[:132]) if crc is None else crc
    return v


def pump_block(crc=None, **over):
    v = [1, 200, 30, 40, 100, 0, temp(215), 1000, 90, 1, 0]
    for k, x in over.items():
        v[int(k[1:]) - 1600] = x
    v[10] = crc16(v[:10]) if crc is None else crc
    return v


def run(exe, cases):
    text = "\n".join(c for c, _ in cases) + "\n"
    out = subprocess.run(exe, input=text, capture_output=True, text=True, check=True).stdout.splitlines()
    return out


def main():
    cfg = yaml.load(WRITES.read_text(encoding="utf-8"), Loader=Loader)
    errors = []
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "writes_test.cpp"
        exe = Path(tmp) / ("writes_test.exe" if os.name == "nt" else "writes_test")
        src.write_text(program(cfg), encoding="utf-8")
        r = subprocess.run(compiler() + ["-std=c++17", "-O1", "-o", str(exe), str(src)], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout + r.stderr)
            sys.exit("the lambdas from writes.yaml didn't compile in the test program")

        # ---- the gate at the top of controls_write
        T = 600000
        gates = [
            # (reg, raw, allow, fw, block_sent, last, now) -> expect written?, log fragment
            ((1270, 1, 1, 1, 0, 0, T), False, "not on the whitelist"),
            ((1288, temp(150), 1, 1, 0, 0, T), False, "not on the whitelist"),
            ((1288, temp(77), 0, 1, 0, 0, T), False, "Allow Writes is off"),
            ((1288, temp(77), 1, 0, 0, 0, T), False, "firmware"),
            ((1288, temp(77), 1, 1, 1, 0, 1000), True, "reading it again"),  # plain: no cooldown
            ((1262, 525, 1, 1, 1, 0, T - 1000), False, "try again in 1 s"),  # boot counts as a block write
            ((1262, 525, 1, 1, 1, 0, T), True, "reading it again"),
            ((1608, 100, 1, 1, 1, 5 * T, 5 * T + 300000), False, "try again in 300 s"),
            ((1608, 100, 1, 1, 0, 0, 1000), True, "reading it again"),
            ((1700, 1, 1, 1, 1, 0, 1000), True, "reading it again"),
            ((1700, 2, 1, 1, 0, 0, T), False, "not on the whitelist"),
        ]
        lines = [f"gate {' '.join(map(str, a))}" for a, _, _ in gates]
        out = run(exe, [(l, None) for l in lines])
        for i, (args, want, frag) in enumerate(gates):
            pend, val = map(int, out[2 * i].split())
            log = out[2 * i + 1]
            if (pend == args[0]) != want or frag not in log or (want and val != args[1]):
                errors.append(f"gate {args}: pending r{pend}={val}, log '{log}' (want {'write' if want else 'refuse'}, '{frag}')")

        # ---- controls_commit on a fresh read
        M = main_block()
        commits = [
            # (reg, val, base, block) -> expect go?, log fragment
            ("wrong size", 1288, temp(77), 1152, M[:100], False, "read before writing failed"),
            ("bad CRC", 1262, 525, 1152, main_block(crc=1), False, "CRC doesn't check out"),
            ("no flag bit", 1288, temp(77), 1152, main_block(r1288=9468 + 76 * 25), False, "not something it can hold"),
            ("reads 250 F", 1287, temp(111), 1152, main_block(r1287=temp(250)), False, "not something it can hold"),
            ("delta too big", 1262, 525, 1152, main_block(r1262=61 * 25), False, "not something it can hold"),
            ("no-op", 1288, temp(76), 1152, M, False, "already holds"),
            ("tank over TANK MAX", 1286, temp(130), 1152, main_block(r1188=temp(120)), False, "TANK MAX"),
            ("tank at TANK MAX", 1286, temp(120), 1152, main_block(r1188=temp(120)), True, "one function 06"),
            ("SH under SH min", 1288, temp(75), 1152, main_block(r1189=temp(80)), False, "SH setpoint limits"),
            ("SH over SH max", 1287, temp(135), 1152, main_block(r1190=temp(130)), False, "SH setpoint limits"),
            ("curve setpoint over SH max", 1164, temp(175), 1152, main_block(r1190=temp(170)), False, "SH setpoint limits"),
            ("SH max 179.88 rounds to 180", 1164, temp(180), 1152, main_block(r1164=temp(170), r1190=0x8000 | (9468 + 4497)), True, "writing r1152"),
            ("SH limits upside down", 1288, temp(77), 1152, main_block(r1189=temp(150), r1190=temp(100)), False, "SH setpoint limits"),
            ("outdoor low not below high", 1163, temp(60), 1152, main_block(r1165=temp(60)), False, "out of order"),
            ("setpoint at low under at high", 1166, temp(140), 1152, main_block(r1164=temp(130)), False, "out of order"),
            ("shutdown not above outdoor low", 1167, temp(40), 1152, main_block(r1163=temp(40)), False, "out of order"),
            ("shutdown equal to outdoor high", 1167, temp(71), 1152, main_block(r1165=temp(71)), True, "writing r1152"),
            ("first half", 1167, temp(71), 1152, M, True, "writing r1152"),
            ("second half", 1262, 525, 1152, M, True, "writing r1152"),
            ("plain", 1288, temp(77), 1152, M, True, "one function 06"),
            ("pump", 1608, 100, 1600, pump_block(), True, "one function 16"),
            ("pump bad CRC", 1608, 100, 1600, pump_block(crc=5), False, "CRC doesn't check out"),
            ("pump volts too high", 1608, 100, 1600, pump_block(r1608=1001), False, "not something it can hold"),
            ("vacation on", 1700, 1, 1700, [0], True, "one function 06"),
            ("vacation no-op", 1700, 1, 1700, [1], False, "already holds"),
            ("vacation odd value", 1700, 1, 1700, [5], False, "not something it can hold"),
            ("nothing pending", 0, 0, 1152, M, False, ""),
        ]
        lines = [f"commit {r} {v} {b} {len(blk)} {' '.join(map(str, blk))}" for _, r, v, b, blk, _, _ in commits]
        out = run(exe, [(l, None) for l in lines])
        for i, (name, reg, val, base, blk, want, frag) in enumerate(commits):
            go = out[4 * i] == "1"
            a = [int(x) for x in out[4 * i + 1].split()][1:]
            b = [int(x) for x in out[4 * i + 2].split()][1:]
            log = out[4 * i + 3]
            if go != want or frag not in log:
                errors.append(f"{name}: go={go}, log '{log}' (want go={want}, '{frag}')")
                continue
            if not go:
                if a or b:
                    errors.append(f"{name}: refused but left words to write")
                continue
            # What a write would send: everything as read, the one register changed, a fresh CRC last.
            if base == 1600:
                want_a = list(blk)
                want_a[reg - 1600] = val
                want_a[10] = crc16(want_a[:10])
                if a != want_a or b:
                    errors.append(f"{name}: pump block words wrong")
            elif 1286 <= reg <= 1289 or reg == 1700:
                if a or b:
                    errors.append(f"{name}: plain write built block words")
            else:
                w = list(blk[:133])
                w[reg - 1152] = val
                w[132] = crc16(w[:132])
                if a != w[:67] or b != w[67:]:
                    errors.append(f"{name}: main block halves wrong")

    for e in errors:
        print("FAIL:", e)
    print(f"{len(gates)} gate cases, {len(commits)} commit cases, {len(errors)} failures")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
