"""Build the committed catalog and deterministic, single-entry-point skill archive."""
import hashlib
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo
import maker
import vea
import vea_agents
import vea_prompt
from vea_cases import CASES

MODEL = "ollama-cloud/deepseek-v4.1-flash:1214"
PROFILE = "model-guidance-ollama-cloud-deepseek-v4.1-flash-1214.md"


def build(root):
    assets = {}
    catalog = {}
    def entry(path):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        assets["vea/assets/blobs/" + digest] = data
        # Frozen body fit in VEA Lab 3.2. Reference files retain the prior estimate.
        cost = (218*len(data)+999)//1000 if path.name=="SKILL.md" else (len(data)+2)//3
        return {"sha256": digest, "cost": cost, "path": path.relative_to(root).as_posix()}

    for name in sorted(json.loads((root/'graph.json').read_text())):
        folder = root / "skills" / name
        refs = {p.name: entry(p) for p in sorted((folder/"references").glob("*.md"))}
        row = entry(folder / "SKILL.md")
        content = (folder / "SKILL.md").read_text(encoding="utf8")
        vea_prompt.split_guide(content)
        lines = content.splitlines()
        row["description"] = next(line[13:] for line in lines if line.startswith("description: "))
        row["references"] = refs
        if "fallback-guidance.md" in refs:
            row["fallback"] = ["fallback-guidance.md"]
        if name == "vea-code-frontend":
            row["profiles"] = {MODEL:["raw-file.md"]}
        if name == "concise-output":
            if PROFILE not in refs:
                raise ValueError("Missing profile")
            row["profiles"] = {MODEL:[PROFILE]}
        catalog[name] = row
        for file in ("LICENSE", "NOTICE"):
            if (folder/file).is_file():
                assets[f"vea/legal/{name}/{file}"] = (folder/file).read_bytes()
    team = vea_agents.team()
    vea_agents.check(team, json.loads((root/"graph.json").read_text()))
    # Pages are built from the catalog on disk, so refuse a stale one instead of publishing old text.
    local = json.dumps(catalog, indent=2, sort_keys=True) + "\n"
    portable = json.loads(local)
    for row in portable.values():
        for ref in [row, *row["references"].values()]:
            ref["path"] = "blobs/" + ref["sha256"]
    assets["vea/assets/catalog.json"] = json.dumps(portable, sort_keys=True).encode()
    assets["vea/assets/graph.json"] = (root/"graph.json").read_bytes()
    for mod in ("vea_prompt.py","vea_adapt.py","vea_validate.py","vea_video.py","vea_rank.py","vea_cases.py","vea_engine.py","vea_mcp.py","vea_session.py","vea_agents.py"):
        assets["vea/scripts/"+mod]=(root/mod).read_bytes()
    assets["vea/scripts/vea_cli.py"] = (root/"vea.py").read_bytes()
    assets["vea/SKILL.md"] = (root/"agents/vea/SKILL.md").read_bytes()
    # Generated guides stay out of the archive, which must hold a single SKILL.md. The CLI prints them.
    for path in sorted((root/"maker").rglob("*")):
        if path.suffix in (".py", ".json") and path.name != "schema.json":
            assets["vea/scripts/"+path.relative_to(root).as_posix()] = path.read_bytes()
    for file in ("registry/prompt-sources.json", "docs/prompts.md"):
        assets["vea/"+file] = (root/file).read_bytes()
    for file in ("LICENSE", "NOTICE", "LICENSE-APACHE-2.0"):
        assets["vea/"+file] = (root/file).read_bytes()
    pages = {f"agents/{key}.md": vea_agents.page(key, vea.read_verified, catalog).encode() for key in team}
    pages["agents/index.md"] = vea_agents.index(team).encode()
    assets["vea/assets/agents.json"] = (root/"agents.json").read_bytes()
    assets.update({"vea/assets/"+name: data for name, data in pages.items()})
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as out:
        for name, data in sorted(assets.items()):
            info = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            out.writestr(info, data)
    examples = ['# Worked examples', '', 'These fictional briefs illustrate expected outputs. The CLI prints a plan. Your agent performs and verifies the work. Each example is also available using `vea examples NAME` or the vea_examples MCP tool.', '']
    for key, row in CASES.items():
        examples.extend([f"## {row['title']}", '', row['brief'], '', row['prompt_id'], '',
                         '~~~sh', row['command'], '~~~', '', '**Example output**', '', row['sample'], '',
                         '**Check**', '', row['check'], '', f"[Inspect this plan](https://vea.manef.dev/#planner/{key})", ''])
    made = {}
    for name in maker.rules.names():
        rules, sample = maker.rules.load(name), maker.rules.example(name)
        if rules["name"] != name or set(rules["checks"]) != set(maker.ENGINES[name].CHECKS):
            raise ValueError("Rules and code disagree for " + name)
        here = f"maker/skills/{name}/"
        made[here+"SKILL.md"] = maker.guide(name).encode()
        made[here+"schema.json"] = (json.dumps(maker.rules.schema(rules), indent=2, ensure_ascii=False)+"\n").encode()
        made[here+"example."+rules["output"]["extension"]] = maker.make(name, sample)[0]
    return {**made, **pages, "docs/examples.md":'\n'.join(examples).encode(),"catalog.json":local.encode(), "vea.skill":buffer.getvalue()}


if __name__ == "__main__":
    for name, data in build(vea.ROOT).items():
        out = vea.ROOT / name
        if "--check" in sys.argv:
            if not out.is_file() or out.read_bytes() != data:
                raise SystemExit("Rebuild " + name)
        else:
            out.write_bytes(data)
        print(hashlib.sha256(data).hexdigest(), name)
