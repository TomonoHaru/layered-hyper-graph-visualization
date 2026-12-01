"""Generate Fig. 1 Teaser: DBLP TVCG 1-hop Focus+Context (Planar 2D vs First-fit vs Proposed).

Reads the archived DBLP TVCG proposed layout (read-only) and computes the deterministic
greedy-input (Qu et al. Sec. 6 first-fit) baseline using solve_layers_compact.py.
Outputs publication-ready PNG and PDF figures plus a provenance metrics JSON under
experiments/visnotes_revision_01/render/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon as MplPolygon
from matplotlib.collections import LineCollection
from shapely.geometry import LineString, Polygon as ShapelyPolygon, box as shapely_box

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PROPOSED = ROOT / "results/experiments/visnotes_agenda_a_01/measure-01/dblp/full/seed-0/layout.json"
DEFAULT_OUT = Path(__file__).resolve().parent

OKABE_ITO = [
    "#0072B2",  # Blue
    "#D55E00",  # Vermilion
    "#009E73",  # Bluish Green
    "#CC79A7",  # Reddish Purple
    "#E69F00",  # Orange
    "#009ADE",  # Sky Blue
    "#6A3D9A",  # Deep Purple
]

SLATE_CTX = "#94a3b8"
SLATE_LINE = "#64748b"
FRAME_COLOR = "#cbd5e1"
PILLAR_COLOR = "#be123c"
BG_COLOR = "#ffffff"
STAGE_BG = "#f8fafc"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_first_fit(proposed_payload: dict) -> dict[int, int]:
    """Run solve_layers_compact.py --method greedy-input on layer-stripped DBLP input."""
    stripped = {
        "nodes": proposed_payload["nodes"],
        "hyperedges": [
            {"id": e["id"], "label": e.get("label", ""), "nodes": e["nodes"]}
            for e in proposed_payload["hyperedges"]
        ],
    }
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        in_p = td_path / "dblp_input.json"
        out_p = td_path / "dblp_ff.json"
        rep_p = td_path / "dblp_ff_report.json"
        in_p.write_text(json.dumps(stripped), encoding="utf-8")
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "solve_layers_compact.py"),
                str(in_p),
                str(out_p),
                "--report",
                str(rep_p),
                "--method",
                "greedy-input",
            ],
            cwd=str(ROOT),
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ff_payload = json.loads(out_p.read_text(encoding="utf-8"))
        return {e["id"]: e["layer"] for e in ff_payload["hyperedges"]}


def total_pillar_length(edges: list[dict], layer_map: dict[int, int]) -> int:
    by_node: dict[int, list[int]] = {}
    for e in edges:
        z = layer_map[e["id"]]
        for u in set(e["nodes"]):
            by_node.setdefault(u, []).append(z)
    return sum((max(zs) - min(zs)) for zs in by_node.values() if len(zs) >= 2)


def project_ortho(x: float, y: float, z: float, az_deg: float = 45.0, el_deg: float = 35.0) -> tuple[float, float]:
    """Orthographic 2.5D projection matching viewer_visnotes.js camera basis (az=45 deg, el=35 deg)."""
    az = math.radians(az_deg)
    el = math.radians(el_deg)
    # Camera right = (-sin az, cos az, 0); Camera up = (-sin el cos az, -sin el sin az, cos el)
    u = -x * math.sin(az) + y * math.cos(az)
    v = -x * math.sin(el) * math.cos(az) - y * math.sin(el) * math.sin(az) + z * math.cos(el)
    return u, v


def select_1hop(nodes_by_id: dict[int, dict], edges: list[dict], hub_id: int):
    focus_edges = [e for e in edges if hub_id in e["nodes"]]
    focus_ids = {e["id"] for e in focus_edges}
    nbr_verts = {u for e in focus_edges for u in e["nodes"]}

    xs = [nodes_by_id[u]["x"] for u in nbr_verts]
    ys = [nodes_by_id[u]["y"] for u in nbr_verts]
    f_minx, f_maxx = min(xs), max(xs)
    f_miny, f_maxy = min(ys), max(ys)

    ctx_edges = []
    for e in edges:
        if e["id"] in focus_ids:
            continue
        if any(u in nbr_verts for u in e["nodes"]):
            ctx_edges.append(e)
            continue
        exs = [nodes_by_id[u]["x"] for u in e["nodes"]]
        eys = [nodes_by_id[u]["y"] for u in e["nodes"]]
        if max(exs) >= f_minx - 0.15 and min(exs) <= f_maxx + 0.15 and max(eys) >= f_miny - 0.15 and min(eys) <= f_maxy + 0.15:
            ctx_edges.append(e)

    # Sort focus edges deterministically for consistent Okabe-Ito coloring
    focus_sorted = sorted(focus_edges, key=lambda e: (len(set(e["nodes"])), e["id"]))
    focus_colors = {e["id"]: OKABE_ITO[i % len(OKABE_ITO)] for i, e in enumerate(focus_sorted)}
    return focus_edges, ctx_edges, nbr_verts, focus_colors


def draw_global_overview(ax, nodes_by_id: dict, edges: list[dict], local_box: tuple[float, float, float, float], hub_id: int):
    """Draw compact overview of all 1,008 vertices & 429 edges with 1-hop crop box."""
    ax.set_facecolor(STAGE_BG)
    segs = []
    for e in edges:
        pts = [(nodes_by_id[u]["x"], nodes_by_id[u]["y"]) for u in e["nodes"]]
        if len(pts) >= 2:
            for i in range(len(pts)):
                j = (i + 1) % len(pts)
                if len(pts) == 2 and i == 1:
                    break
                segs.append([pts[i], pts[j]])
    lc = LineCollection(segs, colors="#cbd5e1", linewidths=0.42, alpha=0.85, zorder=1)
    ax.add_collection(lc)
    all_x = [n["x"] for n in nodes_by_id.values()]
    all_y = [n["y"] for n in nodes_by_id.values()]
    ax.scatter(all_x, all_y, s=1.2, c="#94a3b8", alpha=0.65, linewidths=0, zorder=2)

    xmin, xmax, ymin, ymax = local_box
    rect = plt.Rectangle((xmin, ymin), xmax - xmin, ymax - ymin, fill=True, facecolor="#0284c7", alpha=0.10, edgecolor="#0369a1", linewidth=1.35, zorder=3)
    ax.add_patch(rect)
    hx, hy = nodes_by_id[hub_id]["x"], nodes_by_id[hub_id]["y"]
    ax.scatter([hx], [hy], s=26, c=PILLAR_COLOR, edgecolors="#ffffff", linewidths=0.8, zorder=4)

    pad = 0.8
    ax.set_xlim(min(all_x) - pad, max(all_x) + pad)
    ax.set_ylim(min(all_y) - pad, max(all_y) + pad)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_edgecolor("#cbd5e1")
        sp.set_linewidth(0.9)
    ax.set_title("Full DBLP TVCG (1,008 V, 429 E)", fontsize=8.5, fontweight="bold", color="#0f172a", pad=4)


def draw_planar_2d(ax, nodes_by_id: dict, focus_edges: list[dict], ctx_edges: list[dict], focus_colors: dict[int, str], hub_id: int, box: tuple[float, float, float, float]):
    ax.set_facecolor(STAGE_BG)
    # Draw context edges first
    for e in ctx_edges:
        pts = [(nodes_by_id[u]["x"], nodes_by_id[u]["y"]) for u in e["nodes"]]
        uniq = list(dict.fromkeys(e["nodes"]))
        if len(uniq) >= 3:
            poly = MplPolygon(pts, closed=True, facecolor=SLATE_CTX, edgecolor=SLATE_LINE, alpha=0.08, linewidth=0.65, zorder=2)
            ax.add_patch(poly)
            poly_edge = MplPolygon(pts, closed=True, facecolor="none", edgecolor=SLATE_LINE, alpha=0.36, linewidth=0.75, zorder=2)
            ax.add_patch(poly_edge)
        elif len(uniq) == 2:
            p0, p1 = nodes_by_id[uniq[0]], nodes_by_id[uniq[1]]
            ax.plot([p0["x"], p1["x"]], [p0["y"], p1["y"]], color=SLATE_LINE, alpha=0.35, lw=0.9, zorder=2)

    # Draw focus edges
    for e in focus_edges:
        col = focus_colors[e["id"]]
        pts = [(nodes_by_id[u]["x"], nodes_by_id[u]["y"]) for u in e["nodes"]]
        uniq = list(dict.fromkeys(e["nodes"]))
        if len(uniq) >= 3:
            ax.add_patch(MplPolygon(pts, closed=True, facecolor=col, edgecolor="none", alpha=0.18, zorder=4))
            ax.add_patch(MplPolygon(pts, closed=True, facecolor="none", edgecolor=col, alpha=0.92, linewidth=1.45, zorder=5))
        elif len(uniq) == 2:
            p0, p1 = nodes_by_id[uniq[0]], nodes_by_id[uniq[1]]
            ax.plot([p0["x"], p1["x"]], [p0["y"], p1["y"]], color=col, alpha=0.95, lw=2.3, solid_capstyle="round", zorder=5)

    # Context vertices & Focus hub socket
    local_nodes = {u for e in (focus_edges + ctx_edges) for u in e["nodes"]}
    ax.scatter([nodes_by_id[u]["x"] for u in local_nodes if u != hub_id],
               [nodes_by_id[u]["y"] for u in local_nodes if u != hub_id],
               s=10, c="#475569", edgecolors="#ffffff", linewidths=0.4, zorder=6)

    hx, hy = nodes_by_id[hub_id]["x"], nodes_by_id[hub_id]["y"]
    ax.scatter([hx], [hy], s=95, c="#ffffff", zorder=8)
    ax.scatter([hx], [hy], s=55, c=PILLAR_COLOR, zorder=9)
    ax.scatter([hx], [hy], s=14, c="#ffffff", zorder=10)

    xmin, xmax, ymin, ymax = box
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_edgecolor("#cbd5e1")
        sp.set_linewidth(0.9)


def draw_25d_panel(
    ax,
    nodes_by_id: dict,
    focus_edges: list[dict],
    ctx_edges: list[dict],
    focus_colors: dict[int, str],
    layer_map: dict[int, int],
    hub_id: int,
    box: tuple[float, float, float, float],
    max_layer: int,
    z_step: float,
    highlight_band: tuple[int, int] | None = None,
):
    """Draw 2.5D panel in clean light theme with segmented pillar occlusion, sockets, and layer cues."""
    ax.set_facecolor(STAGE_BG)
    xmin, xmax, ymin, ymax = box
    focus_ids = {e["id"] for e in focus_edges}
    all_local = ctx_edges + focus_edges

    # 1. Bottom z=0 reference plate and 2D projection footprints
    z_base = -0.08 * z_step
    plate_pts = [
        project_ortho(xmin, ymin, z_base),
        project_ortho(xmax, ymin, z_base),
        project_ortho(xmax, ymax, z_base),
        project_ortho(xmin, ymax, z_base),
    ]
    ax.add_patch(MplPolygon(plate_pts, closed=True, facecolor="#f1f5f9", edgecolor="#94a3b8", linewidth=0.95, alpha=0.85, zorder=1))

    # Subtle 2x2 grid on z=0
    mx, my = (xmin + xmax) / 2, (ymin + ymax) / 2
    for p0, p1 in [((mx, ymin), (mx, ymax)), ((xmin, my), (xmax, my))]:
        u0, v0 = project_ortho(p0[0], p0[1], z_base)
        u1, v1 = project_ortho(p1[0], p1[1], z_base)
        ax.plot([u0, u1], [v0, v1], color="#cbd5e1", lw=0.6, alpha=0.7, zorder=1)

    # 2D projection footprint of focus edges at z=0
    for e in focus_edges:
        pts2d = [project_ortho(nodes_by_id[u]["x"], nodes_by_id[u]["y"], z_base) for u in e["nodes"]]
        if len(pts2d) >= 3:
            ax.add_patch(MplPolygon(pts2d, closed=True, facecolor="none", edgecolor="#94a3b8", linestyle=(0, (3, 2.5)), linewidth=0.65, alpha=0.55, zorder=2))
        elif len(pts2d) == 2:
            ax.plot([pts2d[0][0], pts2d[1][0]], [pts2d[0][1], pts2d[1][1]], color="#94a3b8", ls=(0, (3, 2.5)), lw=0.65, alpha=0.55, zorder=2)

    # Hub footprint dot & drop guide from z=0 to lowest occupied layer
    hx, hy = nodes_by_id[hub_id]["x"], nodes_by_id[hub_id]["y"]
    occupied = sorted({layer_map[e["id"]] for e in focus_edges})
    hu0, hv0 = project_ortho(hx, hy, z_base)
    ax.scatter([hu0], [hv0], s=18, c=PILLAR_COLOR, alpha=0.45, linewidths=0, zorder=2)
    if occupied[0] > 0:
        hu_bot, hv_bot = project_ortho(hx, hy, occupied[0] * z_step)
        ax.plot([hu0, hu_bot], [hv0, hv_bot], color=PILLAR_COLOR, ls=(0, (2, 2)), lw=0.9, alpha=0.42, zorder=2)

    # 2. Layer-by-layer back-to-front rendering (z = 0 .. max_layer) with segmented pillar intervals
    edges_by_layer: dict[int, list[dict]] = {k: [] for k in range(max_layer + 1)}
    for e in all_local:
        edges_by_layer[layer_map[e["id"]]].append(e)

    occ_set = set(occupied)
    min_occ, max_occ = occupied[0], occupied[-1]

    for k in range(max_layer + 1):
        z = k * z_step
        base_zorder = 10 + k * 10

        # Horizontal reference frame for layer k
        in_band = highlight_band is not None and highlight_band[0] <= k <= highlight_band[1]
        frame_pts = [
            project_ortho(xmin, ymin, z),
            project_ortho(xmax, ymin, z),
            project_ortho(xmax, ymax, z),
            project_ortho(xmin, ymax, z),
        ]
        if in_band:
            ax.add_patch(MplPolygon(frame_pts, closed=True, facecolor="#bae6fd", edgecolor="none", alpha=0.12, zorder=base_zorder))
            ax.add_patch(MplPolygon(frame_pts, closed=True, facecolor="none", edgecolor="#64748b", linewidth=0.72, alpha=0.55, zorder=base_zorder))
        else:
            ax.add_patch(MplPolygon(frame_pts, closed=True, facecolor="none", edgecolor=FRAME_COLOR, linewidth=0.5, alpha=0.52, zorder=base_zorder))

        # Draw Context edges in layer k first, then Focus edges in layer k
        clip_rect = shapely_box(xmin, ymin, xmax, ymax)
        layer_edges = sorted(edges_by_layer[k], key=lambda e: (e["id"] in focus_ids, e["id"]))
        for e in layer_edges:
            is_focus = e["id"] in focus_ids
            raw_pts = [(nodes_by_id[u]["x"], nodes_by_id[u]["y"]) for u in e["nodes"]]
            uniq = list(dict.fromkeys(e["nodes"]))
            if is_focus:
                col = focus_colors[e["id"]]
                pts = [project_ortho(px, py, z) for px, py in raw_pts]
                if len(uniq) >= 3:
                    ax.add_patch(MplPolygon(pts, closed=True, facecolor=col, edgecolor="none", alpha=0.22, zorder=base_zorder + 2))
                    ax.add_patch(MplPolygon(pts, closed=True, facecolor="none", edgecolor=col, alpha=0.96, linewidth=1.45, zorder=base_zorder + 3))
                elif len(uniq) == 2:
                    ax.plot([pts[0][0], pts[1][0]], [pts[0][1], pts[1][1]], color=col, alpha=0.98, lw=2.4, solid_capstyle="round", zorder=base_zorder + 3)
            else:
                if len(uniq) >= 3:
                    geom = ShapelyPolygon(raw_pts)
                    if not geom.is_valid:
                        geom = geom.buffer(0)
                    clipped = geom.intersection(clip_rect)
                    if clipped.is_empty:
                        continue
                    geoms = list(clipped.geoms) if hasattr(clipped, "geoms") else [clipped]
                    for g in geoms:
                        if g.geom_type == "Polygon" and g.area > 1e-8:
                            pts = [project_ortho(px, py, z) for px, py in g.exterior.coords]
                            ax.add_patch(MplPolygon(pts, closed=True, facecolor=SLATE_CTX, edgecolor="none", alpha=0.075, zorder=base_zorder + 1))
                            ax.add_patch(MplPolygon(pts, closed=True, facecolor="none", edgecolor=SLATE_LINE, alpha=0.28, linewidth=0.65, zorder=base_zorder + 1))
                elif len(uniq) == 2:
                    clipped = LineString([raw_pts[0], raw_pts[1]]).intersection(clip_rect)
                    if not clipped.is_empty and clipped.geom_type == "LineString":
                        pts = [project_ortho(px, py, z) for px, py in clipped.coords]
                        if len(pts) >= 2:
                            ax.plot([pts[0][0], pts[-1][0]], [pts[0][1], pts[-1][1]], color=SLATE_LINE, alpha=0.26, lw=0.85, zorder=base_zorder + 1)

        # Contact socket on layer k if hub belongs to an edge at layer k
        if k in occ_set:
            su, sv = project_ortho(hx, hy, z)
            ax.scatter([su], [sv], s=78, c="#ffffff", zorder=base_zorder + 4)
            ax.scatter([su], [sv], s=44, c=PILLAR_COLOR, zorder=base_zorder + 5)
            ax.scatter([su], [sv], s=11, c="#ffffff", zorder=base_zorder + 6)

        # Pillar segment [k, k+1] placed STRICTLY after layer k and before layer k+1!
        if min_occ <= k < max_occ:
            p0 = project_ortho(hx, hy, k * z_step)
            p1 = project_ortho(hx, hy, (k + 1) * z_step)
            ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color="#ffffff", lw=3.2, alpha=0.92, solid_capstyle="butt", zorder=base_zorder + 7)
            ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color=PILLAR_COLOR, lw=1.95, alpha=0.98, solid_capstyle="butt", zorder=base_zorder + 8)

    # 3. Vertical Layer Axis Guide on the rightmost corner (xmin, ymax), labels pointing outward right
    ax_u0, ax_v0 = project_ortho(xmin, ymax, 0.0)
    ax_u1, ax_v1 = project_ortho(xmin, ymax, max_layer * z_step)
    axis_zorder = 10 + (max_layer + 2) * 10
    ax.plot([ax_u0, ax_u1], [ax_v0, ax_v1], color="#475569", lw=1.1, alpha=0.85, zorder=axis_zorder)
    tick_w = (xmax - xmin) * 0.025
    for k in range(max_layer + 1):
        tu, tv = project_ortho(xmin, ymax, k * z_step)
        ax.plot([tu - tick_w * 0.25, tu + tick_w], [tv, tv], color="#475569", lw=0.8, alpha=0.85, zorder=axis_zorder)
        is_occ = k in occ_set
        ax.text(
            tu + tick_w * 1.45,
            tv,
            f"L{k}",
            fontsize=7.4,
            fontweight="bold" if is_occ else "normal",
            color=PILLAR_COLOR if is_occ else "#64748b",
            ha="left",
            va="center",
            zorder=axis_zorder,
        )

    # Highlight span bracket outside the layer labels
    span_u = ax_u0 + tick_w * 5.3
    span_top = project_ortho(xmin, ymax, max_occ * z_step)[1]
    span_bot = project_ortho(xmin, ymax, min_occ * z_step)[1]
    ax.plot([span_u - tick_w * 0.4, span_u, span_u, span_u - tick_w * 0.4],
            [span_bot, span_bot, span_top, span_top],
            color=PILLAR_COLOR, lw=1.25, alpha=0.85, zorder=axis_zorder)
    ax.text(span_u + tick_w * 0.5, (span_bot + span_top) / 2,
            f"Span\n{max_occ - min_occ}",
            fontsize=6.9, fontweight="bold", color=PILLAR_COLOR,
            ha="left", va="center", zorder=axis_zorder)

    # Unified bounds across both 2.5D panels (including full L0..L9 stack and axis labels)
    corners = [
        project_ortho(x, y, z)
        for x in (xmin, xmax)
        for y in (ymin, ymax)
        for z in (z_base, max_layer * z_step)
    ]
    us = [c[0] for c in corners]
    vs = [c[1] for c in corners]
    u_span = max(us) - min(us)
    v_span = max(vs) - min(vs)
    ax.set_xlim(min(us) - u_span * 0.04, max(us) + u_span * 0.21)
    ax.set_ylim(min(vs) - v_span * 0.05, max(vs) + v_span * 0.06)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_edgecolor("#cbd5e1")
        sp.set_linewidth(0.9)


def main():
    parser = argparse.ArgumentParser(description="Generate Fig. 1 1-hop Focus+Context Teaser")
    parser.add_argument("--proposed", type=Path, default=DEFAULT_PROPOSED)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--hub-id", type=int, default=103)
    args = parser.parse_args()

    proposed_payload = json.loads(args.proposed.read_text(encoding="utf-8"))
    ff_map = compute_first_fit(proposed_payload)
    pr_map = {e["id"]: e["layer"] for e in proposed_payload["hyperedges"]}

    nodes_by_id = {n["id"]: n for n in proposed_payload["nodes"]}
    edges = proposed_payload["hyperedges"]
    hub = nodes_by_id[args.hub_id]
    hub_label = hub.get("label", f"V{args.hub_id}").replace("_", " ")

    focus_edges, ctx_edges, nbr_verts, focus_colors = select_1hop(nodes_by_id, edges, args.hub_id)
    fxs = [nodes_by_id[u]["x"] for u in nbr_verts]
    fys = [nodes_by_id[u]["y"] for u in nbr_verts]
    pad_xy = 0.55
    local_box = (min(fxs) - pad_xy, max(fxs) + pad_xy, min(fys) - pad_xy, max(fys) + pad_xy)

    max_layer = max(max(ff_map.values()), max(pr_map.values()))
    # Balanced Z-step so the 10-layer stack separates clearly in 2.5D at 35 deg elevation
    xy_span = max(local_box[1] - local_box[0], local_box[3] - local_box[2])
    z_step = xy_span * 0.075

    ff_layers = sorted({ff_map[e["id"]] for e in focus_edges})
    pr_layers = sorted({pr_map[e["id"]] for e in focus_edges})
    ff_span = max(ff_layers) - min(ff_layers)
    pr_span = max(pr_layers) - min(pr_layers)
    b_ff = total_pillar_length(edges, ff_map)
    b_pr = total_pillar_length(edges, pr_map)

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.titleweight": "bold",
    })
    fig = plt.figure(figsize=(14.4, 5.25), dpi=300, facecolor=BG_COLOR)
    gs = fig.add_gridspec(1, 4, width_ratios=[0.78, 1.02, 1.26, 1.26], wspace=0.08, left=0.015, right=0.985, top=0.81, bottom=0.11)

    ax_ov = fig.add_subplot(gs[0, 0])
    ax_2d = fig.add_subplot(gs[0, 1])
    ax_ff = fig.add_subplot(gs[0, 2])
    ax_pr = fig.add_subplot(gs[0, 3])

    draw_global_overview(ax_ov, nodes_by_id, edges, local_box, args.hub_id)
    draw_planar_2d(ax_2d, nodes_by_id, focus_edges, ctx_edges, focus_colors, args.hub_id, local_box)
    draw_25d_panel(ax_ff, nodes_by_id, focus_edges, ctx_edges, focus_colors, ff_map, args.hub_id, local_box, max_layer, z_step)
    draw_25d_panel(ax_pr, nodes_by_id, focus_edges, ctx_edges, focus_colors, pr_map, args.hub_id, local_box, max_layer, z_step, highlight_band=(min(pr_layers), max(pr_layers)))

    # Main figure super-title and descriptive subtitle
    fig.text(
        0.5,
        0.952,
        f"1-hop Focus+Context Comparison on DBLP TVCG (Focus Hub: {hub_label}, V{args.hub_id}; {len(focus_edges)} incident + {len(ctx_edges)} context edges)",
        ha="center",
        va="top",
        fontsize=11.5,
        fontweight="bold",
        color="#0f172a",
    )
    fig.text(
        0.5,
        0.896,
        f"Global dataset (1,008 V, 429 E, K = 10 layers): total pillar length B drops from {b_ff} to {b_pr} ({(b_pr - b_ff) / b_ff * 100:.1f}%);  "
        f"Hub V{args.hub_id} span shrinks from {ff_span} (L{min(ff_layers)}–L{max(ff_layers)}) to {pr_span} (L{min(pr_layers)}–L{max(pr_layers)}, {(pr_span - ff_span) / ff_span * 100:.1f}%).",
        ha="center",
        va="top",
        fontsize=9.1,
        color="#334155",
    )

    ax_2d.set_title(f"(a) Planar 2D (z = 0)\nDense face overlap obscures memberships", fontsize=9.2, color="#0f172a", pad=6)
    ax_ff.set_title(f"(b) First-fit 2.5D (Qu et al. §6)\nHub span = {ff_span} (scattered across L{min(ff_layers)}–L{max(ff_layers)})", fontsize=9.2, color="#0f172a", pad=6)
    ax_pr.set_title(f"(c) Proposed 2.5D (Compact + Coherent)\nHub span = {pr_span} (packed into L{min(pr_layers)}–L{max(pr_layers)})", fontsize=9.2, color="#0369a1", pad=6)

    # Bottom overview caption note
    ax_ov.set_xlabel("Extracted 1-hop region\n(blue box) in full graph", fontsize=7.8, color="#475569", labelpad=4)

    # Shared compact bottom legend
    legend_handles = [
        Line2D([0], [0], color=OKABE_ITO[0], lw=2.0, label=f"Focus edges (incident to V{args.hub_id}, Okabe-Ito discrete colors)"),
        Line2D([0], [0], color=SLATE_LINE, lw=1.2, alpha=0.5, label="1-hop & local context edges (dimmed slate gray)"),
        Line2D([0], [0], marker="o", color=PILLAR_COLOR, markerfacecolor="#ffffff", markeredgecolor=PILLAR_COLOR, markeredgewidth=1.8, markersize=6.5, lw=1.8, label=f"V{args.hub_id} vertical pillar & white-rimmed sockets"),
        Line2D([0], [0], color="#94a3b8", ls=(0, (3, 2.5)), lw=1.1, label="z = 0 projection footprint & layer frames"),
    ]
    fig.legend(
        handles=legend_handles,
        loc="lower center",
        bbox_to_anchor=(0.54, 0.012),
        ncol=4,
        frameon=True,
        facecolor="#f8fafc",
        edgecolor="#e2e8f0",
        fontsize=7.9,
        columnspacing=1.2,
        handlelength=1.8,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    png_path = args.output_dir / "fig1_teaser_1hop.png"
    pdf_path = args.output_dir / "fig1_teaser_1hop.pdf"
    metrics_path = args.output_dir / "fig1_teaser_metrics.json"

    fig.savefig(png_path, dpi=300, facecolor=BG_COLOR)
    fig.savefig(pdf_path, facecolor=BG_COLOR)
    plt.close(fig)

    metrics = {
        "dataset": "DBLP TVCG",
        "proposed_source": str(args.proposed.relative_to(ROOT)).replace("\\", "/"),
        "proposed_sha256": sha256_file(args.proposed),
        "hub_id": args.hub_id,
        "hub_label": hub_label,
        "n_vertices": len(nodes_by_id),
        "n_edges": len(edges),
        "k_layers": max_layer + 1,
        "focus_edge_count": len(focus_edges),
        "context_edge_count": len(ctx_edges),
        "global_total_pillar_first_fit": b_ff,
        "global_total_pillar_proposed": b_pr,
        "global_pillar_reduction_pct": round((b_pr - b_ff) / b_ff * 100, 2),
        "hub_first_fit_layers": ff_layers,
        "hub_first_fit_span": ff_span,
        "hub_proposed_layers": pr_layers,
        "hub_proposed_span": pr_span,
        "hub_span_reduction_pct": round((pr_span - ff_span) / ff_span * 100, 2),
        "outputs": {
            "png": str(png_path.relative_to(ROOT)).replace("\\", "/"),
            "png_sha256": sha256_file(png_path),
            "pdf": str(pdf_path.relative_to(ROOT)).replace("\\", "/"),
            "pdf_sha256": sha256_file(pdf_path),
        },
    }
    metrics_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print("Generated Fig. 1 Teaser:", json.dumps(metrics, ensure_ascii=False))


if __name__ == "__main__":
    main()
