"""Draw the catalog thumbnail and the guide's map from made-up patrols on MEP-DEV regions.

The mock test case maps the Mara North conservancies that ship with ext-mnc, and those stay out of
published images. So the images are drawn here instead: the regions are the eight 2005-2010
"Mara Census Blocks" of the MEP-DEV test EarthRanger (recorded by subject-occupancy-roi's
``dev/fixtures/record_mep_dev_regions.py`` into ``mara-census-blocks.parquet``), and the patrols
are made up (seeded): foot patrols looping out from four ranger posts in the "Mara North" block,
vehicle and motorbike patrols along a few tracks between them.

The coverage map is drawn by the workflow's own steps, read from ``spec.yaml`` (grid, classes,
colours, layers, base maps, map), so the images follow the spec's styling. Writes:

- ``resources/thumbnail.png`` and ``docs/assets/coverage-map.png``: the overall coverage map;
- ``resources/preview-foot.png``: the foot patrol coverage map;
- ``docs/assets/effort-tables.png`` and ``resources/preview-tables.png``: the transport and ranger tables of the ``mock`` case, which
  has to have been run first (``./dev/pytest-cli.sh mnc_patrol_effort --case mock --mock-only``).

From the repo root, after compiling:

    pixi run --manifest-path ecoscope-workflows-mnc-patrol-effort-workflow/pixi.toml \\
        python dev/thumbnail/make_thumbnail.py
"""

from __future__ import annotations

import importlib
import pkgutil
import re
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import yaml
from shapely.geometry import LineString, Point

SEED = 20261225
PERIOD_START = pd.Timestamp("2026-10-01", tz="UTC")
PERIOD_END = pd.Timestamp("2026-12-31 23:59:59", tz="UTC")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BLOCKS = HERE / "mara-census-blocks.parquet"
MOCK_RESULTS = Path("/tmp/workflow-test-results") / "mnc_patrol_effort" / "mock"

PATROL_BLOCK = "Mara North"
# Ranger posts (lon, lat) inside the Mara North block.
POSTS = [(35.105, -1.300), (35.170, -1.230), (35.215, -1.150), (35.080, -1.200)]
UTM = "EPSG:32736"
MAX_PNG_BYTES = 1_000_000
REF = re.compile(r"^\$\{\{\s*workflow\.(\w+)\.return\s*\}\}$")


# --- made-up patrols -------------------------------------------------------------------------


def _chaikin(points: np.ndarray, rounds: int = 3) -> np.ndarray:
    for _ in range(rounds):
        q = 0.75 * points[:-1] + 0.25 * points[1:]
        r = 0.25 * points[:-1] + 0.75 * points[1:]
        points = np.vstack([np.column_stack([q, r]).reshape(-1, 2), points[-1:]])
    return points


def _densify(line: np.ndarray, step_m: float) -> np.ndarray:
    seg = np.hypot(*np.diff(line, axis=0).T)
    at = np.concatenate([[0], np.cumsum(seg)])
    where = np.arange(0, at[-1], step_m)
    return np.column_stack(
        [np.interp(where, at, line[:, 0]), np.interp(where, at, line[:, 1])]
    )


def _foot_loop(rng, post_xy) -> np.ndarray:
    """An irregular loop out from a post and back, in metres."""
    radius = float(rng.uniform(1500, 5500))
    heading = float(rng.uniform(0, 2 * np.pi))
    angles = np.linspace(0, 2 * np.pi, 9)
    radii = (
        radius * rng.uniform(0.5, 1.2, size=angles.size) * (1 - 0.6 * np.cos(angles))
    )
    ring = np.column_stack(
        [radii * np.cos(angles + heading), radii * np.sin(angles + heading)]
    )
    ring = ring - ring[0]
    ring[-1] = 0
    return post_xy + _chaikin(ring)


def _tracks(rng, posts_xy) -> list[np.ndarray]:
    """Wandering tracks between the posts, which the vehicle patrols follow."""
    tracks = []
    for a, b in [(0, 1), (1, 2), (0, 3), (3, 2), (0, 2)]:
        start, end = posts_xy[a], posts_xy[b]
        n = 7
        line = np.linspace(start, end, n)
        normal = np.array([-(end - start)[1], (end - start)[0]]) / np.hypot(
            *(end - start)
        )
        line[1:-1] += normal * rng.normal(0, 1200, size=(n - 2, 1))
        tracks.append(_chaikin(line))
    return tracks


def made_up_trajectories(block: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Segments of made-up patrols, as relocations_to_trajectory would give them."""
    rng = np.random.default_rng(SEED)
    posts_xy = np.array(
        gpd.GeoSeries([Point(p) for p in POSTS], crs=4326)
        .to_crs(UTM)
        .apply(lambda p: (p.x, p.y))
        .tolist()
    )
    area = block.to_crs(UTM).union_all()
    roads = _tracks(rng, posts_xy)
    rows = []
    patrol = 0
    plans = ["Foot"] * 170 + ["Vehicle"] * 22 + ["Motorbike"] * 14
    for transport in plans:
        patrol += 1
        # One patrol a day or so through October to December, each starting at 07:00.
        clock = PERIOD_START + pd.Timedelta(hours=float(7 + 10 * patrol))
        if transport == "Foot":
            line = _foot_loop(rng, posts_xy[rng.integers(len(posts_xy))])
            step, speed = 60.0, rng.uniform(3, 5)
        else:
            road = roads[rng.integers(len(roads))]
            cut = rng.uniform(0.4, 1.0)
            line = road[: max(3, int(len(road) * cut))]
            # Vehicles keep to the tracks but not to one line: a few hundred metres either side.
            line = np.vstack([line, line[::-1]]) + rng.normal(0, 400, size=(1, 2))
            step, speed = (
                250.0,
                rng.uniform(18, 35) if transport == "Vehicle" else rng.uniform(15, 30),
            )
        pts = _densify(line, step) + rng.normal(0, 8, size=(1, 2))
        pts = np.array([p for p in pts if area.contains(Point(p))])
        for p, q in zip(pts[:-1], pts[1:]):
            dist = float(np.hypot(*(q - p)))
            if dist < 1:
                continue
            seconds = float(dist / (speed / 3.6))
            rows.append(
                {
                    "patrol_id": f"patrol-{patrol:03d}",
                    "transport_type": transport,
                    "segment_start": clock,
                    "segment_end": clock + pd.Timedelta(seconds=seconds),
                    "dist_meters": dist,
                    "timespan_seconds": seconds,
                    "geometry": LineString([p, q]),
                }
            )
            clock += pd.Timedelta(seconds=seconds)
    return gpd.GeoDataFrame(rows, crs=UTM).to_crs(4326)


# --- the workflow's own steps ----------------------------------------------------------------


def _task_index() -> dict:
    index: dict = {}
    for package in (
        "ecoscope.platform.tasks",
        "ecoscope_workflows_ext_custom.tasks",
        "ecoscope_workflows_ext_mnc.tasks",
    ):
        root = importlib.import_module(package)
        for info in pkgutil.walk_packages(root.__path__, package + "."):
            try:
                module = importlib.import_module(info.name)
            except Exception:
                continue
            for name, value in vars(module).items():
                if callable(value) and getattr(value, "__module__", "").startswith(
                    package
                ):
                    index.setdefault(name, value)
    return index


class Steps:
    def __init__(self) -> None:
        from wt_task import task

        spec = yaml.safe_load((ROOT / "spec.yaml").read_text())
        self.steps = {s["id"]: s for s in spec["workflow"] if "id" in s}
        self.tasks = _task_index()
        self.task = task
        self.results: dict = {}

    def _func(self, name: str):
        if "." in name:
            module, _, attr = name.rpartition(".")
            return getattr(importlib.import_module(module), attr)
        return self.tasks[name]

    def _resolve(self, value):
        if isinstance(value, str) and (m := REF.match(value)):
            return self.results[m.group(1)]
        if isinstance(value, list):
            return [self._resolve(v) for v in value]
        if isinstance(value, dict):
            return {k: self._resolve(v) for k, v in value.items()}
        return value

    def run(self, step_id: str, **override):
        step = self.steps[step_id]
        partial = {
            k: v for k, v in (step.get("partial") or {}).items() if k not in override
        }
        kwargs = {k: self._resolve(v) for k, v in partial.items()} | override
        out = self.task(self._func(step["task"])).validate().call(**kwargs)
        self.results[step_id] = out
        return out

    def set(self, step_id: str, value) -> None:
        self.results[step_id] = value


def coverage_map(steps: Steps, trajs: gpd.GeoDataFrame, prefix: str) -> str:
    """Run one coverage map's steps from the spec (``grid_all_*`` or ``grid_foot_*``)."""
    steps.set("patrol_tracks", trajs)
    steps.set(f"trajs_{prefix}", trajs)
    for suffix in (
        "",
        "_patrolled",
        "_4326",
        "_classes",
        "_colors",
        "_rounded",
        "_named",
        "_layer",
        "_combined",
        "_map",
    ):
        step_id = f"grid_{prefix}{suffix}"
        if suffix == "_combined":
            # No parcels layer: the parcels are Mara North's own shapes.
            steps.run(
                step_id, static_layers=[steps.results["create_conservancy_layer"]]
            )
        else:
            steps.run(step_id)
    return steps.results[f"grid_{prefix}_map"]


# --- screenshots -----------------------------------------------------------------------------


def shrink(path: Path) -> None:
    """Keep a large map picture at 2560 x 1440 but on 256 colours: about a quarter of the bytes.

    Satellite imagery makes a full-colour PNG 3-4 MB. Small pictures (tables) are left as they are.
    """
    from PIL import Image

    if path.stat().st_size <= MAX_PNG_BYTES:
        return
    with Image.open(path) as src:
        im = src.convert("RGB")
    im.quantize(colors=256, method=Image.Quantize.FASTOCTREE).save(path, optimize=True)


def screenshot(
    html: str | Path,
    out: Path,
    width: int = 1600,
    height: int = 900,
    wait_ms: int = 20000,
) -> None:
    """2560 x 1440 at a scale of 1.6; a page at 1280 x 720 leaves an unloaded strip of tiles."""
    from playwright.sync_api import sync_playwright

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page_path = Path(html) if isinstance(html, Path) else Path(tmp) / "page.html"
        if not isinstance(html, Path):
            page_path.write_text(html)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(
                viewport={"width": width, "height": height}, device_scale_factor=1.6
            )
            page.goto(page_path.as_uri())
            page.wait_for_timeout(wait_ms)
            page.screenshot(path=str(out))
            browser.close()
    shrink(out)
    print(f"wrote {out.relative_to(ROOT)}")


def tables_page() -> str:
    """The mock case's transport and ranger tables side by side."""
    parts = []
    for name, title in [
        ("patrol_effort_by_transport", "Patrol Effort by Transport"),
        ("patrol_effort_by_ranger", "Patrol Effort by Ranger"),
    ]:
        df = pd.read_csv(MOCK_RESULTS / f"{name}.csv")
        parts.append(
            f"<section><h2>{title}</h2>{df.to_html(index=False, border=0)}</section>"
        )
    style = """
      body { font: 15px/1.4 -apple-system, 'Segoe UI', Roboto, sans-serif; color: #1f2933;
             background: #f4f6f3; margin: 0; padding: 40px; display: flex; gap: 40px; }
      section { background: #fff; border-radius: 8px; padding: 20px 24px; flex: 1;
                box-shadow: 0 1px 3px rgba(0,0,0,.08); }
      h2 { font-size: 18px; margin: 0 0 12px; }
      table { border-collapse: collapse; width: 100%; }
      th { text-align: left; font-weight: 600; border-bottom: 2px solid #d9dee3; padding: 8px 10px; }
      td { border-bottom: 1px solid #eceff1; padding: 7px 10px; font-variant-numeric: tabular-nums; }
    """
    return f"<html><head><meta charset='utf-8'><style>{style}</style></head><body>{''.join(parts)}</body></html>"


def main() -> None:
    blocks = gpd.read_parquet(BLOCKS)
    patrol_block = blocks[blocks["name"] == PATROL_BLOCK]
    trajs = made_up_trajectories(patrol_block)
    print(f"{trajs['patrol_id'].nunique()} made-up patrols, {len(trajs)} segments")

    steps = Steps()
    steps.run("configure_base_maps")
    steps.set("filter_conservancy_boundary", blocks)
    steps.set(
        "name_conservancy_boundary", blocks.rename(columns={"name": "Conservancy"})
    )
    steps.run("create_conservancy_layer")
    steps.run(
        "time_range",
        since=PERIOD_START.to_pydatetime(),
        until=PERIOD_END.to_pydatetime(),
    )
    steps.run("coverage_meshgrid")
    # Framed on the patrols: the MEP-DEV block is larger than the conservancy the spec frames.
    steps.set("filter_mara_north", patrol_block)
    steps.run("zoom_to_envelope", gdf=trajs, expansion_factor=1.6)
    steps.run("gdf_image_extent")

    overall = coverage_map(steps, trajs, "all")
    screenshot(overall, ROOT / "resources" / "thumbnail.png")
    screenshot(overall, ROOT / "docs" / "assets" / "coverage-map.png")
    foot = coverage_map(
        steps, trajs[trajs["transport_type"] == "Foot"].reset_index(drop=True), "foot"
    )
    screenshot(foot, ROOT / "resources" / "preview-foot.png")

    if (MOCK_RESULTS / "patrol_effort_by_transport.csv").exists():
        tables = tables_page()
        screenshot(
            tables,
            ROOT / "docs" / "assets" / "effort-tables.png",
            height=600,
            wait_ms=500,
        )
        screenshot(
            tables, ROOT / "resources" / "preview-tables.png", height=600, wait_ms=500
        )
    else:
        print(
            f"no mock results in {MOCK_RESULTS}: run the mock case first for effort-tables.png"
        )


if __name__ == "__main__":
    main()
