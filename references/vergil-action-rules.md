# Vergil action system — catalog, timings and rule model

Derived from an authorised reference project's exported skill catalog, not from guesswork. Use this
when porting Vergil's moveset to another runtime, or when judging whether a "missing move" is a
design gap, an animation gap or an implementation bug.

Placeholders: `<PROJECT_DATA>` = folder holding the normalised manifest.

# 1. Source of truth

Two exported JSON files drive everything (Unity-side dumps from the reference implementation):

- skill catalog — 68 entries: `skill_code`, `name`, `english_name`, `action_id`, `category`,
  `command`, `availability`, `input_summary`, `release_condition`, `note`.
- ground/air limits — `action_id → {requires_ground, requires_air}` for the movement and combat
  actions.

Normalise once into a single manifest (`<PROJECT_DATA>/vergil_actions.json`) and merge the two by
`action_id`. Flatten Unity enum reprs such as `<VergilActionCommand.MOVE: 1>` into plain names, or
every consumer downstream inherits a Unity dependency.

Availability values are meaningful and must be preserved:

| value | meaning |
|---|---|
| `SYSTEM_HANDLED` | not an animation move (camera, lock-on, orbs) — exclude from move coverage |
| `IMPLEMENTED` | has an action and is expected to work |
| `MISSING_ANIMATION` | the reference project itself has no clip — do not "implement" it |

Observed counts on the reference dump: 68 total = 15 `SYSTEM_HANDLED` + 48 `IMPLEMENTED` +
5 `MISSING_ANIMATION`.

# 2. Timings (project-adapted values)

| window | value |
|---|---|
| fast tap | `< 0.28 s` |
| pause | `[0.28, 0.72] s` |
| hold / charge | `>= 0.35 s` |
| dual key | `<= 0.08 s` between attack and trick |
| back->forward | release back, forward within `0.35 s` |
| forward->skill key | `<= 0.30 s` |
| doppelganger short press | `< 0.35 s` |

Combo branching is decided by the gap between the **cancel window opening** and the press, not by the
raw press-to-press interval. A model that measures press-to-press will mis-branch every combo whose
cancel window does not open at t=0.

# 3. Rule matrix (action ids as exported)

Ground, no direction:

| input | yamato | beowulf | mirage edge |
|---|---|---|---|
| attack (fresh) | `Yamato.ComboA.1` (1000) | `Beowulf.ComboA.1` (1150) | `MirageEdge.ComboA.1` (1300) |
| fast follow-up | `Yamato.ComboB.1` (1010) | `Beowulf.ComboB.1` (1160) | `MirageEdge.ComboB.1` (1310) |
| paused follow-up | combo A continues (1000) | combo A continues | combo A continues |
| hold release | `Yamato.JudgmentCut` (1050) | none in catalog | `MirageEdge.RoundTrip` (1320) |

Air, no direction: `Yamato.AirAttack.AerialRaveA.1` (1030) / `Beowulf.AirAttack.Starfall` (1170) /
`MirageEdge.AirAttack.HelmBreaker` (1330); fast follow-up switches to the `B.1`/`2` variant.

Lock-on direction moves:

| input | yamato | beowulf | mirage edge |
|---|---|---|---|
| lock + forward | `RapidSlash` (1060) | `LunarPhase` (1190) | `Stinger` (1350) |
| lock + back | `UpperSlash` (1080) | `BeastUppercut` (1210) | `HighTime` (1380) |
| lock + back->forward | `Heavy.SpaceSlash` (1120) | `Kick13` (1250) | `Heavy.Drive` (1390) |
| lock + back + hold release | `UpperSlash2` (1090) | `RisingDragon` (1220) / `DragonBreaker` (1230) at 0.35 / 0.8 | none |
| lock + forward + hold release | none | none | `OverDrive` (1400) |
| lock + forward + attack + trick (<=0.08 s) | `JudgmentCutEnd` (1100) | `Heavy.Inferno` (1260) | `DeepStinger` (1410) |
| air, lock + back | `AerialCleave` (1110) | `Starfall` base | `HelmBreaker` base |

Dual-key finishers additionally require **concentration >= 2** and either an active devil trigger or a
full gauge; success spends 2 concentration and, if not already transformed, empties the gauge.

Trick (`Common.Trick.*`): no direction -> `Up` (0170); direction only -> `Dodge` (0180);
lock + forward -> `Air` (0150); lock + back->forward -> `Down` (0190); grim anchor -> `Grim` (0160).

Summoned swords: tap -> `Basic` (1450); hold >= 0.35 s -> `Spiral` (1480);
lock + back->forward + hold -> `Blistering` (1500); lock + back + hold -> `Storm` (1490).

Resources: doppelganger needs concentration >= 3, costs 1 on activation and 1/s while active, and
switches off at zero. Guard needs ground + concentration >= 1, costs 0.1 per successful absorb,
scales incoming frontal damage to 20%, and cannot interrupt hit-stun.

# 4. Non-obvious semantics that break naive ports

1. **Dual-key order is free.** `JudgmentCutEnd` can be entered attack-then-trick or trick-then-attack.
   If the first key already started an action, the second key must *upgrade* it inside the 0.08 s
   window. Resolving only on the second press loses an entire move class.
2. **The back->forward gesture is cached, not instantaneous.** It survives while a skill key is being
   held, so a 0.4 s charge release still counts. Clear it on use, on unlock, on hit, or on a new
   direction input — never on a short timer that expires under a held key.
3. **Charging does not require an idle state.** Holding attack through the normal swing arms the
   charge-release move; requiring `action == none` makes 1050/1320 unreachable.
4. **Direction is lock-relative.** Forward means "towards target", not W. With the target on screen
   right, back->forward is A->D, not S->W.
5. **0160 Grim Trick outranks the ordinary trick family.** It requires a locked `GrimTrickAnchor`
   inside 1200 cm; the model carries `grim_anchor_active` / `grim_anchor_dist` and the UE port the
   equivalent `bGrimAnchorAvailable` / `GrimAnchorDistance`. Without an anchor, the same input falls
   through to Up / Air / Dodge / Down.
5. **One doppelganger.** Entries 0140 and 1570 are two catalog rows for the same function; never
   spawn two instances.
6. **Guard is not a hit reaction.** It must be entered before the hit lands; the catalog wording
   "after being hit" is wrong.

# 5. Coverage discipline

Keep two separate counts and never merge them:

- **resolvable by the core** — every catalog `IMPLEMENTED` move whose input gesture reaches its
  action id. Reference dump: 46 / 53 (48 `IMPLEMENTED` + a few `SYSTEM_HANDLED` overlaps resolved
  inline).
- **verified by tests** — moves with a test that asserts the exact `action_id` for the documented
  input sequence. Coverage without an asserting test is not coverage.

Measured on the reference dump after the gates in section 7 and the derives in section 8 were added:
**48 / 53 resolvable, 45 asserting tests**. The only unresolved rows are the five
`MISSING_ANIMATION` ones (three taunts, Sin Devil Trigger, World of V) which the reference project
itself has no clips for. Do not "finish" those without new animation data.

# 7. Upgrade and form gates

Three moves replace a base move once a skill is purchased, one replaces it only inside the
devil-trigger form. Model them as slots, never as edit-in-place action ids:

| base | replacement | gate |
|---|---|---|
| `MirageEdge.Stinger` (1350) | `MirageEdge.Stinger2` (1360) | learned 1360 |
| `MirageEdge.AirAttack.HelmBreaker` (1330) | `...HelmBreaker2` (1340) | learned 1340 |
| `Beowulf.AirAttack.Starfall` (1170) | `...Starfall2` (1180) | learned 1180 |
| `Beowulf.LunarPhase` (1190) | `Beowulf.LunarPhase2` (1200) | devil-trigger **form** active |

A full gauge is not the form: the catalog is explicit that "满槽不等于已变身", so a full gauge must not
unlock 1200. Both the learned-skill and form gates live in the data row, not in code branches.

# 8. Hit-derived follow-ups

`Yamato.RapidSlash` (1060) → `Yamato.RisingStar` (1070) and `MirageEdge.Stinger` (1350) →
`MirageEdge.MillionStab` (1370) need three conditions together: the dash actually connected, the
attack key is still held, and at least 0.25 s has passed since the hit. A derive resolved on press
alone fires on whiffed dashes; a derive resolved on action end alone cannot be chained.

# 9. Hit reaction versus guard

- A guard absorbs only **frontal** damage, costs 0.1 concentration per hit, and scales the damage to
  20%. It must already be active; it does not interrupt hit-stun.
- Any other incoming hit cuts the current action, clears the cached back->forward gesture and the
  charge arming, and starts a 0.4 s stun during which input is ignored. Forgetting the gesture reset
  is the classic cause of "a move fires by itself after I get hit".

# 10. Porting the model to Unreal

The portable structure that worked:

```
Source/<Module>/Public/VergilActionTypes.h        enums + FVergilActionRow + FVergilActionInstance
Source/<Module>/Public/VergilActionComponent.h    input API, resources, tuning, delegates
Source/<Module>/Private/VergilActionComponent.cpp resolver, gestures, hit reaction
<Data>/vergil_action_slots.csv                     (weapon, slot) -> action id, imported as UDataTable
```

Rules that keep the port honest:

1. **Resolve slots, not action ids.** The resolver asks for `(weapon, slot)`; a table row decides which
   action id currently occupies that slot. Upgrades then cost one data row instead of a code branch.
2. **Generate the table from the model**, never by hand. The generator reads the same dictionaries the
   tested model uses, so the UE table cannot drift from the tests.
3. **Keep the same constant names and values** as the model (`FastTapWindow`, `HoldThreshold`,
   `DualKeyWindow`, ...) so a diff reads as a diff of behaviour, not of vocabulary.
4. **Re-run the model's test table against the port** before trusting it. A port that is only eyeballed
   in-editor has no regression signal; that is how dual-key order and the cached forward gesture get
   lost in the first refactor.
5. Compiled status is a separate claim from ported status. If the target machine cannot build (for
   example a Windows Smart App Control policy), say "ported, not compiled" explicitly, and keep the
   model as the only executable evidence.

# 6. Porting rule

Build the behaviour model once in a runnable language, prove it with table-driven tests, then port it
and re-run the **same** table against the port. The runnable model is the oracle; a port that is only
eyeballed in-editor cannot be regression-tested and will drift on the first refactor.
