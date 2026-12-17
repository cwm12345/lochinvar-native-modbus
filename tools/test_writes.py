#!/usr/bin/env python3
"""Test the safety checks in esphome/packages/writes.yaml without a boiler.

The checks are C++ lambdas inside the YAML. This takes the two that decide whether a write goes out (the
gate at the top of controls_write, and controls_commit, which checks the fresh read and builds the words
to send), compiles them unchanged into a small program with stand-ins for the ESP (globals, the Allow
Writes switch, Flame Present and Burner Request, millis(), logging), and runs cases a real boiler rarely
reaches: a lower TANK MAX, SH limits, an out-of-order curve, a bad CRC, a value the register can't hold,
the block-write limit, a lit burner, a write that was dropped or already handled.

Then it breaks the package on purpose (MUTATIONS below) and checks that every broken version fails, so
the cases keep proving something. --quick skips that part.

Needs a C++17 compiler: $CXX, or c++ / g++ / clang++ on PATH, or `pip install ziglang`.
Timing (the modbus_client actions and their replies) is not covered here; that needs a boiler.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WRITES = ROOT / "esphome" / "packages" / "writes.yaml"

# Each must fail at least one case. (text in writes.yaml, what to put instead)
MUTATIONS = [
    ("degf(val) > tmax)", "degf(val) > tmax + 50)"),
    ("lo >= hi || ", ""),
    ("c[0] < c[2] && c[1] >= c[3] && c[4] > c[0]", "c[0] < c[2] && c[4] > c[0]"),
    ("c = (c & 1) ? (c >> 1) ^ 0xA001 : c >> 1;", "c = (c & 1) ? (c >> 1) ^ 0xA002 : c >> 1;"),
    ("const bool cooling = block && since < 600000;", "const bool cooling = block && since < 60000;"),
    ("if (cur == val) {", "if (false) {"),
    ("w[r - 1152] = (uint16_t) val;", "w[r - 1151] = (uint16_t) val;"),
    ("id(ctl_write_a).assign(w.begin(), w.begin() + 67);", "id(ctl_write_a).assign(w.begin(), w.begin() + 66);"),
    ("{1700, false, 0, 1},", "{1700, false, 0, 9},"),
    ("(!s.temp || (cur & 0x8000)) && ", ""),
    ("return (int) lroundf(((raw & 0x7FFF) - 9468) / 25.0f);", "return (int) (((raw & 0x7FFF) - 9468) / 25.0f);"),
    ("const bool ok = listed && allowed && id(ctl_fw_ok) && !cooling;", "const bool ok = listed && id(ctl_fw_ok) && !cooling;"),
    ("const bool ok = listed && allowed && id(ctl_fw_ok) && !cooling;", "const bool ok = listed && allowed && !cooling;"),
    ("if (!id(ctl_allow_writes).state) {", "if (false) {"),
    ("if (!plain && millis() - id(ctl_last_block_ms) < 600000) {", "if (false) {"),
    ("if (!known || id(flame_present).state || id(burner_request).state) {", "if (!known || id(flame_present).state) {"),
    ("if (r == 0 || !id(ctl_busy) || id(ctl_committed)) return;", "if (r == 0) return;"),
    ("id(ctl_snap).clear();", ""),
    ("id(ctl_write_b).clear();", ""),
    ("id(ctl_verify_reg) = r;", "id(ctl_verify_reg) = 0;"),
    ("{1181, 0x8000 | (9468 + 120 * 25), 0x8000 | (9468 + 180 * 25)}", "{1181, 0x8000 | (9468 + 120 * 25), 0x8000 | (9468 + 240 * 25)}"),
    ("{1608, 0, 300}", "{1608, 0, 301}"),
]

# What each setting may be written to, in its own units, as esphome/README.md lists them. The gate is
# checked at both ends of each, and the Home Assistant numbers must offer exactly this range.
RANGES = {
    1163: (-20, 60), 1164: (70, 180), 1165: (40, 90), 1166: (60, 140), 1167: (40, 100), 1181: (120, 180),
    1252: (0, 30), 1262: (10, 40), 1286: (110, 140), 1287: (70, 140), 1288: (70, 140), 1289: (70, 140),
    1608: (0, 3.0), 1700: (0, 1),
}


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
struct BinarySensor {
  bool state = false, known = false;
  bool has_state() const { return known; }
};
static Switch ctl_allow_writes, ctl_vacation;
static BinarySensor flame_present, burner_request;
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
//   gate REG RAW ALLOW FW_OK LAST_MS NOW_MS
//   commit REG VAL BASE ALLOW NOW_MS LAST_MS FLAME BURNER KNOWN BUSY COMMITTED N W0 W1 ...
int main() {
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::string op;
    in >> op;
    reset();
    log_text.clear();
    if (op == "gate") {
      int reg, raw, allow, fw;
      uint32_t last, now;
      in >> reg >> raw >> allow >> fw >> last >> now;
      ctl_allow_writes.state = allow;
      ctl_fw_ok = fw;
      ctl_last_block_ms = last;
      now_ms = now;
      ctl_committed = true;  // must be cleared for a new write
      ctl_snap = ctl_wpart = ctl_write_a = ctl_write_b = std::vector<uint16_t>(3, 7);  // left from a last write
      gate(reg, raw);
      std::cout << ctl_pending_reg << ' ' << ctl_pending_val << ' ' << ctl_busy << ' ' << ctl_committed << ' '
                << ctl_snap.size() + ctl_wpart.size() + ctl_write_a.size() + ctl_write_b.size() << '\n';
    } else {
      int reg, val, base, allow, flame, burner, known, busy, committed, n;
      uint32_t now, last;
      in >> reg >> val >> base >> allow >> now >> last >> flame >> burner >> known >> busy >> committed >> n;
      std::vector<uint16_t> v(n);
      for (auto &x : v) in >> x;
      ctl_pending_reg = reg;
      ctl_pending_val = val;
      ctl_snap = v;
      ctl_snap_base = base;
      ctl_allow_writes.state = allow;
      now_ms = now;
      ctl_last_block_ms = last;
      flame_present.state = flame;
      burner_request.state = burner;
      flame_present.known = burner_request.known = known;
      ctl_busy = busy;
      ctl_committed = committed;
      commit();
      std::cout << ctl_go << ' ' << ctl_busy << ' ' << ctl_committed << ' ' << ctl_verify_reg << ' ' << ctl_verify_val << '\n';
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
    """r1152-r1289 (138 registers) like a WHB399N's, with a valid CRC in r1284."""
    crc = over.pop("crc", None)
    regs = {
        1163: temp(25), 1164: temp(180), 1165: temp(70), 1166: temp(70), 1167: temp(70),
        1181: temp(150), 1187: temp(60), 1188: temp(140), 1189: temp(60), 1190: 0x8000 | 14215,  # 189.88 F
        1252: 0, 1262: 20 * 25, 1286: temp(125), 1287: temp(110), 1288: temp(76), 1289: temp(120),
        1152: 0x1804, 1153: 900,
    }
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


def encode(reg, x):
    """A setting's value as the register holds it."""
    if reg in (1252, 1262):
        return round(x * 25)
    if reg == 1608:
        return round(x * 100)
    if reg == 1700:
        return x
    return temp(x)


T = 600000  # the block-write limit, ms
LATER = 10 * T  # long after boot and any block write

GATES = [
    # (reg, raw, allow, fw_ok, last_block_ms, now_ms), write?, log fragment
    ((1270, 1, 1, 1, 0, LATER), False, "not on the whitelist"),
    ((1288, temp(150), 1, 1, 0, LATER), False, "not on the whitelist"),
    ((1288, temp(77), 0, 1, 0, LATER), False, "Allow Writes is off"),
    ((1288, temp(77), 1, 0, 0, LATER), False, "firmware"),
    ((1288, temp(77), 1, 1, 0, 1000), True, "reading it again"),  # plain: no limit, even right after boot
    ((1262, 525, 1, 1, 0, T - 1000), False, "try again in 1 s"),  # boot counts as a block write
    ((1262, 525, 1, 1, 0, T), True, "reading it again"),
    ((1608, 100, 1, 1, 5 * T, 5 * T + 300000), False, "try again in 300 s"),
    ((1608, 100, 1, 1, 0, LATER), True, "reading it again"),
    ((1700, 1, 1, 1, 0, 1000), True, "reading it again"),
    ((1700, 2, 1, 1, 0, LATER), False, "not on the whitelist"),
]
# Both ends of every range, and one step past each.
for _r, (_lo, _hi) in RANGES.items():
    _step = 0.01 if _r == 1608 else 1
    for _x, _ok in ((_lo, True), (_hi, True), (_lo - _step, False), (_hi + _step, False)):
        if _r == 1700 and not 0 <= _x <= 1:
            _x = 2 if _x > 1 else -1
        GATES.append(((_r, encode(_r, _x), 1, 1, 0, LATER), _ok, "reading it again" if _ok else "not on the whitelist"))


def C(name, reg, val, base, block, go, frag, allow=1, now=LATER, last=0, flame=0, burner=0, known=1, busy=1, committed=0):
    return dict(name=name, reg=reg, val=val, base=base, block=block, go=go, frag=frag, allow=allow, now=now,
                last=last, flame=flame, burner=burner, known=known, busy=busy, committed=committed)


def commit_cases():
    M = main_block()
    return [
        C("wrong size", 1288, temp(77), 1152, M[:100], False, "read before writing failed"),
        C("bad CRC", 1262, 525, 1152, main_block(crc=1), False, "CRC doesn't check out"),
        C("no flag bit", 1288, temp(77), 1152, main_block(r1288=9468 + 76 * 25), False, "not something it can hold"),
        C("reads 250 F", 1287, temp(111), 1152, main_block(r1287=temp(250)), False, "not something it can hold"),
        C("delta too big", 1262, 525, 1152, main_block(r1262=61 * 25), False, "not something it can hold"),
        C("no-op", 1288, temp(76), 1152, M, False, "already holds"),
        C("tank over TANK MAX", 1286, temp(130), 1152, main_block(r1188=temp(120)), False, "above the boiler's TANK MAX"),
        C("tank at TANK MAX", 1286, temp(120), 1152, main_block(r1188=temp(120)), True, "one function 06"),
        C("TANK MAX implausible", 1286, temp(120), 1152, main_block(r1188=temp(90)), False, "not plausible"),
        C("SH under SH min", 1288, temp(75), 1152, main_block(r1189=temp(80)), False, "SH setpoint limits"),
        C("SH over SH max", 1287, temp(135), 1152, main_block(r1190=temp(130)), False, "SH setpoint limits"),
        C("curve setpoint over SH max", 1164, temp(175), 1152, main_block(r1190=temp(170)), False, "SH setpoint limits"),
        C("SH max 179.88 rounds to 180", 1164, temp(180), 1152, main_block(r1164=temp(170), r1190=0x8000 | (9468 + 4497)), True, "writing r1152"),
        C("SH limits upside down", 1288, temp(77), 1152, main_block(r1189=temp(150), r1190=temp(100)), False, "SH setpoint limits"),
        C("SH min equal to SH max", 1288, temp(77), 1152, main_block(r1189=temp(77), r1190=temp(77)), False, "SH setpoint limits"),
        C("outdoor low not below high", 1163, temp(60), 1152, main_block(r1165=temp(60)), False, "out of order"),
        C("setpoint at low under at high", 1166, temp(140), 1152, main_block(r1164=temp(130)), False, "out of order"),
        C("shutdown not above outdoor low", 1167, temp(40), 1152, main_block(r1163=temp(40)), False, "out of order"),
        C("shutdown equal to outdoor high", 1167, temp(71), 1152, main_block(r1165=temp(71)), True, "writing r1152"),
        C("first half", 1167, temp(71), 1152, M, True, "writing r1152"),
        C("second half", 1262, 525, 1152, M, True, "writing r1152"),
        C("plain", 1288, temp(77), 1152, M, True, "one function 06"),
        C("pump", 1608, 100, 1600, pump_block(), True, "one function 16"),
        C("pump bad CRC", 1608, 100, 1600, pump_block(crc=5), False, "CRC doesn't check out"),
        C("pump volts too high", 1608, 100, 1600, pump_block(r1608=1001), False, "not something it can hold"),
        C("vacation on", 1700, 1, 1700, [0], True, "one function 06"),
        C("vacation no-op", 1700, 1, 1700, [1], False, "already holds"),
        C("vacation odd value", 1700, 1, 1700, [5], False, "not something it can hold"),
        # Conditions that can change between the whitelist check and the fresh read.
        C("Allow Writes turned off meanwhile", 1288, temp(77), 1152, M, False, "Allow Writes was turned off", allow=0),
        C("block write too soon", 1262, 525, 1152, M, False, "one block write per 10 min", last=LATER - 1000),
        C("plain write right after a block write", 1288, temp(77), 1152, M, True, "one function 06", last=LATER - 1000),
        C("block write with the flame on", 1262, 525, 1152, M, False, "burner is on", flame=1),
        C("block write with the burner wanted", 1608, 100, 1600, pump_block(), False, "burner is on", burner=1),
        C("block write, burner not read yet", 1262, 525, 1152, M, False, "burner is on", known=0),
        C("plain write with the flame on", 1287, temp(111), 1152, M, True, "one function 06", flame=1, burner=1),
        C("vacation with the flame on", 1700, 1, 1700, [0], True, "one function 06", flame=1),
        # Only once per write, and never for a write that was dropped.
        C("second commit for one write", 1262, 525, 1152, M, False, "", committed=1),
        C("write already dropped", 1262, 525, 1152, M, False, "", busy=0),
        C("nothing pending", 0, 0, 1152, M, False, ""),
    ]


def run_cases(exe):
    """Every case; returns the failures."""
    cases = commit_cases()
    text = "".join(f"gate {' '.join(map(str, a))}\n" for a, _, _ in GATES)
    for c in cases:
        b = c["block"]
        text += (f"commit {c['reg']} {c['val']} {c['base']} {c['allow']} {c['now']} {c['last']} {c['flame']} "
                 f"{c['burner']} {c['known']} {c['busy']} {c['committed']} {len(b)} {' '.join(map(str, b))}\n")
    out = subprocess.run([str(exe)], input=text, capture_output=True, text=True, check=True).stdout.splitlines()
    errors = []
    for i, (args, want, frag) in enumerate(GATES):
        pend, val, busy, committed, left = map(int, out[2 * i].split())
        log = out[2 * i + 1]
        if ((pend == args[0]) != want or frag not in log or (want and val != args[1])
                or busy != int(want) or committed or left):
            errors.append(f"gate {args}: pending r{pend}={val} busy={busy}, log '{log}' (want {'write' if want else 'refuse'}, '{frag}')")
    o = 2 * len(GATES)
    for i, c in enumerate(cases):
        go, busy, committed, vreg, vval = map(int, out[o + 4 * i].split())
        if (vreg, vval) != ((c["reg"], c["val"]) if go else (0, 0)):
            errors.append(f"{c['name']}: will check r{vreg}={vval} after the write")
        a = [int(x) for x in out[o + 4 * i + 1].split()][1:]
        b = [int(x) for x in out[o + 4 * i + 2].split()][1:]
        log = out[o + 4 * i + 3]
        name, reg, val, base, blk = c["name"], c["reg"], c["val"], c["base"], c["block"]
        if bool(go) != c["go"] or (c["frag"] and c["frag"] not in log) or (not c["frag"] and log):
            errors.append(f"{name}: go={go}, log '{log}' (want go={c['go']}, '{c['frag']}')")
            continue
        # A write that goes out stays busy until its reply; a refusal ends it; the silent cases touch nothing.
        want_busy = c["busy"] if not c["frag"] else int(c["go"])
        if busy != want_busy:
            errors.append(f"{name}: busy={busy}, want {want_busy}")
        if c["frag"] and not committed:
            errors.append(f"{name}: not marked as handled")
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
    return errors


def build_and_run(text, tmp, tag):
    cfg = yaml.load(text, Loader=Loader)
    src = Path(tmp) / f"writes_{tag}.cpp"
    exe = Path(tmp) / (f"writes_{tag}.exe" if os.name == "nt" else f"writes_{tag}")
    src.write_text(program(cfg), encoding="utf-8")
    r = subprocess.run(compiler() + ["-std=c++17", "-O1", "-Wall", "-o", str(exe), str(src)], capture_output=True, text=True)
    if r.returncode:
        return None, r.stdout + r.stderr
    return run_cases(exe), ""


def check_numbers(cfg):
    """The Home Assistant numbers offer exactly RANGES, and each calls controls_write for its own register."""
    errors, seen = [], set()
    for n in cfg.get("number", []):
        call = n["set_action"][0]["script.execute"]
        reg = call["reg"]
        seen.add(reg)
        lo, hi = RANGES.get(reg, (None, None))
        if (n.get("min_value"), n.get("max_value")) != (lo, hi):
            errors.append(f"{n['name']}: offers {n.get('min_value')}..{n.get('max_value')}, RANGES says {lo}..{hi}")
    if missing := set(RANGES) - seen - {1700}:
        errors.append(f"no number for {sorted(missing)}")
    return errors


def main():
    text = WRITES.read_text(encoding="utf-8")
    num_errors = check_numbers(yaml.load(text, Loader=Loader))
    for e in num_errors:
        print("FAIL:", e)
    if num_errors:
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        errors, msg = build_and_run(text, tmp, "real")
        if errors is None:
            print(msg)
            sys.exit("the lambdas from writes.yaml didn't compile in the test program")
        for e in errors:
            print("FAIL:", e)
        print(f"{len(GATES)} gate cases, {len(commit_cases())} commit cases, {len(errors)} failures")
        if errors or "--quick" in sys.argv:
            return 1 if errors else 0
        missed = 0
        for i, (old, new) in enumerate(MUTATIONS):
            if old not in text:
                print(f"MUTATION {i + 1}: text not found in writes.yaml, update MUTATIONS: {old!r}")
                missed += 1
                continue
            errs, msg = build_and_run(text.replace(old, new, 1), tmp, f"m{i}")
            if errs is None:
                print(f"MUTATION {i + 1}: didn't compile: {msg[:300]}")
                missed += 1
            elif not errs:
                print(f"MUTATION {i + 1}: NOT caught: {old!r} -> {new!r}")
                missed += 1
        print(f"{len(MUTATIONS) - missed} of {len(MUTATIONS)} broken versions caught")
        return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
