---
name: reincarnation
description: Use when an existing website or app needs a new design direction rather than polish, such as a revamp, fresh concepts or "rombak tampilan". Explores distinct concepts from the product's own world, prototypes one and ports it. Skip small visual fixes, read-only audits and products with nothing live yet.
license: MIT
metadata:
  author: "rahmanef"
  version: "0.1.0-preview.2"
  channel: "experimental"
  status: "experimental-adapted"
  field: "reincarnation"
---

# Reincarnation

**Inputs.** Live site or running build, repository, owner rules, what must survive and who approves the concept.

Give an existing site a new body while its soul survives. The soul is what the product does, its facts and the promises people rely on. The body is layout, type, color, imagery, motion and the path through the page. This guide fixes the process, never the look.

It is an experimental preview. Its effect on finished redesigns has not been measured. For a layout that only needs better order, use vea-design-ui.

1. **Study.** Use the main flow on desktop and mobile. Read the project rules and tests. Write a soul sheet: purpose, visitor, facts, constraints and two or three problems you saw. Mark missing facts. Never fill a gap with an invented number, logo, quote or URL.

2. **Sort.** List what must live: purpose, facts, working URLs, accessibility, legal text and owner rules. Everything else may die, including section order, palette and hero. If only familiarity would break, it may die.

3. **Look outside.** Open five to eight references, most from outside the field. Take one mechanism from each, never a layout or asset. State an award only after confirming it at its source.

4. **Find concepts.** Load [concept exploration](references/concept-exploration.md). Produce at least three concepts that differ in metaphor and in what the visitor does. A new palette on the same page is not a second concept. Describe each by idea, action, type, color and risk.

5. **Choose.** Show rough visuals side by side and recommend one. Pick alone only when the owner handed you the decision. Commit fully, since half a concept beside the old design looks like a mistake.

6. **Prototype.** Build one page with the real content before touching the codebase. Make the central interaction work and help the visitor understand or use the product. Label simulated data. Keep one bold idea and let everything around it stay quiet.

7. **Look, then fix.** Render at 320, 390, 768, 1440 and 1920 px, plus dark mode if the site has one. Operate every control by mouse, touch and keyboard, with reduced motion on. Check overflow, contrast and console errors. Repeat until a full pass finds nothing.

8. **Read the feedback.** "Too similar" or "surprise me" means the concept failed, so return to step 4. "I like it, but" means change only the named part. "I don't understand it" means the metaphor costs too much.

9. **Port.** After approval, rebuild it with the project's own components, data and tokens. Compare it with the prototype at the same sizes. Update tests that described the old look and never weaken them. Keep URLs, titles, analytics and structured data. List unused files instead of deleting them.

**Deliver** the prototype, then the ported page once the concept is approved. Name what a visitor loses as well as gains. Keep originals. List checks run and gaps.

## Reject the interchangeable concept

Put another company's logo on each concept. If nothing feels wrong, the exploration stopped too early. Drop the first idea unless it still wins on the scorecard, because it is usually the category's cliché.

A seed library's site has a centered headline, two buttons and three cards. A darker palette with the same order is polish. A drawer of seed packets sorted by sowing month changes what the visitor does and teaches when to plant.

**Check the result.** Explain the concept in one sentence that fits only this product. Compare the page with the soul sheet line by line. If a price, URL or legal line changed or vanished without approval, the port is not finished.
