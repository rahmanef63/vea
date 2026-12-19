---
name: vea-video-motion
description: Choreograph motion graphics around a sequence of visual beats.
license: MIT
---

# Video Motion

**Inputs.** Frame rate, start and end poses, easing and reading time.

1. For each object identify purpose, start state, end state and hold time. Let primary movement finish before a competing label enters.

2. Mark anticipation, acceleration, settle and readable hold in frames. Match position and velocity across connected shots.

3. Plot parent and child transforms separately. Fix anchors and offer reduced motion.

4. Preview at full speed and scrub boundary frames. Flag unreadable holds, jumps and occlusion before code generation.

Lock the camera. Compare one subject move and its landing pose with a still of equal duration.

**Deliver** the motion timeline. Keep originals. List checks run and gaps.

## Separate movement from reading time

Record entry, settle, hold and exit in frames. Assign one visual task to each interval. A label becomes readable only after it stops moving and clears competing layers. Show how simultaneous motions direct attention.

**Check the result.** Compare three samples on both sides of the cut. Matching position alone can conceal a velocity jump. For a reduced-motion alternative preserve the information order with discrete states.
