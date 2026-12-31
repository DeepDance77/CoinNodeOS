import pytest

from coinnoded import system


@pytest.fixture
def sysfs(tmp_path, monkeypatch):
    monkeypatch.setattr(system, "SYS", tmp_path)

    def hwmon(n, name, temps):
        d = tmp_path / f"class/hwmon/hwmon{n}"
        d.mkdir(parents=True)
        (d / "name").write_text(name + "\n")
        for i, (label, value) in enumerate(temps, 1):
            (d / f"temp{i}_input").write_text(f"{value}\n")
            if label:
                (d / f"temp{i}_label").write_text(label + "\n")

    def zone(n, value):
        d = tmp_path / f"class/thermal/thermal_zone{n}"
        d.mkdir(parents=True)
        (d / "temp").write_text(f"{value}\n")

    return hwmon, zone


def test_amd_desktop_without_thermal_zone(sysfs):
    hwmon, _ = sysfs
    hwmon(0, "nvme", [("Composite", 61000)])
    hwmon(1, "amdgpu", [("edge", 40000)])
    hwmon(2, "k10temp", [("Tctl", 43250)])
    assert system.temperature() == 43.2


def test_amd_prefers_real_die_temperature(sysfs):
    hwmon, _ = sysfs
    hwmon(0, "k10temp", [("Tctl", 70000), ("Tdie", 60000)])
    assert system.temperature() == 60.0


def test_intel_package(sysfs):
    hwmon, zone = sysfs
    zone(0, 27800)
    hwmon(0, "coretemp", [("Package id 0", 55000), ("Core 0", 57000)])
    assert system.temperature() == 55.0


def test_raspberry_pi_unchanged(sysfs):
    hwmon, zone = sysfs
    zone(0, 52300)
    hwmon(0, "cpu_thermal", [(None, 52300)])
    hwmon(1, "rp1_adc", [(None, 48000)])
    assert system.temperature() == 52.3


def test_nothing_found(sysfs):
    assert system.temperature() is None
