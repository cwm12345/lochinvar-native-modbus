// Package modbustest provides a fake boiler for tests: a serial port that answers function 03 reads
// from a register map and records every frame written to it.
package modbustest

import (
	"encoding/binary"
	"errors"
	"sync"
	"time"

	"github.com/KB1RMA/lochinvar-native-modbus/mqtt/internal/modbus"
)

// ErrIO is what the fake returns while Fail is set, like an unplugged adapter.
var ErrIO = errors.New("input/output error")

// Boiler is a fake serial port. Set its fields to change how it answers; it is safe for concurrent use.
type Boiler struct {
	mu        sync.Mutex
	registers map[uint16]uint16
	written   [][]byte
	pending   []byte
	opened    []string
	silent    bool
	exception byte
	excAt     map[uint16]byte
	fail      bool
	corrupt   bool
}

// NewBoiler answers from a copy of registers; unset addresses read 0.
func NewBoiler(registers map[uint16]uint16) *Boiler {
	regs := make(map[uint16]uint16, len(registers))
	for k, v := range registers {
		regs[k] = v
	}
	return &Boiler{registers: regs}
}

// Set changes one register.
func (b *Boiler) Set(address, value uint16) {
	b.mu.Lock()
	defer b.mu.Unlock()
	b.registers[address] = value
}

// Get reads one register.
func (b *Boiler) Get(address uint16) uint16 {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.registers[address]
}

// SetSilent stops (or restarts) all replies, like the link at ignition.
func (b *Boiler) SetSilent(v bool) { b.mu.Lock(); b.silent = v; b.mu.Unlock() }

// SetException makes every reply a Modbus exception with this code; 0 turns it off.
func (b *Boiler) SetException(code byte) { b.mu.Lock(); b.exception = code; b.mu.Unlock() }

// SetExceptionAt makes reads that start at address answer with this exception code; 0 turns it off.
func (b *Boiler) SetExceptionAt(address uint16, code byte) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.excAt == nil {
		b.excAt = map[uint16]byte{}
	}
	b.excAt[address] = code
}

// SetFail makes opening, reading and writing fail, like an unplugged adapter.
func (b *Boiler) SetFail(v bool) { b.mu.Lock(); b.fail = v; b.mu.Unlock() }

// SetCorrupt flips bits in each reply's CRC.
func (b *Boiler) SetCorrupt(v bool) { b.mu.Lock(); b.corrupt = v; b.mu.Unlock() }

// Written returns a copy of every frame written so far.
func (b *Boiler) Written() [][]byte {
	b.mu.Lock()
	defer b.mu.Unlock()
	out := make([][]byte, len(b.written))
	copy(out, b.written)
	return out
}

// Opened returns how many times the port was opened.
func (b *Boiler) Opened() int {
	b.mu.Lock()
	defer b.mu.Unlock()
	return len(b.opened)
}

// Open is a modbus.Opener that hands out this boiler.
func (b *Boiler) Open(path string) (modbus.Port, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.fail {
		return nil, ErrIO
	}
	b.opened = append(b.opened, path)
	return b, nil
}

// Link returns a link to this boiler with a short reply timeout.
func (b *Boiler) Link() *modbus.Link {
	return modbus.NewLink("/dev/fake", 1, modbus.WithOpener(b.Open), modbus.WithTimeout(time.Millisecond))
}

// ResetInputBuffer drops any unread reply.
func (b *Boiler) ResetInputBuffer() error {
	b.mu.Lock()
	defer b.mu.Unlock()
	b.pending = nil
	return nil
}

// Write records the frame and prepares the reply.
func (b *Boiler) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.fail {
		return 0, ErrIO
	}
	b.written = append(b.written, append([]byte(nil), p...))
	if b.silent || len(p) < 6 {
		return len(p), nil
	}
	slave, fn := p[0], p[1]
	address, count := binary.BigEndian.Uint16(p[2:]), binary.BigEndian.Uint16(p[4:])
	exc := b.exception
	if exc == 0 {
		exc = b.excAt[address]
	}
	var reply []byte
	if exc != 0 {
		reply = []byte{slave, fn | 0x80, exc}
	} else {
		reply = make([]byte, 3, 3+2*int(count)+2)
		reply[0], reply[1], reply[2] = slave, fn, byte(2*count) //nolint:gosec // count <= 50
		for i := range count {
			reply = binary.BigEndian.AppendUint16(reply, b.registers[address+i])
		}
	}
	crc := modbus.CRC16(reply)
	if b.corrupt {
		crc[1] ^= 0xFF
	}
	reply = append(reply, crc[:]...)
	b.pending = reply
	return len(p), nil
}

// Read returns pending reply bytes, or none (a timeout).
func (b *Boiler) Read(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.fail {
		return 0, ErrIO
	}
	n := copy(p, b.pending)
	b.pending = b.pending[n:]
	return n, nil
}

// Close is a no-op.
func (b *Boiler) Close() error { return nil }

// RawTemp is the register value for a temperature in °F (the inverse of decode.TempF).
func RawTemp(f float64) uint16 {
	return uint16(f*25 + 9468 + 0.5)
}

// Running is a boiler running at 40 %, in the shape registers/controller.yaml describes.
func Running() map[uint16]uint16 {
	return map[uint16]uint16{
		62: RawTemp(150.0), 73: RawTemp(130.0), 63: RawTemp(135.5), 75: RawTemp(41.3),
		64: RawTemp(150.6), 65: RawTemp(134.8), 142: 0x8000 | RawTemp(172.1), 146: 0x8000 | RawTemp(172.1),
		66: 2100, 110: 3600, 80: 4000, 132: 10000, 84: 9, 118: 1, 137: 0, 138: 4, 139: 16, 140: 96,
		1286: RawTemp(140), 1287: RawTemp(180), 1288: RawTemp(125), 1289: RawTemp(125),
		1291: RawTemp(200), 1292: RawTemp(210),
		1161: 18000, 1162: 18010, 1163: RawTemp(35), 1164: RawTemp(180), 1165: RawTemp(70), 1166: RawTemp(130),
		1167: RawTemp(100), 1168: 250, 1175: RawTemp(25), 1176: RawTemp(170), 1177: RawTemp(72), 1178: RawTemp(65),
		1179: RawTemp(75), 1180: 300, 1181: RawTemp(175), 1183: 150,
		1152: 1024, 1157: 600, 1159: 8100, 1184: 275, 1185: 550, 1191: 250, 1192: 500, 1193: 275,
		1194: 525, 1195: 300, 1196: 550, 1256: 600, 1257: 700, 1258: 300, 1272: 150, 1273: 160,
		1274: 170, 1275: 180, 1276: 190, 1277: 300, 1278: 150, 1279: 300, 1280: 450, 1281: 600,
		1282: 800, 1283: 870,
		1302: 0, 1303: 40000, 1304: 0, 1305: 5109, 1306: 0, 1307: 5000, 1308: 0, 1309: 3828, 1310: 0, 1311: 2055,
		1312: 0, 1313: 4500, 1314: 0, 1315: 150, 1316: 0, 1317: 2400,
		1153: 900, 1154: 13, 1155: 8760, 1156: 5000, 1158: 6000, 1160: 125, 1197: 25, 1221: 50, 1252: 75,
		1253: RawTemp(45), 1254: RawTemp(37), 1255: 125, 1262: 500, 1602: 250, 1603: 125, 1604: 1000,
		1607: 1000, 1608: 90, 1700: 1,
	}
}
