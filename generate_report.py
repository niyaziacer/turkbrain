#!/usr/bin/env python3
"""
türkbrain — generates a readable volumetry report (single-file HTML) from
FastSurfer .stats files.

Usage:
    python3 generate_report.py <stats_dir> <output.html> [--sid SUBJECT_ID]

<stats_dir> is FastSurfer's $SUBJECTS_DIR/<sid>/stats/ folder and normally
contains:
    aseg+DKT.VINN.withCC.stats   (subcortical + cortical DKT + corpus callosum)
    cerebellum.CerebNet.stats    (cerebellum lobules)
    hypothalamus.HypVINN.stats   (hypothalamus subunits)

IMPORTANT LIMITATION: This report does NOT include the age/sex-matched
normative percentile comparison that volBrain provides — that requires a
healthy-control reference dataset, which does not exist yet here. The
report only shows absolute volumes and their ratio to total brain volume.
"""

import sys
import re
import argparse
from pathlib import Path
from datetime import datetime

MEASURE_RE = re.compile(
    r"^# Measure (?P<key>[^,]+), (?P<field>[^,]+), (?P<desc>[^,]+), (?P<value>[-\d.]+), (?P<unit>.+)$"
)
ROW_RE = re.compile(
    r"^\s*(?P<idx>\d+)\s+(?P<segid>\d+)\s+(?P<nvox>\d+)\s+(?P<vol>[-\d.]+)\s+"
    r"(?P<name>\S+)\s+(?P<normmean>[-\d.]+)\s+(?P<normstd>[-\d.]+)\s+"
    r"(?P<normmin>[-\d.]+)\s+(?P<normmax>[-\d.]+)\s+(?P<normrange>[-\d.]+)\s*$"
)


def parse_stats_file(path):
    """Parses a .stats file (global 'Measure' lines + structure table)."""
    measures = {}
    rows = []
    text = Path(path).read_text()
    for line in text.splitlines():
        m = MEASURE_RE.match(line)
        if m:
            measures[m.group("key")] = {
                "field": m.group("field"),
                "desc": m.group("desc"),
                "value": float(m.group("value")),
                "unit": m.group("unit"),
            }
            continue
        if line.startswith("#"):
            continue
        r = ROW_RE.match(line)
        if r:
            rows.append({
                "segid": int(r.group("segid")),
                "nvoxels": int(r.group("nvox")),
                "volume_mm3": float(r.group("vol")),
                "name": r.group("name"),
            })
    return measures, rows


def split_side(name):
    """Extracts side (L/R/mid) and common base name from a structure name
    (Left-/Right-/ctx-lh-/ctx-rh-/Cbm_Left_/Cbm_Right_/L-/R-)."""
    prefixes = [
        ("Left-", "L"), ("Right-", "R"),
        ("ctx-lh-", "L"), ("ctx-rh-", "R"),
        ("Cbm_Left_", "L"), ("Cbm_Right_", "R"),
        ("lh", "L"), ("rh", "R"),
    ]
    for pfx, side in prefixes:
        if name.startswith(pfx):
            return side, name[len(pfx):]
    # single-letter L-/R- prefix (used in the hypothalamus file)
    if name.startswith("L-"):
        return "L", name[2:]
    if name.startswith("R-"):
        return "R", name[2:]
    return "mid", name


def pair_rows(rows):
    """Pairs rows by side: {base_name: {'L': vol, 'R': vol, 'mid': vol}}"""
    paired = {}
    for row in rows:
        side, base = split_side(row["name"])
        paired.setdefault(base, {}).setdefault(side, 0.0)
        paired[base][side] += row["volume_mm3"]
    return paired


def asymmetry_pct(l, r):
    if l is None or r is None or (l + r) == 0:
        return None
    return 200.0 * (l - r) / (l + r)


def mm3_to_ml(v):
    return v / 1000.0


def fmt(v, unit="ml", decimals=2):
    if v is None:
        return "—"
    if unit == "ml":
        return f"{mm3_to_ml(v):,.{decimals}f}"
    if unit == "pct":
        return f"{v:+.1f}%"
    return f"{v:,.{decimals}f}"


def build_bar_group_html(title, paired, total_vol, group_id, unit_label="mL", scale="ml"):
    """Left/right comparative horizontal bar chart group (simple, accessible HTML/CSS)."""
    items = []
    for base, sides in paired.items():
        l = sides.get("L")
        r = sides.get("R")
        if l is None and r is None:
            continue
        items.append((base, l, r))
    items.sort(key=lambda x: (x[1] or 0) + (x[2] or 0), reverse=True)

    if not items:
        return ""

    max_val = max((x[1] or 0) for x in items + [(None, 0, 0)]) or 1
    max_val = max(max_val, max((x[2] or 0) for x in items) or 1)

    rows_html = []
    for base, l, r in items:
        l_pct = 0 if l is None else max(2, 100 * l / max_val)
        r_pct = 0 if r is None else max(2, 100 * r / max_val)
        asym = asymmetry_pct(l, r)
        asym_badge = ""
        if asym is not None and abs(asym) >= 12:
            asym_badge = f'<span class="asym-flag" title="Left-right asymmetry index {asym:+.1f}%">⚠ {asym:+.1f}%</span>'
        pct_brain = ""
        if total_vol:
            tot = (l or 0) + (r or 0)
            pct_brain = f'<span class="pct-brain">{100*tot/total_vol:.2f}% of brain volume</span>'
        label = base.replace("-", " ").replace("_", " ")
        rows_html.append(f"""
        <div class="bar-row">
          <div class="bar-label">{label}{asym_badge}</div>
          <div class="bar-track">
            <div class="bar-half bar-left">
              <div class="bar-fill bar-fill-l" style="width:{l_pct:.1f}%"></div>
              <span class="bar-val">{fmt(l, scale)}</span>
            </div>
            <div class="bar-half bar-right">
              <span class="bar-val">{fmt(r, scale)}</span>
              <div class="bar-fill bar-fill-r" style="width:{r_pct:.1f}%"></div>
            </div>
          </div>
          {pct_brain}
        </div>""")

    return f"""
    <section class="chart-block" id="{group_id}">
      <h3>{title}</h3>
      <div class="legend-row">
        <span class="legend-item"><span class="swatch swatch-l"></span>Left</span>
        <span class="legend-item"><span class="swatch swatch-r"></span>Right</span>
        <span class="legend-unit">unit: {unit_label}</span>
      </div>
      {''.join(rows_html)}
    </section>"""


def build_mid_table_html(title, paired, total_vol, scale="ml", unit_label="mL"):
    items = [(base, sides.get("mid")) for base, sides in paired.items() if "mid" in sides]
    items.sort(key=lambda x: x[1], reverse=True)
    if not items:
        return ""
    rows_html = []
    for base, vol in items:
        pct = f"{100*vol/total_vol:.3f}%" if total_vol else "—"
        label = base.replace("-", " ").replace("_", " ")
        rows_html.append(f"<tr><td>{label}</td><td class='num'>{fmt(vol, scale)}</td><td class='num'>{pct}</td></tr>")
    return f"""
    <section class="chart-block">
      <h3>{title}</h3>
      <table class="data-table">
        <thead><tr><th>Structure</th><th>Volume ({unit_label})</th><th>% of Brain Volume</th></tr></thead>
        <tbody>{''.join(rows_html)}</tbody>
      </table>
    </section>"""


def build_cortex_table_html(paired, total_vol):
    items = []
    for base, sides in paired.items():
        l, r = sides.get("L"), sides.get("R")
        if l is None and r is None:
            continue
        items.append((base, l or 0, r or 0))
    items.sort(key=lambda x: x[1] + x[2], reverse=True)
    max_tot = max((x[1] + x[2] for x in items), default=1) or 1

    rows_html = []
    for base, l, r in items:
        tot = l + r
        asym = asymmetry_pct(l, r)
        asym_txt = f"{asym:+.1f}%" if asym is not None else "—"
        asym_cls = "asym-hi" if asym is not None and abs(asym) >= 12 else ""
        bar_pct = 100 * tot / max_tot
        label = base.replace("-", " ")
        rows_html.append(f"""
        <tr data-total="{tot:.2f}" data-asym="{asym if asym is not None else 0:.2f}" data-name="{label}">
          <td>{label}</td>
          <td class="num">{fmt(l)}</td>
          <td class="num">{fmt(r)}</td>
          <td class="num">{fmt(tot)}</td>
          <td class="num {asym_cls}">{asym_txt}</td>
          <td class="bar-cell"><div class="mini-bar" style="width:{bar_pct:.1f}%"></div></td>
        </tr>""")

    return f"""
    <section class="chart-block" id="cortex">
      <h3>Cortical Regions (DKT atlas, {len(items)} regions)</h3>
      <p class="hint">Click a column header to sort.</p>
      <table class="data-table sortable" id="cortex-table">
        <thead>
          <tr>
            <th data-key="name">Region</th>
            <th data-key="l" class="num">Left (mL)</th>
            <th data-key="r" class="num">Right (mL)</th>
            <th data-key="total" class="num">Total (mL)</th>
            <th data-key="asym" class="num">Asymmetry</th>
            <th>Visual</th>
          </tr>
        </thead>
        <tbody>{''.join(rows_html)}</tbody>
      </table>
    </section>"""


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>türkbrain — Volumetry Report — {sid}</title>
<style>
  .viz-root {{
    color-scheme: light;
    --surface-1: #fcfcfb;
    --page: #f9f9f7;
    --text-primary: #0b0b0b;
    --text-secondary: #52514e;
    --text-muted: #898781;
    --gridline: #e1e0d9;
    --border: rgba(11,11,11,0.10);
    --series-l: #2a78d6;
    --series-r: #eb6834;
    --status-warning: #fab219;
    --status-critical: #d03b3b;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 0;
    background: var(--page);
    color: var(--text-primary);
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    line-height: 1.5;
  }}
  .wrap {{ max-width: 980px; margin: 0 auto; padding: 32px 20px 80px; }}
  header.report-header {{
    background: var(--surface-1);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 24px 28px;
    margin-bottom: 20px;
  }}
  header.report-header h1 {{
    margin: 0 0 4px; font-size: 22px; font-weight: 700;
  }}
  header.report-header .subtitle {{ color: var(--text-secondary); font-size: 14px; }}
  .meta-grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(160px,1fr));
    gap: 10px; margin-top: 16px; font-size: 13px;
  }}
  .meta-grid div span.k {{ color: var(--text-muted); display: block; font-size: 11px; text-transform: uppercase; letter-spacing: .03em;}}
  .meta-grid div span.v {{ color: var(--text-primary); font-weight: 600; }}

  .disclaimer {{
    background: #fff8ea; border: 1px solid #f0d99a; border-radius: 10px;
    padding: 14px 18px; font-size: 13px; color: #5c4a12; margin-bottom: 24px;
  }}
  .disclaimer strong {{ color: #4a3a00; }}

  .stat-tiles {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(150px,1fr));
    gap: 12px; margin-bottom: 28px;
  }}
  .tile {{
    background: var(--surface-1); border: 1px solid var(--border);
    border-radius: 10px; padding: 14px 16px;
  }}
  .tile .label {{ font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: .03em; }}
  .tile .value {{ font-size: 22px; font-weight: 700; margin-top: 2px; }}
  .tile .unit {{ font-size: 12px; color: var(--text-secondary); font-weight: 400; }}

  .chart-block {{
    background: var(--surface-1); border: 1px solid var(--border);
    border-radius: 12px; padding: 20px 22px; margin-bottom: 20px;
  }}
  .chart-block h3 {{ margin: 0 0 12px; font-size: 15px; }}
  .hint {{ font-size: 12px; color: var(--text-muted); margin: -6px 0 12px; }}

  .legend-row {{ display: flex; gap: 16px; align-items: center; margin-bottom: 14px; font-size: 12px; color: var(--text-secondary); }}
  .legend-item {{ display: flex; align-items: center; gap: 6px; }}
  .swatch {{ width: 10px; height: 10px; border-radius: 2px; display: inline-block; }}
  .swatch-l {{ background: var(--series-l); }}
  .swatch-r {{ background: var(--series-r); }}
  .legend-unit {{ margin-left: auto; color: var(--text-muted); }}

  .bar-row {{ margin-bottom: 10px; }}
  .bar-label {{ font-size: 12.5px; margin-bottom: 3px; color: var(--text-primary); text-transform: capitalize; }}
  .asym-flag {{ color: #8a5a00; background: #fff2cf; border-radius: 4px; padding: 1px 6px; font-size: 11px; margin-left: 8px; }}
  .bar-track {{ display: flex; align-items: center; gap: 2px; height: 16px; }}
  .bar-half {{ flex: 1; display: flex; align-items: center; height: 100%; background: var(--gridline); border-radius: 3px; overflow: hidden; position: relative;}}
  .bar-left {{ flex-direction: row-reverse; }}
  .bar-fill {{ height: 100%; border-radius: 3px; }}
  .bar-fill-l {{ background: var(--series-l); }}
  .bar-fill-r {{ background: var(--series-r); }}
  .bar-val {{ font-size: 10.5px; color: var(--text-secondary); padding: 0 6px; white-space: nowrap; font-variant-numeric: tabular-nums; }}
  .pct-brain {{ font-size: 11px; color: var(--text-muted); }}

  table.data-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  table.data-table th, table.data-table td {{ padding: 7px 10px; border-bottom: 1px solid var(--gridline); text-align: left; }}
  table.data-table th {{ color: var(--text-muted); font-weight: 600; font-size: 11px; text-transform: uppercase; letter-spacing: .02em; cursor: pointer; }}
  table.data-table td.num, table.data-table th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  table.data-table td.asym-hi {{ color: #8a5a00; font-weight: 600; }}
  .bar-cell {{ width: 120px; }}
  .mini-bar {{ height: 8px; background: var(--series-l); border-radius: 2px; }}

  footer {{ margin-top: 32px; font-size: 11.5px; color: var(--text-muted); text-align: center; }}
</style>
</head>
<body>
<div class="viz-root">
<div class="wrap">

  <header class="report-header">
    <h1>türkbrain — Brain MRI Volumetry Report</h1>
    <div class="subtitle">Automated segmentation based on FastSurfer {fastsurfer_version}</div>
    <div class="meta-grid">
      <div><span class="k">Subject / Case ID</span><span class="v">{sid}</span></div>
      <div><span class="k">Processing date</span><span class="v">{proc_date}</span></div>
      <div><span class="k">Report generated</span><span class="v">{gen_date}</span></div>
      <div><span class="k">Engine</span><span class="v">FastSurfer (GPU)</span></div>
    </div>
  </header>

  <div class="disclaimer">
    <strong>Important:</strong> This report is for research purposes only and
    cannot be used for clinical diagnosis. Volumes are shown as absolute
    values and as a ratio to total brain volume; an age/sex-matched normative
    percentile comparison, of the kind volBrain provides, is not yet
    available in this system — that requires a healthy-control reference
    dataset. Asymmetry flags (⚠) only highlight cases where the left-right
    difference exceeds 12%; this does not by itself imply clinical
    significance.
  </div>

  <section class="stat-tiles">
    {stat_tiles}
  </section>

  {subcort_block}
  {cerebellum_block}
  {hypothalamus_block}
  {cc_block}
  {cortex_block}

  <footer>
    türkbrain project — built on open-source FastSurfer · research use only
  </footer>
</div>
</div>

<script>
  document.querySelectorAll('table.sortable th[data-key]').forEach(th => {{
    th.addEventListener('click', () => {{
      const table = th.closest('table');
      const tbody = table.querySelector('tbody');
      const key = th.dataset.key;
      const rows = Array.from(tbody.querySelectorAll('tr'));
      const asc = th.dataset.asc !== 'true';
      table.querySelectorAll('th').forEach(h => delete h.dataset.asc);
      th.dataset.asc = asc;
      rows.sort((a, b) => {{
        let av, bv;
        if (key === 'name') {{ av = a.dataset.name; bv = b.dataset.name; return asc ? av.localeCompare(bv) : bv.localeCompare(av); }}
        if (key === 'l') {{ av = parseFloat(a.children[1].textContent); bv = parseFloat(b.children[1].textContent); }}
        else if (key === 'r') {{ av = parseFloat(a.children[2].textContent); bv = parseFloat(b.children[2].textContent); }}
        else if (key === 'total') {{ av = parseFloat(a.dataset.total); bv = parseFloat(b.dataset.total); }}
        else if (key === 'asym') {{ av = parseFloat(a.dataset.asym); bv = parseFloat(b.dataset.asym); }}
        return asc ? av - bv : bv - av;
      }});
      rows.forEach(r => tbody.appendChild(r));
    }});
  }});
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stats_dir")
    ap.add_argument("output_html")
    ap.add_argument("--sid", default=None)
    args = ap.parse_args()

    stats_dir = Path(args.stats_dir)
    out_path = Path(args.output_html)

    aseg_file = stats_dir / "aseg+DKT.VINN.withCC.stats"
    cereb_file = stats_dir / "cerebellum.CerebNet.stats"
    hypo_file = stats_dir / "hypothalamus.HypVINN.stats"

    if not aseg_file.exists():
        sys.exit(f"ERROR: {aseg_file} not found")

    raw_text = aseg_file.read_text()
    proc_date = "—"
    ts_match = re.search(r"# SegVolFileTimestamp (\S+)", raw_text)
    if ts_match:
        proc_date = ts_match.group(1).replace("/", "-")

    measures, rows = parse_stats_file(aseg_file)
    brain_seg_vol = measures.get("BrainSeg", {}).get("value")
    mask_vol = measures.get("Mask", {}).get("value")

    # Group the structures in the aseg file: subcortical / cortical (ctx) / CC / other midline
    # NOTE: we do not show aseg's coarse (whole-cerebellum) cerebellum estimate here;
    # instead we show CerebNet's separate, lobule-based and more reliable cerebellum
    # segmentation in its own "Cerebellum lobules" section below.
    # It is normal for the two different algorithms to give slightly different total
    # cerebellum volumes; showing both on the same chart would be misleading.
    CEREBELLUM_ASEG_NAMES = {
        "Left-Cerebellum-White-Matter", "Right-Cerebellum-White-Matter",
        "Left-Cerebellum-Cortex", "Right-Cerebellum-Cortex",
    }
    subcort_rows = [
        r for r in rows
        if not r["name"].startswith("ctx-")
        and not r["name"].startswith("CC_")
        and r["name"] not in CEREBELLUM_ASEG_NAMES
    ]
    cortex_rows = [r for r in rows if r["name"].startswith("ctx-")]
    cc_rows = [r for r in rows if r["name"].startswith("CC_")]

    subcort_paired = pair_rows(subcort_rows)
    cortex_paired = pair_rows(cortex_rows)
    cc_paired = pair_rows(cc_rows)

    subcort_block = build_bar_group_html(
        "Subcortical Structures (Left / Right)", subcort_paired, brain_seg_vol, "subcort"
    )
    mid_subcort_block = build_mid_table_html(
        "Midline Structures (unpaired)", subcort_paired, brain_seg_vol
    )
    cc_block = build_mid_table_html("Corpus Callosum Segments", cc_paired, brain_seg_vol)
    cortex_block = build_cortex_table_html(cortex_paired, brain_seg_vol)

    cerebellum_block = ""
    if cereb_file.exists():
        _, cereb_rows = parse_stats_file(cereb_file)
        cereb_paired = pair_rows(cereb_rows)
        cerebellum_note = (
            '<p class="hint">Showing CerebNet\'s separate, lobule-based segmentation '
            "(more detailed than, and different from, aseg's coarse whole-cerebellum "
            "estimate; the total brain volume (BrainSegVol) calculation still uses "
            "aseg's estimate).</p>"
        )
        cerebellum_block = cerebellum_note + build_bar_group_html(
            "Cerebellum Lobules (Left / Right)", cereb_paired, brain_seg_vol, "cerebellum"
        ) + build_mid_table_html("Cerebellar Vermis (midline)", cereb_paired, brain_seg_vol)

    hypothalamus_block = ""
    if hypo_file.exists():
        _, hypo_rows = parse_stats_file(hypo_file)
        hypo_paired = pair_rows(hypo_rows)
        hypothalamus_block = build_bar_group_html(
            "Hypothalamus Subunits (Left / Right, mm³)", hypo_paired, None, "hypothalamus",
            unit_label="mm³", scale="raw"
        ) + build_mid_table_html(
            "Hypothalamus - Midline Structures (mm³)", hypo_paired, None,
            scale="raw", unit_label="mm³"
        )

    tiles = []
    tile_defs = [
        ("BrainSeg", "Total Brain Segmentation Volume"),
        ("BrainSegNotVent", "Brain Volume (excl. ventricles)"),
        ("SupraTentorial", "Supratentorial Volume"),
        ("CerebralWhiteMatter", "Total Cerebral White Matter"),
        ("SubCortGray", "Subcortical Grey Matter"),
        ("Mask", "Intracranial Mask Volume"),
    ]
    for key, label in tile_defs:
        m = measures.get(key)
        if not m:
            continue
        tiles.append(f"""
        <div class="tile">
          <div class="label">{label}</div>
          <div class="value">{fmt(m['value'])} <span class="unit">mL</span></div>
        </div>""")

    sid = args.sid or "test01"
    html = HTML_TEMPLATE.format(
        sid=sid,
        fastsurfer_version="2.5.4",
        proc_date=proc_date,
        gen_date=datetime.now().strftime("%Y-%m-%d %H:%M"),
        stat_tiles="".join(tiles),
        subcort_block=subcort_block + mid_subcort_block,
        cerebellum_block=cerebellum_block,
        hypothalamus_block=hypothalamus_block,
        cc_block=cc_block,
        cortex_block=cortex_block,
    )

    out_path.write_text(html, encoding="utf-8")
    print(f"Report written: {out_path}")


if __name__ == "__main__":
    main()
