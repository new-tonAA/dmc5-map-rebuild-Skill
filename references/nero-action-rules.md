# Nero action system — grounded inventory versus modelled rules

Nero is the first gameplay target for the UE build. This note separates what the shared data
actually proves from what is a model, because the two have different confidence and different fixes.

# 1. What is grounded

Parsed from the delivered Unity export notes for Nero's full animation package:

| fact | value |
|---|---|
| clips | 601 (deduplicated from 670 native records / 606 playable MOTs) |
| groups | 22 |
| skeleton | 389 bones, 21 meshes |
| frame rate | 60 fps |
| root motion bone | `root` |
| rig | Unity Generic (`animationType: 2`), Avatar Definition = Create From This Model for the model, Copy From Other Avatar for the 601 clips |

Group inventory by role (clips in brackets):

- locomotion / common: Basic (66), Movement (63), Strafe (36)
- Red Queen: Red Queen (49), Red Queen Skill (53)
- Blue Rose: Blue Rose (29), DLC Sweet Surrender (2)
- Devil Bringer: Buster (8), Enemy Catch (2), Devil Arms (5)
- Devil Breaker: Reinforced (36), Rocket (31), Shockwave (25), GT4 (17), Jabara (17), Drill (13),
  Quicksilver (6), DLC Mega Buster (27), Gauntlet (37)
- Devil Trigger: Special (28)
- hit reactions: Damage (42)
- cinematic: Event (9)

Group totals add to exactly 601 — use that as the checksum when re-parsing the document.

**A group name containing digits (`DevilBreakerGT4`) silently drops out of a naive
`[A-Za-z]+` table parser and takes 17 clips with it.** Match `[A-Za-z0-9_]+` and assert the sum.

# 2. What is NOT grounded

The per-move manifest (`Nero_Generic_All_Animation_Manifest.csv`) that maps clip names, frame ranges,
root-motion flags and categories was **not** part of the shared data. Consequences:

- Do not present any action id starting with `Nero.` as an original clip name. Those ids are
  project-local placeholders until the manifest is available.
- Do not borrow per-move frame data from a Vergil dump and apply it to Nero. The source-data dumps in
  the same shared tree (`pl0800_yamato.*`, `pl0800_beowulf.*`, `pl0800_forceedge.*`,
  `pl0800-colliders.json`, `motlist.85`) are `pl0800` = Vergil. Nero is `pl0000`, and his true-devil
  form is a separate character resource (`pl0010_nero_majin`).
- When frame data does arrive, it replaces the PROVISIONAL block only; the rule structure below should
  not need to change.

# 3. Rule model (canonical DMC5 Nero mechanics)

| input | rule | result |
|---|---|---|
| attack, ground | tap chain | 4-stage combo; stage advances only on a follow-up inside the fast window |
| attack, ground, pause after stage >= 2 | pause branch | dedicated pause move, not stage 3 |
| attack, air | tap chain | up to 3 air stages |
| exceed, during a swing | rev timing | bank +1 level; pressing in the final MAX-Act window banks 3 |
| attack with levels banked | spend | each swing consumes exactly one level |
| gun tap | shot | single shot |
| gun hold | colour up | charge steps at 0.30 / 0.60 / 0.90 s |
| bringer, lock, target beyond melee but inside pull range | snatch | pull the target |
| bringer, target inside melee range | buster | melee grab |
| bringer held at melee range | buster hold | heavy variant |
| breaker press | use | arm fires, arm is kept |
| breaker hold | break age | arm is **destroyed**; the slot becomes empty until a new arm is picked up |
| dodge + direction + incoming attack | table hopper | hop with a counter window, not a plain dodge |
| dodge + direction, nothing incoming | dodge | no counter window |
| jump, airborne, enemy in range | enemy step | takes priority over the second jump |
| jump, airborne, no enemy | air hike | exactly one per airtime |
| devil trigger | activation | requires a full gauge, then drains until empty |

# 4. Provisional windows (replace with frame data, do not tune by feel)

| constant | value | meaning |
|---|---|---|
| `FAST_TAP` | 0.28 s | follow-up window for the next combo stage |
| `PAUSE_MIN` / `PAUSE_MAX` | 0.28 / 0.72 s | pause branch window |
| `HOLD` | 0.35 s | generic hold variant |
| `EX_WINDOW` | 0.12 s | rev accepted this close to the swing end |
| `MAX_ACT_WINDOW` | 0.05 s | tightest rev window |
| `BREAK_AGE_HOLD` | 0.35 s | hold before Break Age |
| `CHARGE_STEP` | 0.30 s | Blue Rose colour-up step |
| `BUSTER_RANGE` / `SNATCH_RANGE` | 220 / 1200 cm | Devil Bringer reach |
| `ACTION_DURATION` / `CANCEL_OPEN` | 0.60 / 0.22 s | placeholder clip length and cancel point |

These live in one block so a single edit retargets every rule.

# 5. Porting

Use the same structure as the Vergil port: a runnable model with a table-driven test suite as the
oracle, then a UE component that resolves `(weapon/arm, slot)` through a data table generated from the
model. Two Nero-specific rules that are easy to get wrong:

1. **Break Age destroys the arm.** Model the arm slot as state that becomes empty, not as a flag; the
   input must then be a no-op until a new arm is equipped.
2. **Table Hopper is not a dodge with a different name.** It requires an incoming attack; without one
   the same input must produce the ordinary dodge, otherwise the counter window is free.

# 6. Move variants and arm economy

The model now resolves the following canonical families (each with a test that asserts the exact
action id):

- Red Queen ground: 4-stage chain, pause branch, `Streak` (lock+fwd), `HardWay` (lock+back),
  `Shuffle` (lock+back->forward); air: 3 stages, `RouletteSpin`, `Calibur` / `Payline`
  (forward, selected by reach), `Split` (back), `DoubleDown` (back->forward).
- **Exceed and devil-trigger variants are generated, not authored one by one.** One banked level
  adds `Ex` to the Red Queen action id; devil-trigger form adds `DT` ahead of it, so the combined
  form is `DTEx...`. A swing consumes exactly one level and sets `last_attack_ex`.
- Devil Bringer: ground `Buster` / `BusterHold` / `Snatch` / whiff; air `AirBuster` /
  `AirBusterHold` / `AirSnatch`; `Buster Arm` extends grab reach; DT has its own buster hold.
- Devil Breaker: press = arm use, hold = Break Age. The arm has **durability**; exhausting it breaks
  the arm the same way. Breaking removes the arm from the inventory and auto-equips the next one;
  an empty inventory means the breaker input is a no-op. Inventory cycling is explicit.
- Test count on the reference model: **53 assertions**; the UE port is kept in sync through the
  generated arm table and the static declaration/definition check.

Cross-layer drift is caught by `gameplay/tools/check_rule_parity.py`, which extracts every action id
the Python models can produce and asks whether it appears in a generated table or in the C++ port.
On its first run it found real drift, not cosmetic differences:

- directional Red Queen moves (`Streak`, `HardWay`, `Shuffle`, `Split`, `DoubleDown`, `Calibur`,
  `Payline`, `RouletteSpin`, `Pause`) existed in the model but had no C++ resolver branch;
- the summoned-sword families were swapped in C++ (`HeavyRain` was missing and `Blistering` was
  mapped to the back->forward gesture);
- the three resource pools had been conflated in the C++ port (`DemonGauge` was missing).

After fixing them the checker reports all 87 ids covered (40 in tables, 46 literal in C++, one
no unresolved ids after `Common.Trick.Grim` was implemented through the GrimAnchor state). The checker
deliberately prints `UNRESOLVED` instead of hiding exceptions, and it only proves id parity — not
compilation, not behavioural equivalence.

Additional PROVISIONAL families added later, each with an asserting test but **no confirmed clip**:
`HighRoller` (held lock+back attack), `Rainstorm` (air gun), `BusterHeavy` (brute/boss buster),
`SnatchHold` (held snatch), and `Common.Taunt`. Their ids and input mappings are model choices, not
dumped facts; they must be re-checked against the manifest before being shipped.

Model ids covered after this batch: **92** (40 in generated tables, 51 literal in C++, one explicit
unresolved ids). Behaviour tests: **58 Nero assertions**, **49 Vergil assertions** (the extra one is
the Grim Trick anchor case).

**This is still not "all of Nero".** The per-move manifest is missing, so these id strings are
project-local and the input-to-move mapping for several documented moves (e.g. High Roller,
Fist Buster's enemy-specific variations, taunts and DT-only set pieces) has not been grounded. Claim
coverage of a family, not of the entire character, until the manifest or frame data is supplied.
