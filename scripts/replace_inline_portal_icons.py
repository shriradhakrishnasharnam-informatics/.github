#!/usr/bin/env python3
"""
Shriradhakrishnasharnam Informatics — Shriradhakrishna Software Ecosystem
Copyright (C) 2026 Shriradhakrishnasharnam Informatics
Founder: B. R. Shriradhakrishnasharnam
SPDX-License-Identifier: AGPL-3.0-or-later

Deterministically extracts exact inline SVG vector icons from the portal repo
(shriradhakrishnasharnam-informatics.github.io/js/i18n.js), replaces ONLY the
inline icon slot between Shriradhakrishna and <App Name> inside every staged
app SVG, builds matching 512x512 squircle <slug>-icon.svg badges, validates XML
and url(#id) references, and outputs a JSON manifest for reporting.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

COPYRIGHT_COMMENT = (
    "<!--\n"
    "  Shriradhakrishnasharnam Informatics — Shriradhakrishna Software Ecosystem\n"
    "  Copyright (C) 2026 Shriradhakrishnasharnam Informatics\n"
    "  Founder: B. R. Shriradhakrishnasharnam\n"
    "  SPDX-License-Identifier: AGPL-3.0-or-later\n"
    "-->"
)

def parse_portal_icons(i18n_path: pathlib.Path) -> dict[str, dict]:
    """Extract exact raw icon SVGs, viewBox, colors, and source line numbers from portal js/i18n.js."""
    text = i18n_path.read_text("utf-8")
    lines = text.splitlines()
    icons: dict[str, dict] = {}
    cur_id = None
    cur_color = None
    for lineno, line in enumerate(lines, start=1):
        m_id = re.search(r"id:\s*'(shriradhakrishna-[a-z0-9-]+)'", line)
        if m_id:
            cur_id = m_id.group(1)
            cur_color = None
        m_col = re.search(r"color:\s*'(#[0-9A-Fa-f]{6})'", line)
        if m_col and cur_id:
            cur_color = m_col.group(1)
        m_icon = re.search(r"icon:\s*'(<svg\s+[^>]+>.*?</svg>)'", line)
        if m_icon and cur_id:
            raw_svg = m_icon.group(1)
            root = ET.fromstring(raw_svg)
            vb = root.attrib.get("viewBox", "0 0 24 24")
            vb_nums = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
            icons[cur_id] = {
                "slug": cur_id,
                "source_file": str(i18n_path),
                "source_line": lineno,
                "color": cur_color or "#D84315",
                "viewBox": vb,
                "vb_nums": vb_nums,
                "raw_svg": raw_svg,
                "svg_attribs": {k: v for k, v in root.attrib.items() if k != "viewBox"},
            }
            cur_id = None
    return icons

def path_bbox(d: str) -> tuple[float, float, float, float]:
    tokens = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d+(?:\.\d+)?", d)
    xs: list[float] = []
    ys: list[float] = []
    cx = cy = 0.0
    cmd = ""
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            i += 1
            continue
        if cmd in ("M", "L"):
            cx, cy = float(tokens[i]), float(tokens[i + 1])
            xs.append(cx); ys.append(cy); i += 2
            if cmd == "M": cmd = "L"
        elif cmd in ("m", "l"):
            cx += float(tokens[i]); cy += float(tokens[i + 1])
            xs.append(cx); ys.append(cy); i += 2
            if cmd == "m": cmd = "l"
        elif cmd == "H":
            cx = float(tokens[i]); xs.append(cx); ys.append(cy); i += 1
        elif cmd == "h":
            cx += float(tokens[i]); xs.append(cx); ys.append(cy); i += 1
        elif cmd == "V":
            cy = float(tokens[i]); xs.append(cx); ys.append(cy); i += 1
        elif cmd == "v":
            cy += float(tokens[i]); xs.append(cx); ys.append(cy); i += 1
        elif cmd == "C":
            for k in (0, 2, 4):
                xs.append(float(tokens[i + k])); ys.append(float(tokens[i + k + 1]))
            cx, cy = float(tokens[i + 4]), float(tokens[i + 5]); i += 6
        elif cmd == "c":
            for k in (0, 2, 4):
                xs.append(cx + float(tokens[i + k])); ys.append(cy + float(tokens[i + k + 1]))
            cx += float(tokens[i + 4]); cy += float(tokens[i + 5]); i += 6
        elif cmd == "Q":
            for k in (0, 2):
                xs.append(float(tokens[i + k])); ys.append(float(tokens[i + k + 1]))
            cx, cy = float(tokens[i + 2]), float(tokens[i + 3]); i += 4
        elif cmd == "q":
            for k in (0, 2):
                xs.append(cx + float(tokens[i + k])); ys.append(cy + float(tokens[i + k + 1]))
            cx += float(tokens[i + 2]); cy += float(tokens[i + 3]); i += 4
        else:
            i += 1
    return (min(xs), min(ys), max(xs), max(ys))

def render_portal_primitives(icon_info: dict, color: str) -> str:
    """Return exact verbatim portal icon inner XML with currentColor mapped cleanly."""
    root = ET.fromstring(icon_info["raw_svg"])
    parts: list[str] = []
    for child in root:
        tag = child.tag.split("}")[-1]
        attribs = []
        for k, v in child.attrib.items():
            if v == "currentColor":
                v = color
            attribs.append(f'{k}="{v}"')
        attr_str = " ".join(attribs)
        if len(child) == 0 and not (child.text and child.text.strip()):
            parts.append(f"    <{tag} {attr_str}/>")
        else:
            inner = ET.tostring(child, encoding="unicode").replace("currentColor", color)
            parts.append(f"    {inner}")
    return "\n".join(parts)

def build_updated_logo_svg(src_svg_path: pathlib.Path, icon_info: dict) -> tuple[str, dict]:
    raw_xml = src_svg_path.read_text("utf-8")
    root = ET.fromstring(raw_xml)
    groups = [e for e in root if e.tag.split("}")[-1] == "g"]
    if not groups:
        raise ValueError(f"No <g> layer group found in {src_svg_path.name}")
    main_g = groups[0]
    if len(main_g) < 5:
        raise ValueError(f"Expected >=5 path layers in {src_svg_path.name}, found {len(main_g)}")

    # Verify child[4] sits inline in the center slot between Shriradhakrishna and <App Name>
    old_icon = main_g[4]
    old_bbox = path_bbox(old_icon.attrib["d"])
    cx = (old_bbox[0] + old_bbox[2]) / 2.0
    cy = (old_bbox[1] + old_bbox[3]) / 2.0
    if not (240 <= cx <= 272 and 305 <= cy <= 338):
        raise ValueError(f"Unexpected inline icon slot center ({cx:.1f}, {cy:.1f}) in {src_svg_path.name}")

    # Optical center anchored right between left/right flanking dividers (256.0, 322.0)
    target_cx, target_cy = 256.0, 322.0
    target_box = 60.0
    vb_x, vb_y, vb_w, vb_h = icon_info["vb_nums"]
    scale = target_box / max(vb_w, vb_h)
    tx = target_cx - (vb_x + vb_w / 2.0) * scale
    ty = target_cy - (vb_y + vb_h / 2.0) * scale

    fill_color = main_g.attrib.get("fill", "#FFF8E1")
    primitives = render_portal_primitives(icon_info, fill_color)
    # Build replacement <g id="inline-app-icon"> preserving exact portal attributes
    stroke_w = icon_info["svg_attribs"].get("stroke-width", "2")
    linecap = icon_info["svg_attribs"].get("stroke-linecap", "round")
    linejoin = icon_info["svg_attribs"].get("stroke-linejoin", "round")

    replacement_xml = (
        f'<g id="inline-app-icon" transform="translate({tx:.2f},{ty:.2f}) scale({scale:.4f})" '
        f'fill="none" stroke="{fill_color}" stroke-width="{stroke_w}" '
        f'stroke-linecap="{linecap}" stroke-linejoin="{linejoin}">\n'
        f"{primitives}\n"
        f"  </g>"
    )

    # Preserve original untouched layers byte-for-byte inside output SVG
    title_el = next((e for e in root if e.tag.split("}")[-1] == "title"), None)
    defs_el = next((e for e in root if e.tag.split("}")[-1] == "defs"), None)
    bg_circle = next((e for e in root if e.tag.split("}")[-1] == "circle"), None)
    meta_el = next((e for e in root if e.tag.split("}")[-1] == "metadata"), None)

    def clean_ser(el) -> str:
        s = ET.tostring(el, encoding="unicode")
        # Strip redundant default namespace prefixes
        s = s.replace(' xmlns="http://www.w3.org/2000/svg"', "")
        return s

    kept_paths = "\n  ".join(clean_ser(main_g[i]) for i in range(4))
    vb = root.attrib.get("viewBox", "0 0 512 512")

    out_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" width="512" height="512">',
        COPYRIGHT_COMMENT,
    ]
    if title_el is not None:
        out_lines.append("  " + clean_ser(title_el))
    if defs_el is not None:
        out_lines.append("  " + clean_ser(defs_el))
    if bg_circle is not None:
        out_lines.append("  " + clean_ser(bg_circle))
    out_lines.append(f'  <g fill="{fill_color}">')
    out_lines.append("  " + kept_paths)
    out_lines.append("  " + replacement_xml)
    out_lines.append("  </g>")
    if meta_el is not None:
        out_lines.append("  " + clean_ser(meta_el))
    out_lines.append("</svg>\n")
    out_svg = "\n".join(out_lines)

    # Strict validation: XML well-formedness & zero broken url(#id) refs
    check_root = ET.fromstring(out_svg)
    ids = {e.attrib["id"] for e in check_root.iter() if "id" in e.attrib}
    refs = set(re.findall(r"url\(#([^)]+)\)", out_svg))
    broken = refs - ids
    if broken:
        raise ValueError(f"Broken url(#id) references in {src_svg_path.name}: {broken}")

    stats = {
        "old_bbox": [round(x, 1) for x in old_bbox],
        "old_center": [round(cx, 1), round(cy, 1)],
        "target_center": [target_cx, target_cy],
        "scale": round(scale, 4),
        "tx": round(tx, 2),
        "ty": round(ty, 2),
        "fill_color": fill_color,
        "broken_refs": [],
    }
    return out_svg, stats

def build_squircle_icon_svg(icon_info: dict) -> str:
    """Build crisp 512x512 squircle <slug>-icon.svg matching the exact portal card badge."""
    base_color = icon_info["color"]
    vb_x, vb_y, vb_w, vb_h = icon_info["vb_nums"]
    target_box = 288.0
    scale = target_box / max(vb_w, vb_h)
    tx = 256.0 - (vb_x + vb_w / 2.0) * scale
    ty = 256.0 - (vb_y + vb_h / 2.0) * scale
    slug = icon_info["slug"]
    grad_id = f"badge-bg-{slug}"
    glow_id = f"badge-glow-{slug}"
    primitives = render_portal_primitives(icon_info, "#FFFFFF")
    stroke_w = icon_info["svg_attribs"].get("stroke-width", "2")
    linecap = icon_info["svg_attribs"].get("stroke-linecap", "round")
    linejoin = icon_info["svg_attribs"].get("stroke-linejoin", "round")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512" role="img" aria-label="{slug}">
{COPYRIGHT_COMMENT}
  <defs>
    <linearGradient id="{grad_id}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{base_color}"/>
      <stop offset="100%" stop-color="{base_color}"/>
    </linearGradient>
    <radialGradient id="{glow_id}" cx="30%" cy="22%" r="72%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="16" y="16" width="480" height="480" rx="116" fill="url(#{grad_id})" stroke="#FFD54F" stroke-opacity="0.55" stroke-width="6"/>
  <rect x="16" y="16" width="480" height="480" rx="116" fill="url(#{glow_id})"/>
  <g id="portal-card-icon" transform="translate({tx:.2f},{ty:.2f}) scale({scale:.4f})" fill="none" stroke="#FFFFFF" stroke-width="{stroke_w}" stroke-linecap="{linecap}" stroke-linejoin="{linejoin}">
{primitives}
  </g>
</svg>
"""
    ET.fromstring(svg)
    return svg

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--staging", required=True)
    ap.add_argument("--portal-i18n", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--backup", default="")
    args = ap.parse_args()

    staging_dir = pathlib.Path(args.staging)
    portal_i18n = pathlib.Path(args.portal_i18n)
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    portal_icons = parse_portal_icons(portal_i18n)
    report = {"portal_icons_found": len(portal_icons), "processed": [], "skipped": [], "unmatched": [], "malformed": []}

    if args.backup:
        bkp = pathlib.Path(args.backup)
        bkp.mkdir(parents=True, exist_ok=True)

    for src in sorted(staging_dir.glob("*.svg")):
        if src.name == "shriradhakrishnasharnam-informatics-logo.svg":
            report["skipped"].append({"file": src.name, "reason": "Official company logo (keep untouched)"})
            continue
        try:
            ET.fromstring(src.read_text("utf-8"))
        except Exception as e:
            report["malformed"].append({"file": src.name, "error": str(e)})
            continue

        slug = src.stem
        if slug not in portal_icons:
            report["unmatched"].append(src.name)
            continue

        if args.backup:
            shutil.copy2(src, pathlib.Path(args.backup) / src.name)

        info = portal_icons[slug]
        logo_svg, stats = build_updated_logo_svg(src, info)
        icon_svg = build_squircle_icon_svg(info)

        slug_out = out_dir / slug
        slug_out.mkdir(parents=True, exist_ok=True)
        logo_path = slug_out / f"{slug}-logo.svg"
        icon_path = slug_out / f"{slug}-icon.svg"
        logo_path.write_text(logo_svg, "utf-8")
        icon_path.write_text(icon_svg, "utf-8")

        report["processed"].append({
            "staged_file": src.name,
            "slug": slug,
            "portal_source": f"js/i18n.js:{info['source_line']}",
            "badge_color": info["color"],
            "logo_out": str(logo_path),
            "icon_out": str(icon_path),
            "stats": stats,
        })

    # Note any portal icons not staged
    staged_slugs = {r["slug"] for r in report["processed"]}
    report["portal_only_not_staged"] = sorted(set(portal_icons.keys()) - staged_slugs)

    (out_dir / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), "utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
