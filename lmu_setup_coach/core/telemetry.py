"""Leitura da shared memory do LMU (LMU_Data) e conversão para Sample."""

from __future__ import annotations

import ctypes
import math
import sys
from dataclasses import dataclass

Wheels = tuple[float, float, float, float]  # FL, FR, RL, RR


@dataclass
class Sample:
    t: float
    lap: int
    lap_dist: float
    lap_invalid: bool
    in_pits: bool
    pos_x: float
    pos_z: float
    speed: float
    throttle: float
    brake: float
    steering: float
    ride_height: Wheels
    front_ride_height: float
    rear_ride_height: float
    slip_angle: Wheels
    accel_lat: float
    accel_long: float
    yaw_rate: float
    susp_force: Wheels
    front_3rd_deflection: float
    rear_3rd_deflection: float
    # Sinais para detectar toque do assoalho (Q1) sem depender do piloto.
    accel_vert: float = 0.0  # m/s², eixo vertical local
    susp_deflection: Wheels = (0.0, 0.0, 0.0, 0.0)  # m
    tire_load: Wheels = (0.0, 0.0, 0.0, 0.0)  # N
    surface: tuple[int, int, int, int] = (0, 0, 0, 0)  # 5 = zebra
    last_impact_t: float = 0.0  # s (tempo de sessão)
    last_impact_mag: float = 0.0
    # Patinação: velocidade da roda (|rotação| x raio) vs. velocidade longitudinal no contato.
    wheel_speed: Wheels = (0.0, 0.0, 0.0, 0.0)  # m/s
    long_ground_vel: Wheels = (0.0, 0.0, 0.0, 0.0)  # m/s
    # Condições da volta (aviso na comparação de versões).
    fuel: float = 0.0  # L
    track_temp: float = 0.0  # °C
    ambient_temp: float = 0.0  # °C
    tire_pressure: Wheels = (0.0, 0.0, 0.0, 0.0)  # kPa


@dataclass(frozen=True)
class SessionInfo:
    vehicle_name: str
    vehicle_model: str
    vehicle_class: str
    track_name: str


def _slip(lat: float, lon: float) -> float:
    if abs(lat) < 1e-6 and abs(lon) < 1e-6:
        return 0.0
    return math.atan2(lat, abs(lon))


def _wheels(wheels, attr: str) -> Wheels:
    return tuple(float(getattr(wheels[i], attr)) for i in range(4))  # type: ignore[return-value]


def sample_from_raw(telem, scoring, t: float, session=None) -> Sample:
    w = telem.mWheels
    v = telem.mLocalVel
    return Sample(
        t=t,
        lap=int(telem.mLapNumber),
        lap_dist=float(scoring.mLapDist),
        lap_invalid=bool(telem.mLapInvalidated),
        in_pits=bool(scoring.mInPits),
        pos_x=float(telem.mPos.x),
        pos_z=float(telem.mPos.z),
        speed=math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z),
        throttle=float(telem.mUnfilteredThrottle),
        brake=float(telem.mUnfilteredBrake),
        steering=float(telem.mUnfilteredSteering),
        ride_height=_wheels(w, "mRideHeight"),
        front_ride_height=float(telem.mFrontRideHeight),
        rear_ride_height=float(telem.mRearRideHeight),
        slip_angle=tuple(_slip(w[i].mLateralGroundVel, w[i].mLongitudinalGroundVel) for i in range(4)),  # type: ignore[arg-type]
        accel_lat=float(telem.mLocalAccel.x),
        accel_long=float(telem.mLocalAccel.z),
        yaw_rate=float(telem.mLocalRot.y),
        susp_force=_wheels(w, "mSuspForce"),
        front_3rd_deflection=float(telem.mFront3rdDeflection),
        rear_3rd_deflection=float(telem.mRear3rdDeflection),
        accel_vert=float(telem.mLocalAccel.y),
        susp_deflection=_wheels(w, "mSuspensionDeflection"),
        tire_load=_wheels(w, "mTireLoad"),
        surface=tuple(int(w[i].mSurfaceType) for i in range(4)),  # type: ignore[arg-type]
        last_impact_t=float(telem.mLastImpactET),
        last_impact_mag=float(telem.mLastImpactMagnitude),
        wheel_speed=tuple(abs(float(w[i].mRotation)) * float(w[i].mStaticUndeflectedRadius) / 100.0 for i in range(4)),  # type: ignore[arg-type]
        long_ground_vel=_wheels(w, "mLongitudinalGroundVel"),
        fuel=float(getattr(telem, "mFuel", 0.0)),
        track_temp=float(getattr(session, "mTrackTemp", 0.0)),
        ambient_temp=float(getattr(session, "mAmbientTemp", 0.0)),
        tire_pressure=tuple(float(getattr(w[i], "mPressure", 0.0)) for i in range(4)),  # type: ignore[arg-type]
    )


def _text(raw: bytes) -> str:
    return bytes(raw).split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()


def mapping_exists(name: str) -> bool:
    """True se o jogo criou o arquivo mapeado (mmap com tagname criaria um vazio)."""
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenFileMappingW.restype = ctypes.c_void_p
    handle = kernel32.OpenFileMappingW(0x0004, False, name)  # FILE_MAP_READ
    if not handle:
        return False
    kernel32.CloseHandle(ctypes.c_void_p(handle))
    return True


class LmuTelemetry:
    def __init__(self) -> None:
        self._mmap = None

    def open(self) -> bool:
        from ..thirdparty.pyLMUSharedMemory.lmu_data import LMUConstants, LMUObjectOut
        from ..thirdparty.pyLMUSharedMemory.lmu_mmap import MMapControl

        if not mapping_exists(LMUConstants.LMU_SHARED_MEMORY_FILE):
            return False
        self._mmap = MMapControl(LMUConstants.LMU_SHARED_MEMORY_FILE, LMUObjectOut)
        self._mmap.create(access_mode=0)
        return True

    def read(self) -> tuple[SessionInfo, Sample] | None:
        if self._mmap is None:
            return None
        self._mmap.update()
        data = self._mmap.data
        tel = data.telemetry
        if not tel.playerHasVehicle:
            return None
        telem = tel.telemInfo[tel.playerVehicleIdx]
        scoring = data.scoring
        veh = None
        for i in range(scoring.scoringInfo.mNumVehicles):
            if scoring.vehScoringInfo[i].mIsPlayer:
                veh = scoring.vehScoringInfo[i]
                break
        if veh is None:
            return None
        info = SessionInfo(
            vehicle_name=_text(telem.mVehicleName),
            vehicle_model=_text(telem.mVehicleModel),
            vehicle_class=_text(veh.mVehicleClass),
            track_name=_text(telem.mTrackName),
        )
        return info, sample_from_raw(telem, veh, float(telem.mElapsedTime), scoring.scoringInfo)

    def close(self) -> None:
        if self._mmap is not None:
            self._mmap.close()
            self._mmap = None
