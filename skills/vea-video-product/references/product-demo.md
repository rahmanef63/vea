# Video Demo Product: from launch story to proved UI

Use this recipe for a short, moving product launch, not a slide deck. The generic example below is fictional. Keep the real interface revision and evidence separate from the illustrative timeline.

## Optional guided brief

Use this longer reference only for planning or review. A creative brief can stop at audience, difficulty, verified outcome, format and permissions. Start with the user's problem. If the opening could advertise a prop instead, replace it with the real decision. Give the example only enough time to prove that decision.

Compare the same task, facts, actions, device and viewport. Show what became easier and what changed in the visual hierarchy. Label a mockup as illustrative. A review or proposed update is distinct from publication. Demonstrate a fresh read of the published revision before claiming an update reached the user.

### Example request

> Make a product demo for [audience] about [one real problem]. Show an attempt, the obstacle, the product action, its observable result, a follow-up obstacle and solution, then one usable next action. For every claim capture evidence from the matching build or clearly label a fixture or concept. Design around a continuous focal point, deliberate camera movement and visible cursor contact. Use approved media only. Preserve approved narration, and adapt timing per language. Supply a film, editable source, cue ledger and export QA, without private data.

## Build evidence first

1. Pin the revision, viewport, fonts, frame rate, random seed and approved asset versions. Capture a real control before action, its contact event and the changed output. A decorative character or a simulated response is not proof of product behavior. Cut or label unsupported claims.
2. Choose one focal point per beat; carry the same visual identity between film and runtime rather than inventing another mascot or control. When a character represents running jobs, map each object to an observed active ID, not a decorative count. Show completion/removal, disconnection and unknown states distinctly. Do not suggest a live connection from motion alone.
3. Build the shot ledger before rendering. Each row needs: half-open frame range, story question, required evidence, source revision/component or recording timestamp, camera settlement, cursor arrival/contact/response, action/result, claim scope, platform crop, caption and relevant audio cue. Preserve source captures and edit decisions. Handle unavailable evidence explicitly.
4. Preserve approved narration takes. Place cuts from the measured waveform of each locale, not translated text length or sped-up speech. If audio is part of the brief, use authorized existing assets; verify that contact effects and optional background do not compete with narration. Never infer that a silent export has voiceover.
5. Use the existing plan validator for declared timing and protected rectangles; see [video-plan.md](video-plan.md). Select fast-demo only when appropriate. Every motion marker must correspond to a meaningful focal change; justify intentional reading or accessibility holds using standard pace. Keep camera movement distinct from target motion and leave a visible result after contact.

## Fictional 30-second portrait ledger

A fictional file organizer helps one person find a file. These are example shot instructions, not observations about a real implementation.

| Frames (30 fps) | Story/action | Proof required |
|---|---|---|
| [0,120) | Hook: find a file fast | Initial list and search goal |
| [120,250) | Manual attempt, obstacle | Demonstrate the ambiguous search result |
| [250,390) | Use a filter | Camera settles 265, pointer 278, contact 290, filtered result 315 |
| [390,540) | Read and verify | Show what changed; preserve label and result |
| [540,750) | Another constraint: select a folder | Camera settles 550, pointer 570, contact 590, folder result 618 |
| [750,900) | Close with one action | Show an available action, not a fictional endorsement |

Save this illustrative coordinate/timing fixture as `demo.json`, then run `vea validate demo.json --format video-plan`. All declared boxes and cues must be replaced by measurements for a real render; the numbers below only exercise the existing plan schema.

~~~json
{
  "fps": 30, "frames": 900, "pace": "fast-demo",
  "scenes": [
    {"start": 0, "end": 120},
    {"start": 120, "end": 250},
    {"start": 250, "end": 390, "interaction": [265, 278, 290, 315]},
    {"start": 390, "end": 540},
    {"start": 540, "end": 750, "interaction": [550, 570, 590, 618]},
    {"start": 750, "end": 900}
  ],
  "changes": [60, 120, 185, 250, 290, 315, 390, 465, 540, 590, 618, 690, 750, 825],
  "voice": [[15,105], [132,232], [250,340], [405,508], [550,722], [780,880]],
  "captions": [[15,105], [132,232], [250,340], [405,508], [550,722], [780,880]],
  "sfx": [290, 590],
  "layouts": {
    "9:16": {
      "safe": [80, 100, 920, 840],
      "boxes": [
        [250,390,100,200,900,600],
        [540,750,100,200,900,600],
        [15,105,100,650,900,820],
        [132,232,100,650,900,820],
        [250,340,100,650,900,820],
        [405,508,100,650,900,820],
        [550,722,100,650,900,820],
        [780,880,100,650,900,820]
      ]
    }
  }
}
~~~

## Check the source and the export, cut by cut

Create a comparison matrix for each cut and contact: timecode/frame, source component or captured state, reference frame, candidate frame, visible difference, verdict. Include frames immediately before/at/after each cut and contact, peak zoom, transition extrema, narrowest crop and any measured static gap. Film poses and lighting can inspire a live icon; the icon must still obey actual state changes. Rendered pixels and actual UI behavior are separate acceptance gates. A storyboard or validator receipt alone proves neither.

Deliver the editable project, shot ledger, pinned revision and rendered master where a renderer is available. For mobile sharing, test the actual exported file on a phone, including normal-speed playback, seek, full visible result and audible first/last words in stereo and mono when applicable. Use supported format settings such as H.264 4:2:0, AAC and fast-start where appropriate. If a provider, asset, device or renderer is unavailable, report that gap and label the result as plan-only. Do not present fixture results as live or imply required audio exists without listening.
