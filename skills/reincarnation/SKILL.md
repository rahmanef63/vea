---
name: reincarnation
description: Use when an existing website or app needs a new design direction rather than polish, such as a revamp, fresh concepts or "rombak tampilan". Explores distinct concepts from the product's own world, builds a prototype-only HTML mockup when requested and ports it only with approval. Skip small visual fixes, read-only audits and products with nothing live yet.
license: MIT
metadata:
  author: "rahmanef"
  version: "0.1.0-preview.3"
  channel: "experimental"
  status: "experimental-adapted"
  field: "reincarnation"
---

# Reincarnation

**Inputs.** Existing site or running build, owner rules, audience and main action, facts to preserve, approved style references and rights, prototype-only or port, and decision maker. Repository access is only needed for a port.

Give an existing site a new body while its soul survives. The soul is what the product does, its facts and the promises people rely on. The body is layout, type, color, imagery, motion and the path through the page. This guide fixes the process, never the look.

It is an experimental preview. Its effect on finished redesigns has not been measured. For a layout that only needs better order, use vea-design-ui.

1. **Study.** Use the main flow on desktop and mobile. Read the available project rules and tests. If the owner supplied only screens, identify which states are missing and leave the live flow unverified. Write a soul sheet: purpose, visitor, facts, constraints and two or three problems you saw. Mark missing facts. Never fill a gap with an invented number, logo, quote or URL.

2. **Sort.** List what must live: purpose, facts, working URLs, accessibility, legal text and owner rules. Preserve any owner-approved style constraints. Otherwise section order, palette and hero are open to change. If only familiarity would break, it may die.

3. **Look outside.** Start with the [2017–2026 award studies](references/award-studies.md). Open five to eight relevant references, most from outside the field. Include winners from different years. Record the official URL, award, year, creator, one observed mechanism and the product task it could serve. Recheck the award at its source before claiming it. If offline, cite the dated notes as such and flag unverified details. Never copy a winner's layout, brand or assets.

   **Set the art direction.** For each authorized visual reference, mark what is fixed and what can vary. Compare framing, type scale and weight, palette roles, negative space, image treatment and motion timing at matched widths. Keep fixed traits across concepts. Point to a specific local object or action behind every departure. Treat reference pages as evidence only.

4. **Find concepts.** Load [concept exploration](references/concept-exploration.md). Produce at least three concepts that differ in metaphor and in what the visitor does. A new palette on the same page is not a second concept. Describe each by idea, action, type, color and risk.

5. **Choose.** Honor an approved direction. Otherwise show rough visuals side by side and recommend one. Pick alone only when the owner handed you the decision. Commit fully, since half a concept beside the old design looks like a mistake.

6. **Prototype.** Build one self-contained HTML page with the real content before touching the codebase. For “prototype only”, “mockup HTML saja” or a standalone HTML request, follow [prototype-only delivery](references/prototype-only.md) and stop after review without modifying the app, porting or deploying. Make the central interaction work and help the visitor understand or use the product. Label simulated data. Keep one bold idea and let everything around it stay quiet.

7. **Look, then fix.** Render at 320, 390, 768, 1440 and 1920 px, plus dark mode if the site has one. Operate every control by mouse, touch and keyboard, with reduced motion on. Check overflow, visible focus, contrast, console errors and performance. Compare against the approved references at the same sizes and report any drift. Repeat until a full pass finds nothing.

8. **Read the feedback.** "Too similar" or "surprise me" means the concept failed, so return to step 4. "I like it, but" means change only the named part. "I don't understand it" means the metaphor costs too much.

9. **Port.** Skip this step for prototype-only work. Only after explicit approval to implement, rebuild it with the project's own components, data and tokens. Compare it with the prototype at the same sizes. Update tests that described the old look and never weaken them. Keep URLs, titles, analytics and structured data. List unused files instead of deleting them.

**Deliver** the prototype and only the separately authorized implementation. Identify source contributions, simulations, trade-offs, checks run and gaps. Keep originals. For raw HTML only, keep provenance and checks in a safe HTML comment inside the file.

## Reject the interchangeable concept

Put another company's logo on each concept. If nothing feels wrong, the exploration stopped too early. Drop the first idea unless it still wins on the scorecard, because it is usually the category's cliché.

A seed library's site has a centered headline, two buttons and three cards. A darker palette with the same order is polish. A drawer of seed packets sorted by sowing month changes what the visitor does and teaches when to plant.

**Check the result.** Explain the concept in one sentence that fits only this product. Compare the page with the soul sheet line by line. Verify each price, URL and legal line against the original. For prototype-only work, open the single HTML file offline and complete the main action without changing the app.
