---
name: vea-video-generate
description: Prepare original prompt-to-video shots for an authorized generator.
license: MIT
---

# Video Generate

1. Lock aspect ratio, duration, permitted assets and a per-shot cost ceiling. Require explicit authorization before any paid render.

2. For each shot specify the subject, motion, lens, setting, end frame and constraints. Maintain a continuity sheet across prompts.

3. Test one low-cost shot if authorized. Record exact settings and any available seed. Compare geometry, text and transitions against the board.

4. Reject inconsistent frames or return a local animation fallback. Clearly separate prompts from media actually rendered.

**Hand off** the generated sequence, any unresolved constraints and the checks actually completed. Keep source files intact.
