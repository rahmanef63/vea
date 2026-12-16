---
name: vea-audio-sfx
description: Time sound effects to visible actions and preserve intelligibility.
license: MIT
---

# Audio Sfx

1. List allowed sounds, silence requirements and available licensed recordings. Exclude music when unspecified.

2. Anchor each transient to a visible contact frame. Specify start, decay and fade for each cue, leaving room around key speech.

3. Check dialogue separation, unwanted clipping, mono playback and cuts through tails. Compare muted and sound-on versions.

4. Return timecodes and asset provenance. Mark any unmeasured loudness requirement pending.

**Hand off** the sound cue sheet, any unresolved constraints and the checks actually completed. Keep source files intact.

## Spot cues against a locked cut

Use a cue ledger with shot, onset frame, decay end, asset source and intended function. Convert frame indices using the actual sequence rate. Solo the cue, then replay it under speech and across the next cut. For an explicitly silent deliverable omit all audio.

**Check the result.** A hit at frame 72 of a 24 fps sequence belongs at 3 seconds. Recheck after a speed ramp. If the visible contact moved, recalculate from its new frame instead of sliding all cues together.
