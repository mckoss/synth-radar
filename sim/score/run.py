"""Score rendered clips: boxes -> range cues -> fitted speed, against ground truth.

    cd sim && uv run python -m score.run out/s0 [--detectors yolo26n,rfdetr-nano] [--video]

Box sources are the exact ground-truth boxes (which isolates the estimator's own
error) and each detector's boxes. Writes `results.json`, `results.md` and one
plot per clip into the output directory.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from . import estimate as est

MPH = 0.44704
HEADLINE_CUES = ("height", "width", "ground")
EDGE_MARGIN = 3.0  # px: boxes this close to the frame edge may be cut off


def usable(box, cam) -> bool:
    return (box is not None and box[0] > EDGE_MARGIN and box[1] > EDGE_MARGIN
            and box[2] < cam["width"] - EDGE_MARGIN and box[3] < cam["height"] - EDGE_MARGIN)


def score_track(truth, boxes):
    """Fit every cue on one box track; return per-cue metrics and curves."""
    cam = est.Camera.from_truth(truth["camera"])
    dims = truth["car"]
    outline = tuple(tuple(p) for p in dims["footprint"])
    # Same true size three ways: full outline, bounding rectangle, and width alone.
    cars = {
        "height": est.CarSize(dims["length"], dims["width"], dims["height"], outline),
        "ground": est.CarSize(dims["length"], dims["width"], dims["height"], outline),
        "width": est.CarSize(dims["length"], dims["width"], dims["height"], outline),
        "width_rect": est.CarSize(dims["length"], dims["width"], dims["height"]),
        "width_naive": est.CarSize(dims["length"], dims["width"], dims["height"]),
    }
    road = tuple(truth["road_dir"])
    frames = truth["frames"]
    heading = truth["clip"]["heading"]
    degree = 1 if truth["clip"].get("accel", 0) == 0 else 2
    keep = [k for k, f in enumerate(frames) if f["in_frame"] and usable(boxes[k], truth["camera"])]
    ts = [frames[k]["t"] for k in keep]
    out = {"frames_used": len(keep), "frames_total": len(frames), "degree": degree, "cues": {}}
    if len(keep) < 10:
        return out
    for label, car in cars.items():
        cue = "width" if label == "width_rect" else label
        t_c, s_c = est.track_positions(cam, car, road, ts, [boxes[k] for k in keep], cue, heading)
        if len(t_c) < 10:
            continue
        fit = est.fit_track(t_c, s_c, degree)
        v_true = [heading * frames[k]["speed"] for k in keep]
        v_est = [fit.velocity(t) for t in ts]
        mean_true = sum(v_true) / len(v_true)
        out["cues"][label] = {
            "mean_speed_mph": abs(sum(v_est) / len(v_est)) / MPH,
            "true_mean_speed_mph": abs(mean_true) / MPH,
            "mean_err_pct": 100 * (sum(v_est) / len(v_est) - mean_true) / mean_true,
            "worst_err_pct": max((100 * (e - t) / t for e, t in zip(v_est, v_true)), key=abs),
            "curve": {"t": t_c, "s": s_c, "v_fit": [fit.velocity(t) for t in t_c]},
        }
    return out


def box_bias(truth, boxes):
    """Mean detector-minus-truth box error in pixels, and relative size error."""
    rows = [(f["box"], b) for f, b in zip(truth["frames"], boxes)
            if f["in_frame"] and usable(b, truth["camera"])]
    if not rows:
        return {}
    n = len(rows)
    return {
        "width_px": sum((b[2] - b[0]) - (g[2] - g[0]) for g, b in rows) / n,
        "height_px": sum((b[3] - b[1]) - (g[3] - g[1]) for g, b in rows) / n,
        "bottom_px": sum(b[3] - g[3] for g, b in rows) / n,
        "width_pct": 100 * sum(((b[2] - b[0]) / (g[2] - g[0]) - 1) for g, b in rows) / n,
        "height_pct": 100 * sum(((b[3] - b[1]) / (g[3] - g[1]) - 1) for g, b in rows) / n,
    }


def plot_clip(path, truth, results):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    frames = truth["frames"]
    heading = truth["clip"]["heading"]
    t_all = [f["t"] for f in frames]
    s_at = {round(f["t"], 6): f["s"] for f in frames}
    fig, axes = plt.subplots(len(results), 2, figsize=(12, 3.4 * len(results)), squeeze=False)
    for row, (source, res) in zip(axes, results.items()):
        for cue in HEADLINE_CUES:
            c = res["cues"].get(cue)
            if not c:
                continue
            curve = c["curve"]
            resid = [s - s_at[round(t, 6)] for t, s in zip(curve["t"], curve["s"])]
            row[0].plot(curve["t"], resid, ".", ms=3, label=cue)
            row[1].plot(curve["t"], [abs(v) / MPH for v in curve["v_fit"]],
                        label=f"{cue} ({c['mean_err_pct']:+.2f} %)")
        row[1].plot(t_all, [f["speed"] / MPH for f in frames], "k--", lw=1, label="truth")
        row[0].set_ylabel("range error (m)")
        row[0].set_title(f"{truth['clip']['name']} / {source}: per-frame range minus truth")
        row[1].set_ylabel("speed (mph)")
        row[1].set_title("fitted speed" + (" (approaching)" if heading < 0 else " (receding)"))
        for ax in row:
            ax.set_xlabel("time (s)")
            ax.grid(alpha=0.3)
            ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def encode_video(clip_dir: Path, fps: int):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i",
         str(clip_dir / "frames" / "%04d.png"), "-c:v", "libx264", "-crf", "14",
         "-pix_fmt", "yuv420p", str(clip_dir / "video.mp4")], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--detectors", default="yolo26n,rfdetr-nano",
                    help="comma-separated; empty string scores ground-truth boxes only")
    ap.add_argument("--force", action="store_true", help="ignore cached detections")
    ap.add_argument("--video", action="store_true", help="also encode video.mp4 per clip")
    args = ap.parse_args()
    detectors = [d for d in args.detectors.split(",") if d]

    all_results = {}
    lines = ["| Clip | Boxes | Frames | True mean mph | Height | Ground | Width, true outline | Width, L x W rectangle | Width, face-on |"
             " Box bias w / h / bottom (px) |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for truth_path in sorted(args.out_dir.glob("*/truth.json")):
        clip_dir = truth_path.parent
        truth = json.loads(truth_path.read_text())
        name = truth["clip"]["name"]
        sources = {"truth": [f["box"] for f in truth["frames"]]}
        if detectors:
            from . import detect

            for d in detectors:
                sources[d] = [b[:4] if b else None for b in detect.detect_clip(clip_dir, d, args.force)]
        results = {}
        for source, boxes in sources.items():
            res = score_track(truth, boxes)
            res["box_bias"] = box_bias(truth, boxes) if source != "truth" else {}
            results[source] = res

            def cell(cue):
                c = res["cues"].get(cue)
                return f"{c['mean_err_pct']:+.2f} % (worst {c['worst_err_pct']:+.2f})" if c else "n/a"

            b = res["box_bias"]
            bias = f"{b['width_px']:+.1f} / {b['height_px']:+.1f} / {b['bottom_px']:+.1f}" if b else ""
            true_mph = next(iter(res["cues"].values()))["true_mean_speed_mph"] if res["cues"] else 0
            lines.append(f"| {name} | {source} | {res['frames_used']}/{res['frames_total']} | "
                         f"{true_mph:.1f} | {cell('height')} | {cell('ground')} | {cell('width')} | "
                         f"{cell('width_rect')} | {cell('width_naive')} | {bias} |")
        plot_clip(clip_dir.parent / f"{name}.png", truth, results)
        if args.video:
            encode_video(clip_dir, truth["camera"]["fps"])
        for res in results.values():
            for c in res["cues"].values():
                del c["curve"]
        all_results[name] = results

    table = "\n".join(lines)
    (args.out_dir / "results.json").write_text(json.dumps(all_results, indent=1))
    (args.out_dir / "results.md").write_text(
        "Speed error by cue: mean over the track, and the worst instant.\n\n" + table + "\n")
    print(table)


if __name__ == "__main__":
    main()
