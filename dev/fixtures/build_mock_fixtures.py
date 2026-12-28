"""Build the synthetic Mara North patrols that mock-IO test runs use.

With ``mock_io: true``, ``dev/pytest-cli.sh`` serves the files written here in place of the four
EarthRanger steps, so a run never calls EarthRanger:

- ``get_events``: ``patrol-events.example-return.parquet``, the patrol info forms and other events;
- ``get_event_type_display_names_from_events``: ``patrol-events-named.example-return.parquet``,
  the same events with the names EarthRanger shows for their types;
- ``get_patrols``: ``patrols.example-return.parquet``;
- ``get_patrol_segments_from_patrols_df``: ``patrol-legs.example-return.parquet``, one leg per
  patrol, with ``patrol_segment_details`` as a JSON string as EarthRanger sends it;
- ``get_patrol_observations_from_patrols_df``: ``patrol-observations.example-return.parquet``.
- ``get_choice_names``: ``choice-names.example-return.parquet``, the names EarthRanger would give
  the codes (purposes as on Mara North's list, e.g. "Cattle monitoring"; made-up ranger names).

Everything in it is made up (seeded, so a rebuild writes the same data), from 1 October to
31 December 2026 in Nairobi time, and follows how Mara North records patrols (checked in
December 2026):

- October: patrols described on the old "Patrol Information" form (``patrol_information``:
  ``participants``, ``patrol_purpose``, ``transport_type``).
- November: the "Patrol info" form that replaced it (``patrol_info``, the same fields under
  ``patrolinfomation_*`` keys). One patrol has two forms (the earlier one decides its transport
  and purpose; the participants of both count), and one form is linked to two patrols.
- December: the details are on the patrol itself (``patrol_segment_details``); two of these
  patrols also have a form that agrees with them.
- A few patrols in every month have no details anywhere and are left out of the report.

Participants are made-up rangers (``ranger_a`` to ``ranger_l``). Tracks are random walks inside
Mara North at foot, vehicle or motorbike speed; the map layers themselves ship with ext-mnc. The
test cases in ``test-cases.yaml`` cover these dates; change both together.

From the repo root, after compiling:

    pixi run --manifest-path ecoscope-workflows-mnc-patrol-effort-workflow/pixi.toml \\
        python dev/fixtures/build_mock_fixtures.py
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

SEED = 20261001
MOCK_IO = Path(__file__).resolve().parent.parent / "mock-io"
EVENTS = MOCK_IO / "patrol-events.example-return.parquet"
NAMED_EVENTS = MOCK_IO / "patrol-events-named.example-return.parquet"
PATROLS = MOCK_IO / "patrols.example-return.parquet"
LEGS = MOCK_IO / "patrol-legs.example-return.parquet"
OBSERVATIONS = MOCK_IO / "patrol-observations.example-return.parquet"
CHOICE_NAMES = MOCK_IO / "choice-names.example-return.parquet"

TZ = "Africa/Nairobi"
FIRST_DAY = pd.Timestamp("2026-10-01")
LAST_DAY = pd.Timestamp("2026-12-31")
SWITCH_TO_NEW_FORM = pd.Timestamp("2026-11-01")
SWITCH_TO_RECORD = pd.Timestamp("2026-12-01")

# Rough extent (lon/lat) of Mara North Conservancy; tracks stay inside it.
AREA = (35.06, -1.29, 35.22, -1.15)
EVENT_TYPE_NAMES = {
    "patrol_information": "Patrol Information",
    "patrol_info": "Patrol info",
    "illegal_grazing_rep": "Illegal Grazing",
    "elephant_sighting_rep": "Elephant Sighting",
    "snare_rep": "Snare",
    "airstrip_operations": "Airstrip Operations",
}
RANGERS = [f"ranger_{c}" for c in "abcdefghijkl"]
LEADERS = [
    "MNC Ranger Post 1",
    "MNC Ranger Post 2",
    "MNC Ranger Post 3",
    "MNC Ranger Post 4",
]
PURPOSES = {
    "routine": 10,
    "night": 3,
    "cattle_monitoring": 3,
    "joint": 1,
    "total_wildlife_count": 1,
}
# transport: (share, km/h range, minutes between fixes, hours on patrol)
TRANSPORT = {
    "foot": (5, (2.5, 5.0), 5, (2.5, 5.0)),
    "vehicle": (3, (15.0, 40.0), 2, (2.0, 4.0)),
    "motorbike": (2, (15.0, 35.0), 2, (1.5, 3.0)),
}


def _uid(rng: np.random.Generator) -> str:
    return str(uuid.UUID(int=int(rng.integers(0, 2**63))))


def _pick(rng: np.random.Generator, weights: dict) -> str:
    names = list(weights)
    p = np.array(
        [w if isinstance(w, (int, float)) else w[0] for w in weights.values()],
        dtype=float,
    )
    return str(rng.choice(names, p=p / p.sum()))


def _track(rng, start_utc, transport):
    """A random walk at the transport's speed, reflected back inside AREA."""
    _, speeds, step_min, hours = TRANSPORT[transport]
    n = int(float(rng.uniform(*hours)) * 60 / step_min)
    lon, lat = (
        float(rng.uniform(AREA[0] + 0.02, AREA[2] - 0.02)),
        float(rng.uniform(AREA[1] + 0.02, AREA[3] - 0.02)),
    )
    heading = float(rng.uniform(0, 2 * np.pi))
    points, times = [], []
    for i in range(n):
        points.append((lon, lat))
        times.append(
            start_utc
            + pd.Timedelta(minutes=step_min * i)
            + pd.Timedelta(seconds=int(rng.integers(0, 30)))
        )
        km = float(rng.uniform(*speeds)) * step_min / 60
        heading += float(rng.normal(0, 0.5))
        lon += km / 111.0 * np.cos(heading)
        lat += km / 111.0 * np.sin(heading)
        if not AREA[0] < lon < AREA[2]:
            heading = np.pi - heading
            lon = min(max(lon, AREA[0]), AREA[2])
        if not AREA[1] < lat < AREA[3]:
            heading = -heading
            lat = min(max(lat, AREA[1]), AREA[3])
    return points, times


def _patrols(rng):
    """The patrols, each with its transport, purpose, crew and where its details are kept."""
    patrols = []
    serial = 7000
    for day in pd.date_range(FIRST_DAY, LAST_DAY, freq="D"):
        for _ in range(int(rng.poisson(0.9))):
            serial += 1
            transport = _pick(rng, {k: v[0] for k, v in TRANSPORT.items()})
            hour = 19 if rng.random() < 0.15 else int(rng.integers(5, 10))
            start = (
                (day + pd.Timedelta(hours=hour, minutes=int(rng.integers(0, 60))))
                .tz_localize(TZ)
                .tz_convert("UTC")
            )
            crew = sorted(
                rng.choice(
                    RANGERS, size=int(rng.integers(1, 5)), replace=False
                ).tolist()
            )
            if rng.random() < 0.12:
                where = "none"
            elif day >= SWITCH_TO_RECORD:
                where = "record"
            elif day >= SWITCH_TO_NEW_FORM:
                where = "new form"
            else:
                where = "old form"
            patrols.append(
                {
                    "id": _uid(rng),
                    "serial": serial,
                    "start": start,
                    "transport": transport,
                    "purpose": _pick(rng, PURPOSES),
                    "crew": crew,
                    "leader": str(rng.choice(LEADERS)),
                    "where": where,
                }
            )
            # Night patrols go out after dark, inside the 20:00-05:00 night shift window. No extra
            # random draws, so the rest of the data stays as it was.
            if patrols[-1]["purpose"] == "night":
                local = start.tz_convert(TZ)
                patrols[-1]["start"] = (
                    (day + pd.Timedelta(hours=20, minutes=local.minute))
                    .tz_localize(TZ)
                    .tz_convert("UTC")
                )
    return patrols


def _form(rng, patrol, form, when, patrol_ids, **override):
    p = {**patrol, **override}
    if form == "patrol_information":
        details = {
            "participants": p["crew"],
            "patrol_purpose": p["purpose"],
            "transport_type": p["transport"],
            "person_who_authorized": [p["crew"][0]],
        }
    else:
        details = {
            "patrolinfomation_participants": p["crew"],
            "patrolinfomation_patrolpurpose": p["purpose"],
            "patrolinfomation_transporttype": p["transport"],
            "patrolinfomation_personwhoauthorised": p["crew"][0],
        }
    return {
        "id": _uid(rng),
        "time": when,
        "event_type": form,
        "event_category": "logistics",
        "reported_by": {"name": p["leader"]},
        "serial_number": 0,
        "created_at": when + pd.Timedelta(minutes=2),
        "event_details": details,
        "patrols": patrol_ids,
        "lon": None,
        "lat": None,
    }


def _other_event(rng, event_type, category, when):
    return {
        "id": _uid(rng),
        "time": when,
        "event_type": event_type,
        "event_category": category,
        "reported_by": {"name": str(rng.choice(LEADERS))},
        "serial_number": 0,
        "created_at": when + pd.Timedelta(minutes=5),
        "event_details": {"notes": "synthetic"},
        "patrols": [],
        "lon": float(rng.uniform(AREA[0], AREA[2])),
        "lat": float(rng.uniform(AREA[1], AREA[3])),
    }


def _events(rng, patrols):
    rows = []
    with_forms = [p for p in patrols if p["where"] in ("old form", "new form")]
    for p in with_forms:
        form = "patrol_information" if p["where"] == "old form" else "patrol_info"
        rows.append(
            _form(rng, p, form, p["start"] + pd.Timedelta(minutes=10), [p["id"]])
        )
    # One November patrol gets a second, later form with another transport and one more ranger:
    # the earlier form decides the transport, and both crews count.
    november = [p for p in with_forms if p["where"] == "new form"]
    first, second = november[0], november[1]
    rows.append(
        _form(
            rng,
            first,
            "patrol_info",
            first["start"] + pd.Timedelta(hours=1),
            [first["id"]],
            transport="motorbike" if first["transport"] != "motorbike" else "foot",
            crew=sorted(set(first["crew"]) | {"ranger_l"}),
        )
    )
    # One form linked to two patrols (a joint patrol).
    shared = _form(
        rng,
        second,
        "patrol_info",
        second["start"] + pd.Timedelta(minutes=20),
        [second["id"], november[2]["id"]],
    )
    rows.append(shared)
    # Two December patrols also have a form, which agrees with the patrol.
    for p in [p for p in patrols if p["where"] == "record"][:2]:
        rows.append(
            _form(
                rng, p, "patrol_info", p["start"] + pd.Timedelta(minutes=15), [p["id"]]
            )
        )
    # Other events: counted in the events chart; distance counts and airstrip operations are not.
    for day in pd.date_range(FIRST_DAY, LAST_DAY, freq="D"):
        local = day.tz_localize(TZ)
        for event_type, category, rate in [
            ("illegal_grazing_rep", "livestock", 1.5),
            ("elephant_sighting_rep", "wildlife", 1.0),
            ("snare_rep", "security", 0.2),
            ("airstrip_operations", "logistics", 3.0),
        ]:
            for _ in range(int(rng.poisson(rate))):
                when = (
                    local + pd.Timedelta(minutes=int(rng.integers(6 * 60, 18 * 60)))
                ).tz_convert("UTC")
                rows.append(_other_event(rng, event_type, category, when))
    return rows


def _legs_and_patrol_records(rng, patrols, tracks):
    legs, records = [], []
    for p in patrols:
        times = tracks[p["id"]][1]
        start, end = times[0], times[-1]
        details = {}
        if p["where"] == "record":
            details = {
                "participants": p["crew"],
                "patrol_purpose": p["purpose"],
                "transport_type": p["transport"],
                "person_who_authorized": p["crew"][0],
            }
        legs.append(
            {
                "patrol_id": p["id"],
                "patrol_serial_number": str(p["serial"]),
                "patrol_segment_id": _uid(rng),
                "patrol_type": "general",
                "patrol_subject": p["leader"],
                "segment_start": start,
                "segment_end": end,
                "leg_active_seconds": (end - start).total_seconds(),
                "leg_member_days": 0.0,
                "patrol_team": None,
                "patrol_members": [],
                "patrol_assets": [],
                "patrol_segment_details": json.dumps(details),
                "patrol_type_details": json.dumps({}),
                "patrol_elapsed_seconds": (end - start).total_seconds(),
            }
        )
        records.append(
            {
                "id": p["id"],
                "priority": 0,
                "state": "done",
                "objective": None,
                "serial_number": p["serial"],
                "title": "General",
                "files": [],
                "notes": [],
                "patrol_segments": [
                    {
                        "patrol_type": "general",
                        "time_range": {
                            "start_time": start.isoformat(),
                            "end_time": end.isoformat(),
                        },
                        "segment_details": json.dumps(details),
                    }
                ],
                "updates": [],
            }
        )
    return legs, records


def _observations(rng, patrols, tracks, subjects, leg_ids):
    rows = []
    for p in patrols:
        points, times = tracks[p["id"]]
        start, end = times[0], times[-1]
        for (lon, lat), t in zip(points, times):
            rows.append(
                {
                    "extra__id": _uid(rng),
                    "extra__location": {"latitude": lat, "longitude": lon},
                    "extra__created_at": t + pd.Timedelta(seconds=30),
                    "extra__recorded_at": t,
                    "extra__source": subjects[p["leader"]],
                    "extra__exclusion_flags": 0,
                    "extra__subject_id": subjects[p["leader"]],
                    "lon": lon,
                    "lat": lat,
                    "groupby_col": subjects[p["leader"]],
                    "fixtime": t,
                    "junk_status": False,
                    "patrol_id": p["id"],
                    "patrol_segment_id": leg_ids[p["id"]],
                    "patrol_title": "General",
                    "patrol_serial_number": p["serial"],
                    "patrol_start_time": start.tz_convert(TZ).isoformat(),
                    "patrol_end_time": end.tz_convert(TZ).isoformat(),
                    "patrol_type": "general-type-id",
                    "patrol_type__value": "general",
                    "patrol_type__display": "General",
                    "patrol_status": "done",
                    "patrol_subject": p["leader"],
                }
            )
    frame = pd.DataFrame(rows)
    return gpd.GeoDataFrame(
        frame.drop(columns=["lon", "lat"]),
        geometry=gpd.points_from_xy(frame["lon"], frame["lat"]),
        crs="EPSG:4326",
    )


# The names EarthRanger would show for the codes, as get_choice_names returns them. Purposes and
# transports are spelt as on Mara North's lists; one ranger's name differs from their code, as
# happens on real sites.
def _choice_names() -> pd.DataFrame:
    purposes = {
        "routine": "Routine",
        "night": "Night",
        "cattle_monitoring": "Cattle monitoring",
        "joint": "Joint",
        "total_wildlife_count": "Total wildlife count",
    }
    transports = {"foot": "Foot", "vehicle": "Vehicle", "motorbike": "Motorbike"}
    people = {r: r.replace("_", " ").title() for r in RANGERS}
    people["ranger_l"] = "Ranger Ella"
    rows = (
        [("patrol_purpose", k, v) for k, v in purposes.items()]
        + [("patrol_transport", k, v) for k, v in transports.items()]
        + [("Employee_list", k, v) for k, v in people.items()]
    )
    return pd.DataFrame(rows, columns=["field", "value", "display"])


def main() -> None:
    rng = np.random.default_rng(SEED)
    patrols = _patrols(rng)
    tracks = {p["id"]: _track(rng, p["start"], p["transport"]) for p in patrols}
    subjects = {leader: _uid(rng) for leader in LEADERS}

    event_rows = _events(rng, patrols)
    frame = pd.DataFrame(event_rows).sort_values("time", ignore_index=True)
    located = frame["lon"].notna()
    geometry = gpd.GeoSeries([None] * len(frame), crs="EPSG:4326")
    geometry[located] = gpd.points_from_xy(
        frame.loc[located, "lon"], frame.loc[located, "lat"]
    )
    events = gpd.GeoDataFrame(
        frame.drop(columns=["lon", "lat"]), geometry=geometry, crs="EPSG:4326"
    )

    legs, records = _legs_and_patrol_records(rng, patrols, tracks)
    leg_ids = {leg["patrol_id"]: leg["patrol_segment_id"] for leg in legs}
    observations = _observations(rng, patrols, tracks, subjects, leg_ids)

    MOCK_IO.mkdir(parents=True, exist_ok=True)
    events.to_parquet(EVENTS)
    named = events.copy()
    named["event_type_display"] = named["event_type"].map(EVENT_TYPE_NAMES)
    named.to_parquet(NAMED_EVENTS)
    pd.DataFrame(records).to_parquet(PATROLS)
    pd.DataFrame(legs).to_parquet(LEGS)
    observations.to_parquet(OBSERVATIONS)
    _choice_names().to_parquet(CHOICE_NAMES)

    where = pd.Series([p["where"] for p in patrols]).value_counts().to_dict()
    print(f"{len(patrols)} patrols by where their details are kept: {where}")
    print(f"{len(events)} events: {events['event_type'].value_counts().to_dict()}")
    print(f"{len(observations)} observations")
    for path in (EVENTS, NAMED_EVENTS, PATROLS, LEGS, OBSERVATIONS, CHOICE_NAMES):
        print(f"  {path.name}: {path.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
