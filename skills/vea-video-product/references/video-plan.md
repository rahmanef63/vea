# Check a video plan before rendering

Use `vea validate plan.json --format video-plan` on this six-second example. You can pipe JSON to `vea validate - --format video-plan`. Choose the output aspect(s) in the brief.

~~~json
{
  "fps": 30, "frames": 180, "pace": "fast-demo",
  "scenes": [
    {"start": 0, "end": 90, "interaction": [10, 18, 24, 35]},
    {"start": 90, "end": 180}
  ],
  "changes": [24, 35, 100],
  "voice": [[10, 72], [102, 171]],
  "captions": [[10, 72], [102, 171]],
  "sfx": [24],
  "layouts": {
    "16:9": {
      "safe": [50, 80, 950, 920],
      "boxes": [[0, 180, 100, 160, 900, 690], [10, 72, 150, 720, 850, 870], [102, 171, 150, 720, 850, 870]]
    },
    "9:16": {
      "safe": [80, 120, 920, 830],
      "boxes": [[0, 180, 100, 220, 900, 580], [10, 72, 100, 610, 900, 820], [102, 171, 100, 610, 900, 820]]
    }
  }
}
~~~

Use integer frames, a constant integer rate of 1–240 fps and a timeline up to 24 hours. A span includes its start and excludes its end. Round cumulative boundaries once. The scenes must cover the timeline exactly. The optional interaction lists four increasing frame numbers for settled camera, pointer arrival, click and visible response.

List visible changes in order across the whole timeline. Only count a cut if it changes the focal state. The optional fast-demo policy rejects any gap over three seconds, including the leading and trailing holds. Choose `standard` for ordinary explainers and justified reading, accessibility or process holds. Explain the choice in the shot ledger.

Supply one or both layouts. Measure projected rectangles after camera moves. Use left, top, right and bottom in thousandths of the corresponding frame dimension. Prefix each protected box with start and end frames. Use separate spans if positions change. List only areas that must remain clear of one another, such as important controls and captions. Edges may touch. Choose your own safe area from the delivery surface.

Optional voice and caption tracks contain ordered, disjoint spans per track. Sound effects use increasing frame numbers. The checker allows 512 scenes, 512 boxes per layout and 4096 entries per cue or change list.

A pass describes your plan. Inspect the export separately for missing actions, freezes, text size and contrast, reading time, voice consent, sync, ducking and peak level. The checker cannot see pixels, hear audio, verify rights or decide whether the supplied cues are truthful.
