# Make finished files

**Choose where your data goes.** Use synthetic data in these examples. The public VEA Lab connector embeds the document specification in a link with no built-in expiry. Anyone with that link can recover it. Opening it resends the content to the public service. This differs from the self-hosted server below. For sensitive material, use an approved offline CLI with de-identified inputs and check any separate AI host’s policy before sharing data.

[Home](../README.md) · [Invoice rules](../maker/skills/invoice/SKILL.md) · [Landing page rules](../maker/skills/landing-page/SKILL.md) · [Pitch deck rules](../maker/skills/pitch-deck/SKILL.md)

| You ask for | You get | Code guarantees |
|---|---|---|
| Invoice, tagihan | A4 PDF | Exact totals, valid dates, no overlapping text |
| Landing page | One HTML file without scripts | Working links, readable contrast, escaped text |
| Pitch deck, presentasi | Editable PPTX | Text fits at a fixed size, numbers carry a source |

## Who decides what

Your agent reads the request and writes the content. Everything after that is code. The same content and VEA version produce the same bytes. The agent's wording can still vary between runs.

A file is returned only when all its checks pass. Otherwise the agent gets every problem in one list. Checks cover structure, arithmetic, layout and missing text. They cannot tell whether a claim is true.

## Connect a local agent

No package is needed beyond Python 3.10. Files go to the folder in `--out`.

~~~json
{"mcpServers":{"vea":{"command":"python3","args":["/absolute/path/to/vea/vea.py","mcp","--make","--out","/absolute/path/to/output"]}}}
~~~

| Tool | Purpose |
|---|---|
| `vea_start` | Return the rules, fields and an example for one skill |
| `vea_make` | Check the content, make the file and return its link |
| `vea_revise` | Change parts of an earlier file, such as `{"items[0].quantity": 3}` |
| `vea_agent` | Return one complete [agent](agents.md), such as SEO, for work that is not a file |

## Host it for users who install nothing

~~~sh
docker build -t vea-make .
docker run -d --name vea-make --restart unless-stopped --read-only --cap-drop ALL \
  --security-opt no-new-privileges --memory 512m --cpus 1 --pids-limit 128 \
  -p 127.0.0.1:8787:8787 vea-make --public-url https://make.example
~~~

Users add `https://make.example/mcp` as a connector once. Put an HTTPS proxy in front. The server has no login, so anyone who has the address can make files. It accepts 300 MCP requests per minute from all callers together. Change this with `--per-minute`. One busy caller can use up the limit, so add limits per address at the proxy for wider use.

Run one long-lived process. Files and their contents live in that process, so a serverless platform or several replicas would lose links between requests. A restart removes everything.

- Content is kept in memory for 24 hours by default, up to 256 MiB in total. The oldest files leave first. Change the time with `--ttl-hours`.
- The server writes no request log and no file. Your proxy or host may log addresses, and file links are secret. Turn off path logging for `/f/`.
- A link contains 192 random bits. Anyone with the link can open the file until it expires.
- Generated pages are served without script permission in an isolated origin. Use a separate domain from your main site, because users choose the text and links.

## Add a skill

1. Create `maker/skills/NAME/rules.json` and `example.json`. The rules hold the fields, limits, steps, design values and checks.
2. Add an engine module with `prepare`, `render`, `CHECKS`, `BEFORE`, `filename` and `summary`. Register it in `maker/__init__.py`.
3. Run `python3 build.py`. It writes `SKILL.md`, `schema.json` and the example file, and stops if the rules and the code name different checks.

These three skills are original work. They contain no upstream text or code. Review the license and rewrite the method before adapting a source, as with the [other guides](resources.md).

## What was checked

On 2026-12-21 the examples and larger synthetic variants were opened with Poppler and pypdf, LibreOffice and python-pptx, and Chromium at 320, 390 and 1280 px. The output bytes matched on Python 3.11, 3.12 and 3.13. The official MCP Python client completed start, make, revise and download against a local server. PowerPoint, Keynote, Google Slides and the claude.ai connector were not tested. The briefs are fictional, so these checks say nothing about how well an agent fills the fields for real users.

## Current limits

- PDF text covers Western European letters, which includes Indonesian. Other scripts and emoji are rejected with the exact characters.
- Decks have text, shapes and bar charts. There are no photos, speaker notes or linked chart data.
- Landing pages have no images, forms or checkout.
- The invoice is not a government e-invoice.
