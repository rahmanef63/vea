---
name: vea-code-animation
description: Implement frame-addressable animation from motion and asset specifications.
license: MIT
---

# Code Animation

**Inputs.** Scene geometry, timing, frame rate and required end pose.

1. Set time to integer frame / fps. Pin renderer, fonts and assets. Seed each object consistently across seeks.
2. Interpolate between explicit endpoints, clamp progress and handle zero-duration cuts separately. Resolve parent transforms first.
3. Wait for assets. Project label bounds through the camera at peak zoom and check collisions, including captions, in each target aspect.
4. Export with frame rate, dimensions and frame count. State missing renderer dependencies.

**Deliver** the rendered sequence when available. Keep originals. List checks run and gaps.

## Make seeking reproducible

Derive poses from absolute time. For a two-second loop at 24 fps, export frames 0–47. Compare frame 24 on a cold start, in playback and after seeking back from 47. Compare 48 to 0 separately.

**Check the result.** Sample the frame before a cut, the cut itself and the next frame. If positions match but the object jerks, inspect anchor and velocity continuity. Store the first divergent frame with the renderer version.
