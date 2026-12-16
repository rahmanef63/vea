---
name: vea-video-motion
description: Choreograph motion graphics around a sequence of visual beats.
license: MIT
---

# Video Motion

1. For each object identify purpose, start state, end state and hold time. Let primary movement finish before a competing label enters.

2. Mark anticipation, acceleration, settle and readable hold in frames. Match position and velocity across connected shots.

3. Plot parent and child transforms separately. Keep anchor points stable and provide a reduced-motion alternative where needed.

4. Preview at full speed and scrub boundary frames. Flag unreadable holds, jumps and occlusion before code generation.

**Hand off** the motion timeline, any unresolved constraints and the checks actually completed. Keep source files intact.

## Separate movement from reading time

Record entry, settle, hold and exit in frames. Assign one visual task to each interval. A label becomes readable only after it stops moving and clears competing layers. Show how simultaneous motions direct attention.

**Check the result.** Compare three samples on both sides of the cut. Matching position alone can conceal a velocity jump. For a reduced-motion alternative preserve the information order with discrete states.
