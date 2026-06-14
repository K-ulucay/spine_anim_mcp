# Unity Integration Guide (spine-unity 4.2)

The pipeline emits the three files spine-unity expects. This guide covers getting
them into a Unity project correctly.

## 1. Install spine-unity

Use the **4.2** runtime (must match the JSON's `spine: "4.2.00"`). Install via the
official `.unitypackage` from the Spine downloads page, or the UPM git URL for the
4.2 branch. Mismatched runtime/JSON major.minor versions fail to import.

## 2. File layout

Place all three files **together** in the same folder under `Assets/`:

```
Assets/Characters/Hero/
  hero.json      <- skeleton + animations  (NOTE: rename to hero.skel.json
                    is NOT needed; .json is fine for the JSON format)
  hero.atlas     <- rename to hero.atlas.txt  (Unity needs .txt extension)
  hero.png       <- atlas page
```

**Critical:** spine-unity requires the atlas file to have a **`.txt`** extension
(`hero.atlas.txt`). Unity does not import bare `.atlas` files. The `.json` and
`.png` keep their extensions.

## 3. Import

1. Drop the folder in. Unity auto-detects the Spine assets and creates:
   - a `_Atlas` asset (from `hero.atlas.txt` + `hero.png`),
   - a `_SkeletonData` asset (from `hero.json` + the atlas).
2. If auto-import doesn't trigger, right-click the atlas → **Reimport**, or use
   *Spine → Import* if needed.
3. Set the PNG's texture import settings: disable mipmaps for crisp 2D, set
   filter mode per your art (Point for pixel art, Bilinear otherwise), and
   ensure **alpha is not premultiplied** unless you set `pma:true` in the atlas
   (this pipeline emits `pma:false`).

## 4. Add to a scene

- Drag the `_SkeletonData` asset into the scene → choose **SkeletonAnimation**
  (for most 2D) or **SkeletonGraphic** (for uGUI/Canvas).
- In the SkeletonAnimation component, set **Animation Name** to one of:
  `idle`, `walk`, `run`, `jump`, `attack`, `hit`, and tick **Loop** for the
  cyclic ones (idle/walk/run).

## 5. Driving animations from code

```csharp
using Spine.Unity;
using UnityEngine;

public class HeroController : MonoBehaviour {
    SkeletonAnimation skeletonAnimation;

    void Awake() {
        skeletonAnimation = GetComponent<SkeletonAnimation>();
        skeletonAnimation.AnimationState.SetAnimation(0, "idle", true);
    }

    void Update() {
        float move = Input.GetAxisRaw("Horizontal");
        if (Mathf.Abs(move) > 0.01f)
            skeletonAnimation.AnimationState.SetAnimation(0, "walk", true);
        else
            skeletonAnimation.AnimationState.SetAnimation(0, "idle", true);

        if (Input.GetButtonDown("Jump"))
            // jump is non-looping; queue idle after it finishes
            var entry = skeletonAnimation.AnimationState.SetAnimation(0, "jump", false);
            skeletonAnimation.AnimationState.AddAnimation(0, "idle", true, 0);
    }
}
```

- Use **track 0** for the base locomotion. Layer `attack`/`hit` on a **higher
  track** (track 1) with a mix so the upper body can act while the legs walk,
  once you split the skeleton into mixing-friendly bone sets.
- For non-looping anims (`jump`, `attack`, `hit`), `SetAnimation(..., false)`
  then `AddAnimation(..., "idle", true, 0)` to return to rest.

## 6. Facing direction

For a side-view 2D character, flip by scaling the GameObject or the
SkeletonAnimation's `Skeleton.ScaleX = -1`. The procedural anims are authored
facing one way; mirroring via scale keeps them correct.

## 7. Troubleshooting

| Symptom | Cause |
|---|---|
| Atlas not imported | `.atlas` not renamed to `.atlas.txt`. |
| Pink/black sprite | Wrong shader, or pma mismatch (atlas says `pma:false`). |
| Import version error | spine-unity runtime ≠ 4.2. Match the JSON's spine version. |
| Parts spin oddly | Pivot mismatch — verify part layer bounds in the source PSD. |
| Animation has no effect | Bone names in JSON don't match the skeleton (only relevant for `animate_existing`). |
