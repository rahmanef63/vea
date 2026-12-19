---
name: vea-video-generate
description: Prepare original prompt-to-video shots for an authorized generator.
license: MIT
---

# Video Generate

**Inputs.** Authorized tool, starting reference, action, camera, end frame and spending limit.

1. Lock aspect ratio, duration, permitted assets and a per-shot cost ceiling. Require explicit authorization before any paid render.

2. For each shot specify the subject, motion, lens, setting, end frame and constraints. Maintain a continuity sheet across prompts.

3. Test one low-cost shot if authorized. Record exact settings and any available seed. Compare geometry, text and transitions against the board.

4. Reject inconsistent frames or return a local animation fallback. Clearly separate prompts from media actually rendered.

For an approved still, describe motion positively. Example shot — a slow push toward the cup as steam rises, ending on the handle. Specify audio separately only if requested and supported.

**Hand off** a shot prompt for review. Supply a rendered sequence only when authorized and actually produced.

## Review one shot before scaling

Break the treatment into shots with a single principal movement and a testable end state. Give recurrent objects a stable identity and a continuity reference. Track approved spend, generated duration and usable seconds separately.

**Check the result.** If the first approved trial changes the product label, keep the product layer from approved assets and isolate the generated background. A second generation is a new cost decision if it exceeds authorization.
