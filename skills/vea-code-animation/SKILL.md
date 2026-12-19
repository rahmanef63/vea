---
name: vea-code-animation
description: Implement frame-addressable animation from motion and asset specifications.
license: MIT
---

# Code Animation

**Inputs.** Scene geometry, timing, frame rate and required end pose.

1. Use time = integer frame / fps. Pin randomness, fonts and asset versions. Never accumulate frame deltas.

2. Express transforms as functions of frame index. Interpolate each property between explicit endpoints. Clamp progress and handle a zero-duration cut separately.

3. Render the same frame twice from a cold start. Compare the results, then inspect first, last and transition frames for drift, clipping and broken hierarchy.

4. Export the sequence with frame rate, dimensions and frame count. State missing renderer dependencies clearly.

Loop two seconds at 24 fps over frames 0–47. Compare 48 to 0 separately to avoid a duplicate frame.

**Deliver** the rendered sequence. Keep originals. List checks run and gaps.

## Make seeking reproducible

Define a frame evaluator that can reconstruct every property without prior draws. Resolve nested transforms from parent to child. Freeze asset readiness and random seeds. Compare a direct seek with a sequential render at the same time.

**Check the result.** Sample the frame before a cut, the cut itself and the next frame. If positions match but the object jerks, inspect anchor and velocity continuity. Store the first divergent frame with the renderer version.
