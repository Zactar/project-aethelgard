cat << 'EOF' > projects/inbox/GDD.md
# CHADO TACTICS // THE NINE-CLASS TEA CLUB
**Genre:** Cozy Tactical Hex-Grid Roguelite (Turn-Based Strategy / Japanese Tea Ceremony Competition)
**Engine Target:** CANVAS_2D (Studio v10.0 Declarative Multi-Pass Scene Graph)
**Archetype:** tactical_grid

## 1. High Concept & Core Fantasy
Lead an eccentric high-school Japanese Tea Ceremony Club to national championship glory in high-stakes, cozy-yet-cutthroat competitive tea ceremonies. Recruit a procedurally generated squad of schoolgirls—each drawn from one of **9 distinct School Classes (Grades 1–3 × Sections A–C)** that double as their RPG tactical classes—then maneuver them across a sunlit tatami **hex grid** to brew matcha, arrange seasonal wagashi and ikebana, dazzle VIP judges, outscore rival academies, and draft fabulous roguelite tea utensils between rounds.

## 2. Core Gameplay Loop
1. **Squad Roster & Procedural Recruitment:** Each run begins with a procedurally generated starting squad of 3 schoolgirls (randomized Japanese names, uniform ribbon accents, personality quirks, stats: **Poise**, **Steep**, **Swiftness**, **Charm**, and 1 of the 9 Grade/Section RPG classes).
2. **Competitive Tactical Hex-Grid Ceremony (Turn-Based):**
   - **Board:** A sunlit *chashitsu* (tea pavilion) hex grid featuring a central sunken hearth (*Ro*), stone garden lantern hexes, seated VIP Judges along the perimeter with specific tea/harmony cravings, and rival club disruptions (chilly drafts, lukewarm kettles, judge impatience).
   - **Tactical Turn:** Click/select a student on the hex grid to view reachable movement hexes and ability target hexes. Spend Action Points (AP) to **Move**, **Brew/Serve**, or trigger their **Class Ability**, then press **End Turn** to resolve Judge reactions and rival club moves.
   - **Win Condition:** Reach the target **Harmony (Wa)** score (or outscore the rival school) before the ceremony turn limit expires without letting Judge Serenity drop to zero.
3. **Fabulous Prizes (Roguelite Reward Draft):** Winning a round opens a clean Prize Selection modal offering 3 randomized rewards—heirloom tea utensils/relics (e.g., *Golden Chasen Whisk*, *Kintsugi Raku Bowl*, *Sakura Wagashi Box*, *Cast-Iron Tetsubin*, *Scroll of Stillness*) with passive hex/stat synergies, or recruiting a new procedurally generated transfer student from another class.

## 3. The Nine Character Classes (3 Grades × 3 Sections)
- **Class 1-A — Freshman Whisker (Chasen Striker):** High Steep; whips frothy Matcha Aroma bursts that boost adjacent hexes and chain Harmony combos.
- **Class 1-B — Kettle Courier (Kama Runner):** High Swiftness; extended hex movement, ferries hot water from the *Ro* hearth to restore ally AP.
- **Class 1-C — Wagashi Confectioner (Sweets Crafter):** Places seasonal *wagashi* sweet tiles on hexes that soothe Judge impatience and grant bonus Harmony when served nearby.
- **Class 2-A — Ikebana Florist (Arrangement Tactician):** Places floral centerpiece hexes projecting line-of-sight Serenity auras across straight hex lanes.
- **Class 2-B — Shodo Scholar (Calligraphy Strategist):** Inscribes *kakejiku* scroll hexes that redirect Judge cravings or dampen rival club disruption tiles.
- **Class 2-C — Raku Ceramicist (Vessel Guardian):** Shields nearby allies from spill/draft penalties, stabilizes fragile ceramic buffs, and anchors formation bonuses.
- **Class 3-A — Senior Hostess (Teishu Commander):** Commands the central hearth; triggers synchronized multi-student serving chains across adjacent hexes.
- **Class 3-B — Kodo Mystic (Incense Alchemist):** Emits drifting sandalwood/plum incense clouds across a 2-hex radius for compounding Harmony multipliers.
- **Class 3-C — Tea Prodigy (Iemoto Master):** High-AP precision *koicha* (thick tea) ritual delivering massive Judge verdict surges when positioned on sunlit or hearth-adjacent hexes.

## 4. Visual Direction & Cozy Wabi-Sabi Palette
- **Aesthetic Paradigm:** Cozy Sunlit Wabi-Sabi Vector / Modern Papercraft Anime (crisp dark sumi-e ink outlines `#1e1b18`, soft warm parchment highlights, zero harsh neon or dark cyberpunk tropes).
- **Color Palette:**
  - Tatami Mat Base: `#d8ce9e` and `#c7bc8a` (woven hex border `#8c7a56`)
  - Hinoki Wood Frame & Hearth: `#6e4e37` with warm ember glow `#e07a3d`
  - Matcha Emerald Accent: `#528c4e`
  - Sakura Blossom Pink: `#f0a3b5`
  - Vermilion Lacquer Accent: `#c84b31`
  - Parchment Cream UI: `#faf4e4`
- **Procedural Vector Craft:** Cleanly tessellated hex grid with hover/selection highlights, expressive vector schoolgirl tokens with class-colored ribbons and tiny tea utensil silhouettes, gentle rising steam curls, drifting sakura petals, and clear diegetic Judge mood meters.

## 5. Audio Direction (Web Audio API)
- Gentle pentatonic koto/shamisen plucks on hex movement and selection.
- Warm wooden bamboo *shishi-odoshi* click on Turn End.
- Soft whisking/steam foley on tea serving and celebratory harmonic chimes on Judge Harmony combos.

## 6. UI/UX & Controls
- **Controls:** Mouse click / tap to select student, move to highlighted hex, target ability hex, or click compact bottom action buttons (`[1] Move`, `[2] Brew/Serve`, `[3] Class Ability`, `[SPACE / Button] End Turn`).
- **HUD Discipline:** Single slim top parchment/wood ribbon (Round, Turn Counter, Club Harmony vs. Rival Score, Active Student Name/Class/AP) and compact bottom action bar—100% outside the central hex board. Use `_smartCtx` modal routing exclusively for the post-round Fabulous Prize Draft and Round Verdict screens.
EOF