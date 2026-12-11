"""Correspond√™ncia entre as chaves do REST da garagem (VM_*/WM_*) e as do .svm."""

from __future__ import annotations

import re
from dataclasses import dataclass

WHEEL_SECTION = {"FL": "FRONTLEFT", "FR": "FRONTRIGHT", "RL": "REARLEFT", "RR": "REARRIGHT"}

WHEEL_KEY = {
    "CAMBER": "Camber",
    "PRESSURE": "Pressure",
    "PACKERS": "Packer",
    "SPRING": "Spring",
    "TENDERSPRING": "TenderSpring",
    "TENDERSPRINGTRAVEL": "TenderTravel",
    "SRUBBER": "SpringRubber",
    "RIDEHEIGHT": "RideHeight",
    "SLOWBUMP": "SlowBump",
    "FASTBUMP": "FastBump",
    "SLOWREBOUND": "SlowRebound",
    "FASTREBOUND": "FastRebound",
    "BRAKEDISC": "BrakeDisc",
    "BRAKEPAD": "BrakePad",
    "COMPOUND": "Compound",
}

VM_EXCEPTIONS: dict[str, tuple[str, str]] = {
    "VM_REAR_WING": ("REARWING", "RW"),
    "VM_FRONT_WING": ("FRONTWING", "FW"),
    "VM_BRAKE_BALANCE": ("CONTROLS", "RearBrake"),
    "VM_BRAKE_DUCTS": ("BODYAERO", "BrakeDuct"),
    "VM_BRAKE_DUCTS_REAR": ("BODYAERO", "BrakeDuctRear"),
    "VM_FRONT_3RD_PACKERS": ("SUSPENSION", "Front3rdPacker"),
    "VM_REAR_3RD_PACKERS": ("SUSPENSION", "Rear3rdPacker"),
    "VM_FRONT_3RD_TENDERSPRINGTRAVEL": ("SUSPENSION", "Front3rdTenderTravel"),
    "VM_REAR_3RD_TENDERSPRINGTRAVEL": ("SUSPENSION", "Rear3rdTenderTravel"),
    "VM_TRACTIONCONTROLPOWERCUTMAP": ("CONTROLS", "TCPowerCutMap"),
    "VM_TRACTIONCONTROLSLIPANGLEMAP": ("CONTROLS", "TCSlipAngleMap"),
    "VM_TRACTION_CONTROL": ("CONTROLS", "TC"),
    "VM_ANTILOCK_BRAKES": ("CONTROLS", "ABS"),
    "VM_FUEL_LEVEL": ("GENERAL", "Fuel"),
    "VM_REV_LIMITER": ("ENGINE", "RevLimit"),
    "VM_REGEN_LEVEL": ("ENGINE", "RegenerationMap"),
    "VM_ENGINE_BRAKEMAP": ("ENGINE", "EngineBrakingMap"),
    "VM_GEAR_FINAL": ("DRIVELINE", "FinalDrive"),
    "VM_GEAR_REVERSE": ("DRIVELINE", "Reverse"),
    "VM_TORQUE_SPLIT": ("DRIVELINE", "RearSplit"),
    "VM_LEFT_FENDER_FLARE": ("LEFTFENDER", "FenderFlare"),
    "VM_RIGHT_FENDER_FLARE": ("RIGHTFENDER", "FenderFlare"),
    "VM_HANDBRAKE_PRESSURE": ("CONTROLS", "HandbrakePress"),
    "VM_HANDFRONTBRAKE_PRESSURE": ("CONTROLS", "HandfrontbrakePress"),
    "VM_WEIGHT_VERTICAL": ("GENERAL", "CGHeight"),
    "VM_WEIGHT_LATERAL": ("GENERAL", "CGRight"),
    "VM_WEIGHT_DISTRIB": ("GENERAL", "CGRear"),
    "VM_WEIGHT_WEDGE": ("GENERAL", "Wedge"),
}

# Chaves das se√ß√µes gerais do .svm (sem o sufixo "Setting"), por se√ß√£o.
GENERAL_SECTION: dict[str, tuple[str, ...]] = {
    "GENERAL": ("CGHeight", "CGRight", "CGRear", "Wedge", "Fuel", "FuelCapacity", "VirtualEnergy",
                "NumPitstops", "Pitstop1", "Pitstop2", "Pitstop3"),
    "BODYAERO": ("WaterRadiator", "OilRadiator", "BrakeDuct", "BrakeDuctRear"),
    "SUSPENSION": (
        "FrontWheelTrack", "RearWheelTrack", "FrontAntiSway", "RearAntiSway", "FrontToeIn",
        "FrontToeOffset", "RearToeIn", "RearToeOffset", "LeftCaster", "RightCaster", "LeftTrackBar",
        "RightTrackBar", "Front3rdPacker", "Front3rdSpring", "Front3rdTenderSpring",
        "Front3rdTenderTravel", "Front3rdSlowBump", "Front3rdFastBump", "Front3rdSlowRebound",
        "Front3rdFastRebound", "Rear3rdPacker", "Rear3rdSpring", "Rear3rdTenderSpring",
        "Rear3rdTenderTravel", "Rear3rdSlowBump", "Rear3rdFastBump", "Rear3rdSlowRebound",
        "Rear3rdFastRebound",
    ) + tuple(f"ChassisAdj{i:02d}" for i in range(12)),
    "CONTROLS": ("SteerLock", "RearBrake", "BrakeMigration", "BrakePressure", "HandfrontbrakePress",
                 "HandbrakePress", "TC", "ABS", "TractionControlMap", "TCPowerCutMap",
                 "TCSlipAngleMap", "AntilockBrakeSystemMap"),
    "ENGINE": ("RevLimit", "EngineBoost", "RegenerationMap", "ElectricMotorMap", "EngineMixture",
               "EngineBrakingMap"),
    "DRIVELINE": ("FinalDrive", "Reverse") + tuple(f"Gear{i}" for i in range(1, 7)) + (
        "RatioSet", "DiffPump", "DiffPower", "DiffCoast", "DiffPreload", "FrontDiffPump",
        "FrontDiffPower", "FrontDiffCoast", "FrontDiffPreload", "RearSplit", "GearAutoUpShift",
        "GearAutoDownShift"),
}

# Chaves cujo Ìndice no REST n„o È o mesmo do .svm (ex.: pneu "Medium" = 1 no REST, 0 no .svm).
# N„o servem para comparar REST x .svm nem para identificar o arquivo carregado.
INDEX_MISMATCH_KEYS = frozenset({"Compound"})

_WHEEL_RE = re.compile(r"^WM_(?P<x>[A-Z]+)-W_(?P<w>FL|FR|RL|RR)$")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


_BY_NORM: dict[str, tuple[str, str]] = {
    _norm(key): (section, key) for section, keys in GENERAL_SECTION.items() for key in keys
}


@dataclass(frozen=True)
class GarageSetting:
    index: int
    display: str
    min_index: int
    max_index: int
    available: bool


def svm_key_for(garage_key: str) -> tuple[str, str] | None:
    m = _WHEEL_RE.match(garage_key)
    if m:
        key = WHEEL_KEY.get(m.group("x"))
        return (WHEEL_SECTION[m.group("w")], key) if key else None
    if garage_key in VM_EXCEPTIONS:
        return VM_EXCEPTIONS[garage_key]
    if garage_key.startswith("VM_"):
        return _BY_NORM.get(_norm(garage_key[3:]))
    return None


def garage_to_svm(garage: dict) -> dict[tuple[str, str], GarageSetting]:
    out: dict[tuple[str, str], GarageSetting] = {}
    for k, v in garage.items():
        if not isinstance(v, dict) or "value" not in v:
            continue
        target = svm_key_for(k)
        if target is None:
            continue
        out[target] = GarageSetting(
            index=int(v["value"]),
            display=str(v.get("stringValue", "")),
            min_index=int(v.get("minValue", 0)),
            # maxValue do REST = quantidade de op√ß√µes (ver docs/spikes.md, Q5).
            max_index=int(v.get("maxValue", 1)) - 1,
            available=bool(v.get("available", True)),
        )
    return out
