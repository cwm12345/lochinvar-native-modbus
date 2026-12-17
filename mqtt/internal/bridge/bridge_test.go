package bridge_test

import (
	"encoding/json"
	"fmt"
	"slices"
	"testing"
	"time"

	"github.com/KB1RMA/lochinvar-native-modbus/mqtt/internal/bridge"
	"github.com/KB1RMA/lochinvar-native-modbus/mqtt/internal/discovery"
	"github.com/KB1RMA/lochinvar-native-modbus/mqtt/internal/modbustest"
)

type message struct {
	topic, payload string
	retain         bool
}

type recorder struct {
	messages []message
	last     map[string]string
}

func (r *recorder) Publish(topic, payload string, retain bool) {
	r.messages = append(r.messages, message{topic, payload, retain})
	r.last[topic] = payload
}

func (r *recorder) state(key string) string { return r.last["lochinvar/sensor/"+key+"/state"] }

func (r *recorder) binary(key string) string { return r.last["lochinvar/binary_sensor/"+key+"/state"] }

func (r *recorder) status() string { return r.last["lochinvar/text_sensor/boiler_status/state"] }

func (r *recorder) settingsRead() string {
	return r.last["lochinvar/text_sensor/settings_last_read/state"]
}

var t0 = time.Date(2026, 10, 24, 20, 0, 0, 0, time.UTC)

func at(seconds float64) time.Time { return t0.Add(time.Duration(seconds * float64(time.Second))) }

type fixture struct {
	bridge *bridge.Bridge
	boiler *modbustest.Boiler
	out    *recorder
}

func newFixture(t *testing.T) fixture {
	t.Helper()
	return newFixtureWith(t, bridge.Options{})
}

func newFixtureWith(t *testing.T, opt bridge.Options) fixture {
	t.Helper()
	boiler := modbustest.NewBoiler(modbustest.Running())
	out := &recorder{last: map[string]string{}}
	b := bridge.New(boiler.Link(), out, discovery.DefaultTopics(), "Lochinvar Boiler", opt)
	return fixture{b, boiler, out}
}

func expect(t *testing.T, name, got, want string) {
	t.Helper()
	if got != want {
		t.Errorf("%s = %q, want %q", name, got, want)
	}
}

func TestFirstPollPublishesEverything(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	if wait := f.bridge.Step(at(0)); wait != 5*time.Second {
		t.Errorf("next step in %v, want 5s", wait)
	}
	o := f.out
	expect(t, "link", o.last["lochinvar/link"], "online")
	expect(t, "outlet", o.state("outlet_temp"), "150.0")
	expect(t, "inlet", o.state("inlet_temp"), "130.0")
	expect(t, "settings last read", o.settingsRead(), "2026-10-24T20:00:00Z")
	expect(t, "delta T", o.state("delta_t"), "20.0")
	expect(t, "outlet sensor diff", o.state("outlet_sensor_diff"), "0.6")
	expect(t, "flue sensor diff", o.state("flue_sensor_diff"), "0.7")
	expect(t, "target", o.state("target_temp"), "172.1")
	expect(t, "SH1 reset target", o.state("sh1_reset_target"), "172.1")
	expect(t, "flame", o.state("flame_signal"), "2.1")
	expect(t, "firing rate", o.state("firing_rate"), "40.0")
	expect(t, "pump", o.state("boiler_pump_output"), "100")
	expect(t, "status code", o.state("status_code"), "9")
	expect(t, "heat demand", o.binary("heat_demand"), "ON")
	expect(t, "burner request", o.binary("burner_request"), "ON")
	expect(t, "anti-cycle", o.binary("anti_cycle"), "OFF")
	expect(t, "flame present", o.binary("flame_present"), "ON")
	expect(t, "boiler status", o.status(), "Running")
	expect(t, "SH1", o.state("setpoint_sh1"), "180")
	expect(t, "SH1 outdoor low", o.state("sh1_outdoor_low"), "35")
	expect(t, "SH1 setpoint at outdoor high", o.state("sh1_setpoint_outdoor_high"), "130")
	expect(t, "SH1 shutdown diff", o.state("sh1_outdoor_shutdown_diff"), "10")
	expect(t, "tank setpoint diff", o.state("tank_setpoint_diff"), "6")
	expect(t, "SH1 setpoint at outdoor low", o.state("sh1_setpoint_outdoor_low"), "180")
	expect(t, "SH1 outdoor high", o.state("sh1_outdoor_high"), "70")
	expect(t, "SH1 outdoor shutdown", o.state("sh1_outdoor_shutdown"), "100")
	expect(t, "SH3 outdoor low", o.state("sh3_outdoor_low"), "25")
	expect(t, "SH3 setpoint at outdoor low", o.state("sh3_setpoint_outdoor_low"), "170")
	expect(t, "SH3 outdoor high", o.state("sh3_outdoor_high"), "72")
	expect(t, "SH3 setpoint at outdoor high", o.state("sh3_setpoint_outdoor_high"), "65")
	expect(t, "SH3 outdoor shutdown", o.state("sh3_outdoor_shutdown"), "75")
	expect(t, "SH3 shutdown diff", o.state("sh3_outdoor_shutdown_diff"), "12")
	expect(t, "DHW boiler setpoint", o.state("dhw_boiler_setpoint"), "175")
	expect(t, "SH to DHW switch time", o.state("sh_dhw_switch_time"), "1800")
	expect(t, "DHW to SH switch time", o.state("dhw_sh_switch_time"), "1801")
	expect(t, "anti-cycle time", o.state("anti_cycle_time"), "60")
	expect(t, "DHW max fan", o.state("dhw_max_fan_speed"), "8100")
	expect(t, "DHW boiler offset", o.state("dhw_boiler_offset"), "11")
	expect(t, "DHW boiler diff", o.state("dhw_boiler_diff"), "22")
	expect(t, "SH1 offset", o.state("sh1_offset"), "10")
	expect(t, "SH1 diff", o.state("sh1_diff"), "20")
	expect(t, "SH2 offset", o.state("sh2_offset"), "11")
	expect(t, "SH2 diff", o.state("sh2_diff"), "21")
	expect(t, "SH3 offset", o.state("sh3_offset"), "12")
	expect(t, "SH3 diff", o.state("sh3_diff"), "22")
	expect(t, "boiler pump delay", o.state("boiler_pump_delay"), "60")
	expect(t, "DHW pump delay", o.state("dhw_pump_delay"), "70")
	expect(t, "system pump delay", o.state("system_pump_delay"), "30")
	expect(t, "ramp step 1 time", o.state("ramp_delay_step_1_time"), "15")
	expect(t, "ramp step 2 time", o.state("ramp_delay_step_2_time"), "16")
	expect(t, "ramp step 3 time", o.state("ramp_delay_step_3_time"), "17")
	expect(t, "ramp step 4 time", o.state("ramp_delay_step_4_time"), "18")
	expect(t, "ramp step 5 time", o.state("ramp_delay_step_5_time"), "19")
	expect(t, "ramp step 6 time", o.state("ramp_delay_step_6_time"), "30")
	expect(t, "ramp step 1 limit", o.state("ramp_delay_step_1_limit"), "15")
	expect(t, "ramp step 2 limit", o.state("ramp_delay_step_2_limit"), "30")
	expect(t, "ramp step 3 limit", o.state("ramp_delay_step_3_limit"), "45")
	expect(t, "ramp step 4 limit", o.state("ramp_delay_step_4_limit"), "60")
	expect(t, "ramp step 5 limit", o.state("ramp_delay_step_5_limit"), "80")
	expect(t, "ramp step 6 limit", o.state("ramp_delay_step_6_limit"), "87")
	expect(t, "ramp delay enabled", o.last["lochinvar/binary_sensor/ramp_delay_enabled/state"], "ON")
	expect(t, "BMS power mode", o.binary("bms_power_mode"), "OFF")
	expect(t, "BAS timeout", o.state("bas_timeout"), "90")
	expect(t, "service months", o.state("service_reminder_months"), "13")
	expect(t, "service hours", o.state("service_reminder_hours"), "8760")
	expect(t, "service cycles", o.state("service_reminder_cycles"), "50000")
	expect(t, "service mode delay", o.state("service_mode_delay"), "600")
	expect(t, "anti-cycle diff", o.state("anti_cycle_diff"), "5")
	expect(t, "outdoor 1 shift", o.state("outdoor_1_shift"), "1")
	expect(t, "SH night setback", o.state("sh_night_setback_offset"), "2")
	expect(t, "boost", o.state("boost_temperature"), "3")
	expect(t, "freeze pump on", o.state("freeze_pump_on"), "45")
	expect(t, "freeze burner on", o.state("freeze_burner_on"), "37")
	expect(t, "freeze burner diff", o.state("freeze_burner_diff"), "5")
	expect(t, "boiler pump delta T", o.state("boiler_pump_delta_t"), "20")
	expect(t, "DHW circ pump offset", o.state("dhw_circ_pump_offset"), "10")
	expect(t, "DHW circ pump diff", o.state("dhw_circ_pump_diff"), "5")
	expect(t, "mod factor", o.state("mod_factor"), "100")
	expect(t, "pump max volts", o.state("boiler_pump_max_volts"), "10.00")
	expect(t, "pump standby volts", o.state("boiler_pump_standby_volts"), "0.90")
	expect(t, "vacation mode", o.binary("vacation_mode"), "ON")
	expect(t, "DHW run time", o.state("dhw_run_time"), "150")
	expect(t, "DHW cycles", o.state("dhw_cycles"), "2400")
	expect(t, "attempts", o.state("ignition_attempts"), "5109")
	expect(t, "SH run time", o.state("sh_run_time"), "3828")
	expect(t, "SH run time low fire", o.state("sh_run_time_low_fire"), "2055")
	expect(t, "failed", o.state("failed_ignitions"), "109")
	expect(t, "reconnects", o.state("link_reconnects"), "0")
	for _, m := range o.messages {
		if !m.retain {
			t.Errorf("%s not retained", m.topic)
		}
	}
}

func TestPublishesOnlyChanges(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	n := len(f.out.messages)
	f.bridge.Step(at(5))
	if len(f.out.messages) != n {
		t.Fatalf("unchanged poll published %v", f.out.messages[n:])
	}
	f.boiler.Set(62, f.boiler.Get(62)+25) // +1 °F
	f.bridge.Step(at(10))
	want := []message{
		{"lochinvar/sensor/outlet_temp/state", "151.0", true},
		{"lochinvar/sensor/outlet_sensor_diff/state", "0.4", true},
		{"lochinvar/sensor/delta_t/state", "21.0", true},
	}
	if got := f.out.messages[n:]; !slices.Equal(got, want) {
		t.Fatalf("published %v, want %v", got, want)
	}
}

func slowReads(b *modbustest.Boiler) int {
	n := 0
	for _, w := range b.Written() {
		if w[2] == 0x04 && w[3] == 0xE8 { // 1256
			n++
		}
	}
	return n
}

func TestNoDemandClearsTargets(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.boiler.Set(84, 4)
	f.boiler.Set(118, 0)
	f.boiler.Set(146, 43036) // 32.0 °F: no active set point
	f.bridge.Step(at(0))
	expect(t, "target", f.out.state("target_temp"), "None")
	expect(t, "SH1 reset target", f.out.state("sh1_reset_target"), "None")
	f.boiler.Set(118, 1)
	f.boiler.Set(146, f.boiler.Get(142))
	f.bridge.Step(at(5))
	expect(t, "target", f.out.state("target_temp"), "172.1")
	expect(t, "SH1 reset target", f.out.state("sh1_reset_target"), "172.1")
}

func TestSensorDiffNeedsBothSensors(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.boiler.Set(65, 0x8000)
	f.bridge.Step(at(0))
	expect(t, "outlet sensor diff", f.out.state("outlet_sensor_diff"), "0.6")
	expect(t, "flue sensor diff", f.out.state("flue_sensor_diff"), "None")
}

func TestSlowGroupEveryFiveMinutes(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	for s := 5; s < 300; s += 5 {
		f.bridge.Step(at(float64(s)))
	}
	if n := slowReads(f.boiler); n != 1 {
		t.Fatalf("%d slow reads in the first 5 min, want 1", n)
	}
	f.bridge.Step(at(300))
	if n := slowReads(f.boiler); n != 2 {
		t.Fatalf("%d slow reads after 5 min, want 2", n)
	}
}

func TestLinkLossClearsReadings(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	f.boiler.SetSilent(true)
	if wait := f.bridge.Step(at(5)); wait != 30*time.Second {
		t.Errorf("backoff %v, want 30s (6 updates, like the ESP)", wait)
	}
	o := f.out
	expect(t, "link", o.last["lochinvar/link"], "offline")
	expect(t, "status", o.status(), "Link lost")
	expect(t, "outlet", o.state("outlet_temp"), "None")
	expect(t, "delta T", o.state("delta_t"), "None")
	expect(t, "outlet sensor diff", o.state("outlet_sensor_diff"), "None")
	expect(t, "target", o.state("target_temp"), "None")
	expect(t, "SH1 reset target", o.state("sh1_reset_target"), "None")
	expect(t, "heat demand", o.binary("heat_demand"), "None")
	expect(t, "flame present", o.binary("flame_present"), "None")
	expect(t, "SH1 keeps its value", o.state("setpoint_sh1"), "180")
	expect(t, "failed keeps its value", o.state("failed_ignitions"), "109")

	f.boiler.SetSilent(false)
	f.bridge.Step(at(35))
	expect(t, "link", o.last["lochinvar/link"], "online")
	expect(t, "outlet", o.state("outlet_temp"), "150.0")
	expect(t, "status", o.status(), "Running")
}

func TestReopenAfterThreeMinutesWithBackoff(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	f.boiler.SetSilent(true)
	f.bridge.Step(at(5)) // down since 5
	for s := 35.0; s < 185; s += 30 {
		f.bridge.Step(at(s))
		if n := f.boiler.Opened(); n != 1 {
			t.Fatalf("reopened after %v s, want 180 s", s-5)
		}
	}
	f.bridge.Step(at(185)) // 180 s down: close, reopen 2 s later
	f.bridge.Step(at(187))
	if n := f.boiler.Opened(); n != 2 {
		t.Fatalf("opened %d times, want 2", n)
	}
	expect(t, "reconnects", f.out.state("link_reconnects"), "1")
	if w := f.bridge.ReopenWait(); w != 6*time.Minute {
		t.Errorf("next reopen wait %v, want 6m", w)
	}
	f.bridge.Step(at(487))
	if n := f.boiler.Opened(); n != 2 {
		t.Fatalf("reopened again after 5 min, want 6 min")
	}
	f.boiler.SetSilent(false)
	f.bridge.Step(at(517))
	if w := f.bridge.ReopenWait(); w != 3*time.Minute {
		t.Errorf("reopen wait %v after the boiler answered, want 3m", w)
	}
}

func TestReopenWaitCapped(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	f.boiler.SetSilent(true)
	for s := 5.0; s < 6*3600; s += 30 {
		f.bridge.Step(at(s))
	}
	if w := f.bridge.ReopenWait(); w != 30*time.Minute {
		t.Errorf("reopen wait %v, want capped at 30m", w)
	}
}

func TestNoReopenBeforeFirstAnswer(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.boiler.SetSilent(true)
	for s := 0.0; s < 3600; s += 30 {
		f.bridge.Step(at(s))
	}
	if n := f.boiler.Opened(); n != 1 {
		t.Fatalf("opened %d times, want 1", n)
	}
	expect(t, "status", f.out.status(), "Link lost")
}

func TestExceptionKeepsLinkUpWithoutReopen(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	f.boiler.SetException(6)
	if wait := f.bridge.Step(at(5)); wait != 30*time.Second {
		t.Errorf("backoff %v, want 30s", wait)
	}
	o := f.out
	expect(t, "link", o.last["lochinvar/link"], "online")
	expect(t, "status", o.status(), "Unavailable")
	expect(t, "outlet", o.state("outlet_temp"), "None")
	expect(t, "SH1 keeps its value", o.state("setpoint_sh1"), "180")
	for s := 35.0; s < 3600; s += 30 {
		f.bridge.Step(at(s))
	}
	if n := f.boiler.Opened(); n != 1 {
		t.Fatalf("opened %d times, want 1: an exception is an answer, not a dead link", n)
	}
	f.boiler.SetException(0)
	f.bridge.Step(at(3605)) // polls back off to every 30 s, like a silent link
	expect(t, "outlet", o.state("outlet_temp"), "150.0")
	expect(t, "status", o.status(), "Running")
}

func TestSlowBlockExceptionClearsOnlyThatBlock(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.boiler.SetExceptionAt(bridge.SlowBlocks[0].Start, 2)
	f.bridge.Step(at(0))
	o := f.out
	expect(t, "link", o.last["lochinvar/link"], "online")
	expect(t, "status", o.status(), "Running")
	expect(t, "SH1 outdoor low", o.state("sh1_outdoor_low"), "None")
	expect(t, "switch time", o.state("sh_dhw_switch_time"), "None")
	expect(t, "SH1 still read", o.state("setpoint_sh1"), "180")
	expect(t, "counters still read", o.state("ignition_attempts"), "5109")
	expect(t, "failed", o.state("failed_ignitions"), "109")
	expect(t, "settings not read", o.settingsRead(), "")

	f.boiler.SetExceptionAt(bridge.SlowBlocks[0].Start, 0)
	for s := 5; s <= 300; s += 5 { // a partly failed slow poll waits the full interval
		f.bridge.Step(at(float64(s)))
	}
	expect(t, "SH1 outdoor low back", o.state("sh1_outdoor_low"), "35")
	expect(t, "settings read again", o.settingsRead(), "2026-10-24T20:05:00Z")
	if n := slowReads(f.boiler); n != 2 {
		t.Fatalf("%d slow reads in 5 min, want 2", n)
	}
}

func TestPortErrorRetriesEveryTenSeconds(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	f.boiler.SetFail(true)
	for _, step := range []struct {
		at   float64
		want time.Duration
	}{
		{5, 10 * time.Second},  // read fails
		{10, 5 * time.Second},  // not yet
		{15, 10 * time.Second}, // open fails, try again later
	} {
		if got := f.bridge.Step(at(step.at)); got != step.want {
			t.Errorf("Step(%v) = %v, want %v", step.at, got, step.want)
		}
	}
	expect(t, "status", f.out.status(), "Link lost")
	f.boiler.SetFail(false)
	f.bridge.Step(at(25))
	expect(t, "link", f.out.last["lochinvar/link"], "online")
	expect(t, "reconnects", f.out.state("link_reconnects"), "0") // only silent-link reopens count
}

func TestNoReopenRightAfterUnplug(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	f.boiler.SetFail(true) // cable unplugged for 10 min
	for s := 5.0; s < 600; s += 10 {
		f.bridge.Step(at(s))
	}
	f.boiler.SetFail(false)
	f.boiler.SetSilent(true) // replugged, but the boiler doesn't answer yet
	f.bridge.Step(at(605))
	opened := f.boiler.Opened()
	for s := 635.0; s < 605+180; s += 30 {
		f.bridge.Step(at(s))
	}
	if n := f.boiler.Opened(); n != opened {
		t.Fatalf("port reopened %d times within 3 min of opening it", n-opened)
	}
	expect(t, "reconnects", f.out.state("link_reconnects"), "0")
	f.bridge.Step(at(605 + 180)) // silent 3 min since the open: now it reopens
	expect(t, "reconnects", f.out.state("link_reconnects"), "1")
}

func TestFailedIgnitionsRetriedSoonAfterAStartDuringIgnition(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.boiler.Set(84, 6) // prepurge
	f.bridge.Step(at(0))
	expect(t, "counters still published", f.out.state("ignitions"), "5000")
	expect(t, "failed held", f.out.state("failed_ignitions"), "")
	f.boiler.Set(84, 9)
	for s := 5.0; s <= 30; s += 5 {
		f.bridge.Step(at(s))
	}
	expect(t, "failed 30 s later", f.out.state("failed_ignitions"), "109")
}

func TestFailedIgnitionsSkipsReadsDuringIgnition(t *testing.T) {
	t.Parallel()
	// Slow reads every 10 s, so each step below reads the counters.
	f := newFixtureWith(t, bridge.Options{SlowInterval: 10 * time.Second})
	f.bridge.Step(at(0))
	expect(t, "failed", f.out.state("failed_ignitions"), "109")

	steps := []struct {
		at                  float64
		status              uint16
		attempts, successes uint16 // added to the counters before the step
		want                string
	}{
		{10, 6, 1, 0, "109"}, // prepurge: attempt counted first, held
		{20, 9, 0, 1, "109"}, // running 10 s after the ignition phase: held
		{30, 9, 0, 0, "109"}, // 20 s after: held
		{40, 9, 0, 0, "109"}, // 30 s after: clean, same value
		{50, 9, 1, 0, "110"}, // a real failure shows on the next clean read
	}
	for _, st := range steps {
		f.boiler.Set(84, st.status)
		f.boiler.Set(1305, f.boiler.Get(1305)+st.attempts)
		f.boiler.Set(1307, f.boiler.Get(1307)+st.successes)
		f.bridge.Step(at(st.at))
		expect(t, fmt.Sprintf("failed at %v s", st.at), f.out.state("failed_ignitions"), st.want)
	}
	expect(t, "attempts", f.out.state("ignition_attempts"), "5111")
}

func TestRepublishAll(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	f.out.messages = nil
	if err := f.bridge.RepublishAll(); err != nil {
		t.Fatal(err)
	}
	topics := make([]string, 0, len(f.out.messages))
	for _, m := range f.out.messages {
		topics = append(topics, m.topic)
	}
	if topics[0] != "lochinvar/status" || f.out.last["lochinvar/status"] != "online" {
		t.Errorf("first message %s=%s, want lochinvar/status=online", topics[0], f.out.last[topics[0]])
	}
	for _, want := range []string{
		"homeassistant/sensor/lochinvar/outlet_temp/config", "lochinvar/link",
		"lochinvar/sensor/outlet_temp/state",
	} {
		if !slices.Contains(topics, want) {
			t.Errorf("RepublishAll did not send %s", want)
		}
	}
	if stale := "homeassistant/text_sensor/lochinvar/boiler_status/config"; !slices.Contains(topics, stale) ||
		f.out.last[stale] != "" {
		t.Errorf("RepublishAll did not clear %s", stale)
	}
	var p discovery.Payload
	if err := json.Unmarshal([]byte(f.out.last["homeassistant/sensor/lochinvar/outlet_temp/config"]), &p); err != nil {
		t.Fatal(err)
	}
	expect(t, "discovery name", p.Name, "Outlet Temperature")
}

func TestShutdownMarksOffline(t *testing.T) {
	t.Parallel()
	f := newFixture(t)
	f.bridge.Step(at(0))
	f.bridge.Shutdown()
	expect(t, "status", f.out.last["lochinvar/status"], "offline")
}
