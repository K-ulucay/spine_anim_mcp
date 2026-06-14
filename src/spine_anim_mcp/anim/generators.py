"""
Procedural animation engine.

Pure math. No AI, no guessing. Each generator takes a skeleton's bone set plus
a small set of named parameters and emits deterministic keyframe timelines that
are anatomically plausible for a humanoid side-view rig.

Design principles
-----------------
1. Deterministic: same params in -> identical JSON out. Reproducible builds.
2. Rig-agnostic within a convention: generators look up bones by canonical
   role names (see ROLE_BONES) and silently skip any role the rig lacks, so a
   4-bone stick figure and a 20-bone character both animate without crashing.
3. Loopable: cyclic anims (idle/walk/run) are authored so frame 0 == frame N,
   giving seamless Spine looping.
4. Composable: phase offsets and amplitude scalars are explicit, so the same
   walk generator produces a sneak, a march, or a sprint by parameter alone.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..spine.schema import Animation, BoneTimeline, Keyframe


# Canonical bone roles. The rig builder tags real bone names with these roles;
# generators reference roles, not raw names, so they stay rig-agnostic.
ROLE_BONES = [
    "root", "hip", "torso", "chest", "neck", "head",
    "arm_upper_left", "arm_lower_left", "hand_left",
    "arm_upper_right", "arm_lower_right", "hand_right",
    "leg_upper_left", "leg_lower_left", "foot_left",
    "leg_upper_right", "leg_lower_right", "foot_right",
]


@dataclass
class RigMap:
    """
    Maps canonical roles -> actual bone names present in the rig.

    Optionally carries rest geometry (`rest`: role -> (world_x, world_y) of each
    bone's pivot, and `lengths`: role -> bone length) so IK-based generators can
    solve leg chains against the actual rig. FK generators ignore these.
    """
    roles: dict[str, str] = field(default_factory=dict)
    rest: dict[str, tuple[float, float]] = field(default_factory=dict)
    lengths: dict[str, float] = field(default_factory=dict)

    def name(self, role: str) -> str | None:
        return self.roles.get(role)

    def has(self, role: str) -> bool:
        return role in self.roles


# ---------------------------------------------------------------------------
# Sampling helpers
# ---------------------------------------------------------------------------

def _samples(duration: float, fps: int) -> list[float]:
    """Evenly spaced sample times across [0, duration], inclusive of both ends."""
    n = max(2, int(round(duration * fps)))
    return [round(i * duration / n, 5) for i in range(n + 1)]


def _rotate_track(rig: RigMap, role: str, times: list[float],
                  fn) -> BoneTimeline | None:
    """Build a rotate timeline for a role from a t->degrees function."""
    name = rig.name(role)
    if name is None:
        return None
    frames = [Keyframe(time=t, value=fn(t)) for t in times]
    return BoneTimeline(bone=name, rotate=frames)


def _translate_track(rig: RigMap, role: str, times: list[float],
                     fn) -> BoneTimeline | None:
    """Build a translate timeline from a t->(dx,dy) function."""
    name = rig.name(role)
    if name is None:
        return None
    frames = []
    for t in times:
        dx, dy = fn(t)
        frames.append(Keyframe(time=t, x=dx, y=dy))
    return BoneTimeline(bone=name, translate=frames)


def _merge(tracks: list[BoneTimeline | None]) -> list[BoneTimeline]:
    """Merge timelines that target the same bone into one BoneTimeline."""
    by_bone: dict[str, BoneTimeline] = {}
    for tl in tracks:
        if tl is None:
            continue
        if tl.bone not in by_bone:
            by_bone[tl.bone] = BoneTimeline(bone=tl.bone)
        dst = by_bone[tl.bone]
        dst.rotate.extend(tl.rotate)
        dst.translate.extend(tl.translate)
        dst.scale.extend(tl.scale)
    return list(by_bone.values())


# ---------------------------------------------------------------------------
# Generators
# ---------------------------------------------------------------------------

def gen_idle(rig: RigMap, duration: float = 2.0, fps: int = 24,
             breath_amp: float = 2.0, sway_amp: float = 1.0) -> Animation:
    """
    Resting idle: slow vertical breathing on torso/chest, faint head sway,
    micro-counterrotation on arms. One full breath per cycle, loops seamlessly.
    """
    t = _samples(duration, fps)
    w = 2 * math.pi / duration

    tracks = [
        # chest lifts on the breath
        _translate_track(rig, "chest", t,
                         lambda x: (0.0, breath_amp * math.sin(w * x))),
        _translate_track(rig, "torso", t,
                         lambda x: (0.0, 0.5 * breath_amp * math.sin(w * x))),
        # head gentle counter-sway, half frequency for organic feel
        _rotate_track(rig, "head", t,
                      lambda x: sway_amp * math.sin(w * x + math.pi / 4)),
        _rotate_track(rig, "neck", t,
                      lambda x: 0.4 * sway_amp * math.sin(w * x + math.pi / 4)),
        # arms drift outward slightly as chest rises
        _rotate_track(rig, "arm_upper_left", t,
                      lambda x: -1.5 * math.sin(w * x)),
        _rotate_track(rig, "arm_upper_right", t,
                      lambda x: 1.5 * math.sin(w * x)),
    ]
    return Animation(name="idle", bones=_merge(tracks))


def gen_walk(rig: RigMap, duration: float = 1.0, fps: int = 24,
             stride: float = 20.0, arm_swing: float = 18.0,
             bob: float = 4.0) -> Animation:
    """
    Walk cycle. Legs swing in antiphase; arms swing opposite to legs;
    body bobs twice per stride cycle (contact -> passing -> contact).
    The ankle has its own flex track (heel-strike dorsiflex / toe-off
    plantarflex) on top of the shin's inherited rotation, so the foot stays
    planted on the ankle pivot through the whole stride.
    """
    t = _samples(duration, fps)
    w = 2 * math.pi / duration

    # ---- IK foot-lock path -------------------------------------------------
    # If the rig carries rest geometry, solve each leg from the foot UP: the
    # ankle is placed on a plant/swing path (planted on the ground during
    # stance, arcing forward during swing) and 2-bone IK derives the thigh and
    # shin angles. The foot is the target, so it can never detach.
    legs_ik = (rig.lengths.get("leg_upper_left") and
               rig.lengths.get("leg_lower_left") and
               "hip" in rig.rest and "leg_upper_left" in rig.rest)

    if legs_ik:
        from .ik import solve_leg_ik, foot_plant_path

        def leg_ik_tracks(side: str, phase: float):
            upper = f"leg_upper_{side}"
            lower = f"leg_lower_{side}"
            foot_role = f"foot_{side}"
            l1 = rig.lengths[upper]
            l2 = rig.lengths[lower]
            hx, hy = rig.rest[upper]          # hip/thigh pivot world (rest)
            fx0, fy0 = rig.rest[foot_role]
            ground_y = fy0
            base_x = fx0
            leg_len = l1 + l2

            # Keep the ankle target inside the reachable arc. The hip is ~leg_len
            # above the ground at rest; a planted foot can only slide so far
            # before the (nearly straight) leg can't reach. Limit half-stride to
            # ~35% of leg length, and lift to ~18% — values that keep the shin
            # sprite visually meeting the boot through the whole cycle.
            step = min(stride * 2.0, 0.70 * leg_len)
            lift = min(max(16.0, 0.30 * stride), 0.20 * leg_len)

            up_kf, lo_kf, ft_kf = [], [], []
            for x in t:
                tn = (x / duration) % 1.0
                tx, ty = foot_plant_path(phase, tn, step, lift,
                                         ground_y, base_x)
                bob_y = -bob * abs(math.sin(w * x))
                thigh, shin = solve_leg_ik(hx, hy + bob_y, tx, ty, l1, l2,
                                           knee_forward=True)
                p = (tn + phase) % 1.0
                toe = 0.0
                if p >= 0.6:
                    u = (p - 0.6) / 0.4
                    toe = 10.0 * math.sin(math.pi * u)
                foot_local = -(thigh + shin) + toe
                up_kf.append(Keyframe(time=x, value=round(thigh, 3)))
                lo_kf.append(Keyframe(time=x, value=round(shin, 3)))
                ft_kf.append(Keyframe(time=x, value=round(foot_local, 3)))
            return [
                BoneTimeline(bone=rig.name(upper), rotate=up_kf),
                BoneTimeline(bone=rig.name(lower), rotate=lo_kf),
                BoneTimeline(bone=rig.name(foot_role), rotate=ft_kf),
            ]

        def arm(phase):
            return lambda x: arm_swing * math.sin(w * x + phase)

        tracks = []
        tracks += leg_ik_tracks("left", 0.0)
        tracks += leg_ik_tracks("right", 0.5)
        tracks += [
            _rotate_track(rig, "arm_upper_left", t, arm(math.pi)),
            _rotate_track(rig, "arm_upper_right", t, arm(0.0)),
            _rotate_track(rig, "arm_lower_left", t,
                          lambda x: 8.0 + 6.0 * math.sin(w * x + math.pi)),
            _rotate_track(rig, "arm_lower_right", t,
                          lambda x: 8.0 + 6.0 * math.sin(w * x)),
            _translate_track(rig, "hip", t,
                             lambda x: (0.0, -bob * abs(math.sin(w * x)))),
            _rotate_track(rig, "torso", t, lambda x: 2.0 * math.sin(2 * w * x)),
            _rotate_track(rig, "head", t, lambda x: -1.5 * math.sin(2 * w * x)),
        ]
        return Animation(name="walk", bones=_merge(tracks))

    # ---- FK fallback (no rest geometry, e.g. stick figures) ----------------

    # Upper leg: forward reach at contact, drive back through stance, swing
    # forward again. Modeled as a sine but with reduced amplitude so total
    # splay stays human (~stride forward, ~0.6*stride back), not a split.
    # Lower leg: knee stays near-straight through stance, flexes sharply
    # during the swing (back) phase so the foot clears the ground.
    def leg(phase):
        def upper(x):
            s = math.sin(w * x + phase)
            # asymmetric: less back-swing than forward-reach
            return stride * (s if s >= 0 else 0.6 * s)
        def lower(x):
            # foot lift peaks in the swing phase (when upper leg is going back)
            swing = max(0.0, -math.sin(w * x + phase))   # 0..1 during back half
            return -(8.0 + (35.0) * swing)               # slight constant + lift
        return upper, lower

    lu_l, ll_l = leg(0.0)
    lu_r, ll_r = leg(math.pi)

    def arm(phase):
        return lambda x: arm_swing * math.sin(w * x + phase)

    # Ankle motion, biomechanically. The foot is a CHILD of the lower leg, so it
    # already inherits the shin's rotation via FK. We only add the ankle's own
    # flex on top of that inherited angle:
    #   - heel-strike / contact (front of stride): toe up slightly (dorsiflex)
    #   - mid-stance: flat
    #   - toe-off / swing (back of stride): toe down to push, then neutral
    # This is a small local angle (±~18°), NOT a counter-rotation of the whole
    # leg, so the boot stays planted on the ankle pivot instead of swinging off.
    def foot(phase):
        def f(x):
            s = math.sin(w * x + phase)          # +1 forward reach, -1 back
            # dorsiflex on forward reach (heel leads), plantarflex on push-off
            if s >= 0:
                return -12.0 * s                  # toe up at heel strike
            else:
                return 16.0 * (-s) ** 1.3         # toe down at toe-off / swing
        return f

    tracks = [
        # legs (antiphase). Arms oppose the same-side leg.
        _rotate_track(rig, "leg_upper_left", t, lu_l),
        _rotate_track(rig, "leg_lower_left", t, ll_l),
        _rotate_track(rig, "leg_upper_right", t, lu_r),
        _rotate_track(rig, "leg_lower_right", t, ll_r),
        _rotate_track(rig, "foot_left", t, foot(0.0)),
        _rotate_track(rig, "foot_right", t, foot(math.pi)),
        _rotate_track(rig, "arm_upper_left", t, arm(math.pi)),
        _rotate_track(rig, "arm_upper_right", t, arm(0.0)),
        _rotate_track(rig, "arm_lower_left", t,
                      lambda x: 8.0 + 6.0 * math.sin(w * x + math.pi)),
        _rotate_track(rig, "arm_lower_right", t,
                      lambda x: 8.0 + 6.0 * math.sin(w * x)),
        # vertical bob at 2x stride frequency (down on each foot contact)
        _translate_track(rig, "hip", t,
                         lambda x: (0.0, -bob * abs(math.sin(w * x)))),
        # slight forward/back torso counter-rotation
        _rotate_track(rig, "torso", t, lambda x: 2.0 * math.sin(2 * w * x)),
        _rotate_track(rig, "head", t, lambda x: -1.5 * math.sin(2 * w * x)),
    ]
    return Animation(name="walk", bones=_merge(tracks))


def gen_run(rig: RigMap, duration: float = 0.6, fps: int = 24,
            stride: float = 45.0, arm_swing: float = 40.0,
            bob: float = 7.0, lean: float = 8.0) -> Animation:
    """Run: bigger stride, sharper knee flex, forward lean, stronger bob."""
    anim = gen_walk(rig, duration=duration, fps=fps, stride=stride,
                    arm_swing=arm_swing, bob=bob)
    anim.name = "run"
    # add a constant forward lean on the torso by biasing its rotate frames
    for bt in anim.bones:
        if rig.name("torso") and bt.bone == rig.name("torso"):
            for kf in bt.rotate:
                kf.value = (kf.value or 0.0) + lean
    return anim


def gen_jump(rig: RigMap, duration: float = 0.9, fps: int = 24,
             crouch: float = 18.0, rise: float = 40.0) -> Animation:
    """
    Jump: anticipation crouch -> explosive extension -> airborne tuck ->
    landing absorb. Non-looping. Built from explicit pose keyframes with
    eased timing rather than a continuous wave.
    """
    # Phase times as fractions of duration.
    t0 = 0.0
    t_crouch = duration * 0.18
    t_launch = duration * 0.34
    t_apex = duration * 0.60
    t_land = duration * 0.82
    t_end = duration

    def k(time, val):
        return Keyframe(time=round(time, 5), value=val)

    def kt(time, x, y):
        return Keyframe(time=round(time, 5), x=x, y=y)

    tracks: list[BoneTimeline | None] = []

    if rig.has("hip"):
        tracks.append(BoneTimeline(bone=rig.name("hip"), translate=[
            kt(t0, 0, 0),
            kt(t_crouch, 0, -crouch),          # dip
            kt(t_launch, 0, 6),                # push
            kt(t_apex, 0, rise),               # airborne
            kt(t_land, 0, -crouch * 0.7),      # absorb
            kt(t_end, 0, 0),
        ]))
    if rig.has("leg_upper_left"):
        for role, sign in (("leg_upper_left", 1), ("leg_upper_right", 1)):
            tracks.append(BoneTimeline(bone=rig.name(role), rotate=[
                k(t0, 0), k(t_crouch, 25 * sign), k(t_launch, -10 * sign),
                k(t_apex, 30 * sign), k(t_land, 22 * sign), k(t_end, 0),
            ]))
    if rig.has("leg_lower_left"):
        for role in ("leg_lower_left", "leg_lower_right"):
            tracks.append(BoneTimeline(bone=rig.name(role), rotate=[
                k(t0, 0), k(t_crouch, -45), k(t_launch, -5),
                k(t_apex, -50), k(t_land, -40), k(t_end, 0),
            ]))
    if rig.has("arm_upper_left"):
        for role, base in (("arm_upper_left", 1), ("arm_upper_right", -1)):
            tracks.append(BoneTimeline(bone=rig.name(role), rotate=[
                k(t0, 0), k(t_crouch, -30 * base), k(t_launch, 60 * base),
                k(t_apex, 40 * base), k(t_land, -10 * base), k(t_end, 0),
            ]))
    if rig.has("torso"):
        tracks.append(BoneTimeline(bone=rig.name("torso"), rotate=[
            k(t0, 0), k(t_crouch, 8), k(t_launch, -6),
            k(t_apex, 0), k(t_land, 10), k(t_end, 0),
        ]))

    return Animation(name="jump", bones=_merge(tracks))


def gen_attack(rig: RigMap, duration: float = 0.5, fps: int = 24,
               windup: float = 35.0, swing: float = 80.0,
               hand: str = "right") -> Animation:
    """
    Melee swing: anticipation windup -> fast strike -> recovery.
    `hand` selects which arm leads. Non-looping.
    """
    side = "right" if hand == "right" else "left"
    upper = f"arm_upper_{side}"
    lower = f"arm_lower_{side}"
    sgn = 1.0 if side == "right" else -1.0

    t0 = 0.0
    t_wind = duration * 0.30
    t_hit = duration * 0.48
    t_end = duration

    def k(time, val):
        return Keyframe(time=round(time, 5), value=val)

    tracks: list[BoneTimeline | None] = []
    if rig.has(upper):
        tracks.append(BoneTimeline(bone=rig.name(upper), rotate=[
            k(t0, 0),
            k(t_wind, -windup * sgn),                 # cock back
            Keyframe(time=round(t_hit, 5), value=swing * sgn, curve="stepped"),
            k(t_end, 10 * sgn),                       # follow-through settle
        ]))
    if rig.has(lower):
        tracks.append(BoneTimeline(bone=rig.name(lower), rotate=[
            k(t0, 5), k(t_wind, -40 * sgn), k(t_hit, 20 * sgn), k(t_end, 5),
        ]))
    if rig.has("torso"):
        tracks.append(BoneTimeline(bone=rig.name("torso"), rotate=[
            k(t0, 0), k(t_wind, -6 * sgn), k(t_hit, 10 * sgn), k(t_end, 0),
        ]))
    return Animation(name="attack", bones=_merge(tracks))


def gen_hit(rig: RigMap, duration: float = 0.35, fps: int = 24,
            knockback: float = 14.0) -> Animation:
    """Damage reaction: sharp recoil then settle. Non-looping."""
    t0, t_hit, t_end = 0.0, duration * 0.25, duration

    def kt(time, x, y):
        return Keyframe(time=round(time, 5), x=x, y=y)

    def k(time, val):
        return Keyframe(time=round(time, 5), value=val)

    tracks: list[BoneTimeline | None] = []
    if rig.has("root"):
        tracks.append(BoneTimeline(bone=rig.name("root"), translate=[
            kt(t0, 0, 0), kt(t_hit, -knockback, 0), kt(t_end, 0, 0),
        ]))
    if rig.has("torso"):
        tracks.append(BoneTimeline(bone=rig.name("torso"), rotate=[
            k(t0, 0), k(t_hit, -12), k(t_end, 0),
        ]))
    if rig.has("head"):
        tracks.append(BoneTimeline(bone=rig.name("head"), rotate=[
            k(t0, 0), k(t_hit, -18), k(t_end, 0),
        ]))
    return Animation(name="hit", bones=_merge(tracks))


# Registry: name -> (generator, default kwargs documented in spec)
GENERATORS = {
    "idle": gen_idle,
    "walk": gen_walk,
    "run": gen_run,
    "jump": gen_jump,
    "attack": gen_attack,
    "hit": gen_hit,
}
