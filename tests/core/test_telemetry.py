import math
from types import SimpleNamespace as NS

from lmu_setup_coach.core.telemetry import sample_from_raw


def _v(x=0.0, y=0.0, z=0.0):
    return NS(x=x, y=y, z=z)


def _wheel(lat, lon, rh=0.05, surface=0):
    return NS(mLateralGroundVel=lat, mLongitudinalGroundVel=lon, mRideHeight=rh, mSuspForce=1000.0,
              mSuspensionDeflection=0.03, mTireLoad=4000.0, mSurfaceType=surface,
              mRotation=-100.0, mStaticUndeflectedRadius=34)


def _telem(wheels):
    return NS(
        mElapsedTime=12.5, mLapNumber=3, mLapInvalidated=False,
        mPos=_v(10.0, 1.0, -20.0), mLocalVel=_v(3.0, 0.0, -4.0), mLocalAccel=_v(5.0, 0.0, -2.0),
        mLocalRot=_v(0.0, 0.3, 0.0), mUnfilteredThrottle=0.8, mUnfilteredBrake=0.0,
        mUnfilteredSteering=-0.1, mFrontRideHeight=0.04, mRearRideHeight=0.07,
        mFront3rdDeflection=0.01, mRear3rdDeflection=0.02, mWheels=wheels,
        mLastImpactET=11.9, mLastImpactMagnitude=350.0,
    )


def test_floor_contact_signals():
    wheels = [_wheel(0, 10), _wheel(0, 10), _wheel(0, 10, surface=5), _wheel(0, 10)]
    t = _telem(wheels)
    t.mLocalAccel = _v(5.0, -31.0, -2.0)
    s = sample_from_raw(t, NS(mLapDist=0.0, mInPits=False), t=12.5)
    assert s.accel_vert == -31.0
    assert s.susp_deflection == (0.03, 0.03, 0.03, 0.03)
    assert s.tire_load == (4000.0, 4000.0, 4000.0, 4000.0)
    assert s.surface == (0, 0, 5, 0)
    assert (s.last_impact_t, s.last_impact_mag) == (11.9, 350.0)


def test_sample_fields():
    wheels = [_wheel(1.0, 10.0), _wheel(0.0, 0.0), _wheel(-1.0, -10.0), _wheel(2.0, 10.0, rh=0.002)]
    s = sample_from_raw(_telem(wheels), NS(mLapDist=812.0, mInPits=True), t=12.5)
    assert s.lap == 3 and s.lap_dist == 812.0 and s.in_pits is True
    assert (s.pos_x, s.pos_z) == (10.0, -20.0)
    assert math.isclose(s.speed, 5.0)
    assert math.isclose(s.slip_angle[0], math.atan2(1.0, 10.0))
    assert s.slip_angle[1] == 0.0
    assert math.isclose(s.slip_angle[2], math.atan2(-1.0, 10.0))
    assert s.ride_height[3] == 0.002
    assert s.yaw_rate == 0.3 and s.front_ride_height == 0.04


def test_wheel_speed_signals():
    wheels = [_wheel(0.0, -30.0) for _ in range(4)]
    s = sample_from_raw(_telem(wheels), NS(mLapDist=0.0, mInPits=False), t=1.0)
    assert s.wheel_speed == (34.0, 34.0, 34.0, 34.0)
    assert s.long_ground_vel == (-30.0, -30.0, -30.0, -30.0)


def test_sample_reads_conditions():
    wheels = [_wheel(0, 10) for _ in range(4)]
    for w, p in zip(wheels, (170.0, 171.0, 180.0, 181.0)):
        w.mPressure = p
    t = _telem(wheels)
    t.mFuel = 41.5
    s = sample_from_raw(t, NS(mLapDist=0.0, mInPits=False), t=1.0, session=NS(mTrackTemp=31.0, mAmbientTemp=23.0))
    assert s.fuel == 41.5
    assert (s.track_temp, s.ambient_temp) == (31.0, 23.0)
    assert s.tire_pressure == (170.0, 171.0, 180.0, 181.0)
