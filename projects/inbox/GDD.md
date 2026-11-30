# OUTRUNNER // ECHOES OF AETHEL

**Genre:** Cinematic Vector-Polygon Adventure Platformer (*Another World* + *Prince of Persia* + *Canabalt*)
**Engine Type:** CANVAS_2D

## 1. Executive Vision & Aesthetic Direction
*OUTRUNNER // ECHOES OF AETHEL* fuses the atmospheric flat-shaded polygonal world-building of Éric Chahi's *Another World*, the fluid rotoscoped skeletal acrobatics of Jordan Mechner's *Prince of Persia*, and the high-velocity single-button momentum of *Canabalt*.
Framed in a `2.35:1` widescreen cinematic letterbox (`y: 0..48` and `y: 552..600`), the player sprints across crumbling brutalist citadels, leaps through shattering cyan glass atrium windows, mantles up precarious monolith ledges, rolls beneath sweeping security lasers, and outruns orbital pursuit beams across an alien twilight skyline.

## 2. Core Kinematic & Control Laws (Buttery-Smooth 60 FPS Feel)
1. **Effortless Single-Button Primary Flow (`[SPACE]`, `[W / UP]`, or `Left-Click`):**
   - **Variable-Height Leap:** Tap for a low tactical hop over floor hazards; hold for a soaring *Prince of Persia* arc across massive chasms.
   - **Coyote Time (`0.12s`) & Input Buffering (`0.14s`):** Guarantees zero dropped jumps at high speed when leaping off building edges or pressing jump just before touchdown.
   - **Automatic Contextual Ledge-Mantle:** Catching the upper lip (`28px` tolerance) of any brutalist rooftop automatically triggers a fluid `LEDGE_MANTLE` climb-up animation and preserves forward run momentum.
2. **Acrobatic Tuck-Roll (`[S / DOWN]` or `[SHIFT / E]`):**
   - Executes a tucked 360-degree acrobatic somersault (`ROLL` pose) that slips cleanly beneath low security bulkheads/laser beams and absorbs high-altitude landing shock.
3. **Standardized 12-Joint Rotoscoped Rig (`StudioEngine.Assets.drawArticulatedRunner`):**
   - Renders the protagonist with full forward-kinematic limb articulation (head, leaning torso, upper/lower arms, thighs, calves, feet) and a 7-node Verlet physics scarf trailing in the wind.

## 3. Production Roadmap & Milestone Deliverables

### Milestone v0.1.0: Rotoscoped Skeletal Runner, Coyote-Time Single-Button Flow & Chahi Parallax Polygons
- **[Gameplay]** Auto-accelerating kinematic platformer physics (`vx`, `vy`, gravity, variable jump cut, `0.12s` Coyote Time, `0.14s` Jump Buffer, automatic Ledge-Mantle on rooftop lips, and `[DOWN/SHIFT]` acrobatic Tuck-Roll) across procedural brutalist rooftops and chasms.
- **[Aesthetics]** 12-joint rotoscoped skeletal runner (`StudioEngine.Assets.drawArticulatedRunner`) with Verlet flowing scarf, 4 layers of flat-shaded *Another World* polygonal parallax backdrops (`drawChahiPolygon`), shattering glass atrium windows at building entry/exit edges, and flocks of geometric birds that scatter when startled.
- **[UI_UX]** `2.35:1` Widescreen Cinematic Letterbox bars (`y: 0..48` and `y: 552..600`) housing clean telemetry (`DISTANCE`, `SPEED`, `SHATTER STREAK`) and a diegetic foot-spark indicator when Coyote Time / Vault is active.

### Milestone v0.2.0: Seismic Collapsing Viaducts, Security Laser Bulkheads & Cinematic Camera Director
- **[Level]** Procedural set-piece choreographer sequencing *Shattering Glass Atriums*, *Seismic Collapsing Bridges* (segments that fracture and drop with dust plumes under the runner's weight), and *Laser Security Bulkheads* (requiring a timed `[DOWN/SHIFT]` tuck-roll or precision hop).
- **[Aesthetics]** Dynamic Cinematic Camera Director: velocity-driven lookahead framing, subtle vertical elevation tracking, brief `0.45x` slow-motion dramatic impact frames when crashing through glass windows, and polygonal debris physics.
- **[Systems]** Kinetic Flow & Adrenaline Multiplier: chaining glass shatters, ledge-mantles, and laser-rolls builds `flowStreak`, boosting top sprint speed and shifting the twilight sky gradient from deep indigo to electric crimson.

### Milestone v0.3.0: Vangelis/Chahi CS-80 Synth Score, Foley Acoustics & Orbital Spotlight Pursuers
- **[Client]** Centralized Web Audio API Cinematic Synthesizer: lush *Another World* / *Blade Runner* detuned sawtooth/triangle CS-80 brass pads, rhythmic pulse bass tied to sprint velocity, crystalline glass-shatter bursts, and concrete footstep foley.
- **[Gameplay]** Background Titan Striders & Orbital Searchlights: sweeping volumetric searchlight cones across the rooftops that lock onto the runner and fire telegraphed orbital lance beams to fracture rooftop segments ahead.
- **[UI_UX]** Diegetic volumetric searchlight refraction and floor target lines that telegraph orbital strikes purely in world-space without any text overlays.

### Milestone v0.4.0: Dimensional Rift Gates (Citadel -> Alien Badlands -> Core) & Hardlight Swing-Tethers
- **[Level]** Shimmering *Another World* vertical portal rifts at every `400m` milestone: leaping through a rift seamlessly morphs the polygonal architecture, sky palette, and terrain between the **Brutalist Citadel**, **Crimson Alien Badlands**, and **Obsidian Reactor Core**.
- **[Gameplay]** Overhead Hardlight Grapple Nodes: holding `[SPACE / CLICK]` while airborne near an overhead energy node latches a cyan hardlight beam, swinging the runner in a fast pendulum arc across mega-chasms.
- **[Aesthetics]** Dimensional flash shockwaves, planar floor reflections inside reactor sectors, and trailing cyan afterimages during pendulum swings.

### Milestone v0.5.0: Containment Break Intro, Escape Pod Finale & Widescreen Telemetry Chronicle
- **[Narrative]** Seamless cinematic opening (`CONTAINMENT BREACH // PRESS [SPACE] TO RUN`) and widescreen post-run **Echoes Chronicle** inside the letterbox frame displaying Distance, Peak Velocity, Windows Shattered, and Top-5 Outrunner Records with instant `[SPACE]` seamless relaunch.
- **[UI_UX]** Widescreen Elevation & Velocity Sparkline Graph drawn inside the post-run Chronicle showing the trajectory of the run's leaps and speed peaks.
- **[Aesthetics]** Dynamic rim-light color grading and slow-motion camera zoom on finale or chasm fall.
