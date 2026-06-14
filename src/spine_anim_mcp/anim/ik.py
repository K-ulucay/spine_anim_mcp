"""
Two-bone analytic inverse kinematics for leg foot-lock.

Given a hip (root of the leg chain) at a known world position, an upper-leg
length L1, a lower-leg length L2, and a desired foot (ankle) target in world
space, solve the upper-leg and lower-leg angles so the ankle lands exactly on
the target. This replaces forward-kinematics leg swinging for walk/run: instead
of rotating the thigh and hoping the foot ends up sensible, we place the foot
where it must be (planted on the ground during stance, lifted during swing) and
solve the leg to reach it. The foot therefore never detaches — it IS the target.

Angles returned are in DEGREES, measured the same way Spine bone rotations are
(counter-clockwise positive), as LOCAL rotations:
  - thigh angle is relative to "straight down" from the hip
  - shin angle is relative to the thigh (the knee bend)

The knee bends forward (positive x) by convention; pass knee_forward=False to
mirror for characters facing the other way.
"""
from __future__ import annotations

import math


def solve_leg_ik(hip_x: float, hip_y: float,
                 target_x: float, target_y: float,
                 l1: float, l2: float,
                 knee_forward: bool = True) -> tuple[float, float]:
    """
    Returns (thigh_deg, shin_deg) local rotations so the ankle reaches the
    target. Distances in the same units as the bone lengths.

    thigh_deg: rotation of the upper leg away from straight-down (0 = hanging).
    shin_deg:  rotation of the lower leg relative to the upper leg (0 = straight
               knee; negative = knee bent forward for a forward-facing biped).
    """
    dx = target_x - hip_x
    dy = target_y - hip_y
    dist = math.hypot(dx, dy)

    # Clamp the target into the reachable annulus so acos stays valid even if
    # the foot is placed slightly too far or too close.
    max_reach = (l1 + l2) - 1e-3
    min_reach = abs(l1 - l2) + 1e-3
    dist = max(min_reach, min(max_reach, dist))

    # Angle from hip to target, measured from straight-down (-y axis).
    # atan2(dx, -dy): 0 when target is directly below the hip, positive forward.
    to_target = math.degrees(math.atan2(dx, -dy))

    # Law of cosines for the knee interior angle and the hip offset.
    cos_knee = (l1 * l1 + l2 * l2 - dist * dist) / (2 * l1 * l2)
    cos_knee = max(-1.0, min(1.0, cos_knee))
    knee_interior = math.degrees(math.acos(cos_knee))   # 180 = straight leg

    cos_hip = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
    cos_hip = max(-1.0, min(1.0, cos_hip))
    hip_offset = math.degrees(math.acos(cos_hip))       # thigh vs hip->target

    sign = 1.0 if knee_forward else -1.0
    thigh_deg = to_target - sign * hip_offset
    # shin angle relative to thigh: how far the knee is bent from straight.
    shin_deg = sign * (180.0 - knee_interior)

    return thigh_deg, shin_deg


def foot_plant_path(phase: float, t_norm: float,
                    stride_len: float, lift_height: float,
                    ground_y: float, base_x: float) -> tuple[float, float]:
    """
    Where the ankle target should be at normalized cycle time t_norm in [0,1).

    A walk foot does two things per cycle:
      - STANCE (contact -> push): foot is planted on the ground and slides
        backward relative to the body from +stride/2 to -stride/2 (the body
        moves forward over the planted foot).
      - SWING: foot lifts off and arcs forward from -stride/2 back to +stride/2.

    `phase` offsets the two legs by half a cycle (0.0 and 0.5).
    Returns (target_x, target_y) in world space, y-up.
    """
    p = (t_norm + phase) % 1.0
    half = stride_len / 2.0

    # Stance occupies the first ~60% of the cycle, swing the rest.
    stance_frac = 0.6
    if p < stance_frac:
        u = p / stance_frac                  # 0..1 across stance
        x = base_x + half - stride_len * u   # slides back, planted
        y = ground_y                         # on the ground
    else:
        u = (p - stance_frac) / (1.0 - stance_frac)  # 0..1 across swing
        x = base_x - half + stride_len * u           # arcs forward
        # smooth lift: sine arc, peak at mid-swing
        y = ground_y + lift_height * math.sin(math.pi * u)
    return x, y
