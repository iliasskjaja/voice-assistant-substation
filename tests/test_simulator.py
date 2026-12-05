import math

from poste_vocal.simulator import Fault, Substation, idmt_time


def test_idmt_curve_values():
    # IEC SI, TMS 1 : I/Is = 10 -> 2,97 s (valeur de la norme)
    assert abs(idmt_time(10, 1.0) - 2.97) < 0.02
    assert idmt_time(1.0, 0.2) == math.inf
    assert idmt_time(5, 0.2) < idmt_time(2, 0.2)


def test_normal_service_has_no_alarm():
    s = Substation()
    s.run(60)
    assert s.active_alarms() == []
    assert all(f.closed for f in s.feeders.values())
    assert 20.0 < s.v_bus_kv < 23.0
    assert abs(s.freq_hz - 50.0) < 0.1


def test_current_matches_power():
    s = Substation()
    s.run(1)
    f = s.feeders[1]
    s_mva = math.hypot(f.p_mw, f.q_mvar)
    assert abs(f.i_a - s_mva * 1e6 / (math.sqrt(3) * 22000)) < 1.0


def test_earth_fault_current_limited_by_neutral_resistor():
    s = Substation()
    i = s.fault_current(Fault(4, "ph-terre", 6.0))
    assert 280 < i < 305          # ~300 A, régime de neutre résistant


def test_close_in_phase_fault_trips_instantaneous():
    s = Substation()
    s.run(1)
    s.inject_fault(Fault(1, "ph-ph", 1.0))
    s.run(0.5)
    assert not s.feeders[1].closed
    assert any(a.code == "50" and a.device == "D1" for a in s.alarms)
    # les autres départs restent alimentés
    assert all(s.feeders[n].closed for n in (2, 3, 4, 5))


def test_remote_phase_fault_trips_on_idmt_after_delay():
    s = Substation()
    s.inject_fault(Fault(2, "ph-ph", 25.0))
    i_f = s.fault_current(Fault(2, "ph-ph", 25.0))
    expected = idmt_time(i_f / s.feeders[2].is_51, s.feeders[2].tms)
    s.run(expected - 0.3)
    assert s.feeders[2].closed
    s.run(0.6)
    assert not s.feeders[2].closed
    assert any(a.code == "51" for a in s.alarms)


def test_earth_fault_trips_51n_after_definite_time():
    s = Substation()
    s.inject_fault(Fault(4, "ph-terre", 6.0))
    s.run(0.3)
    assert s.feeders[4].closed
    s.run(0.6)
    assert not s.feeders[4].closed
    assert any(a.code == "51N" for a in s.alarms)


def test_overload_raises_alarm_then_trips():
    s = Substation()
    s.run(2)
    s.set_load_factor(3, 2.2)
    s.run(3)
    assert any(a.code == "49" and a.device == "D3" for a in s.active_alarms())
    assert s.feeders[3].closed
    s.run(30)
    assert not s.feeders[3].closed


def test_busbar_fault_causes_general_shutdown_and_lockout():
    s = Substation()
    s.inject_fault(Fault(None, "jdb"))
    s.run(0.5)
    assert not s.incomer_closed
    assert all(not f.closed for f in s.feeders.values())
    assert s.v_bus_kv == 0.0
    assert not s.close_breaker(1)       # verrouillage 86
    s.reset()
    assert s.close_breaker(1)


def test_ack_clears_trip_alarms():
    s = Substation()
    s.inject_fault(Fault(1, "ph-ph", 1.0))
    s.run(0.5)
    assert s.ack_all() >= 1
    assert s.active_alarms() == []


def test_simulation_is_reproducible():
    a, b = Substation(seed=3), Substation(seed=3)
    a.run(10)
    b.run(10)
    assert a.snapshot() == b.snapshot()
