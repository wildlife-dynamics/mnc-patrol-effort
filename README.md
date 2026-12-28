# MNC Patrol Effort

![Patrol coverage on a 1 km grid (made-up test data)](resources/thumbnail.png)

*Patrol coverage from made-up patrols on a 1 km grid. Every image in this repository is made from
synthetic data, not from Mara North Conservancy's patrols.*

Where and how much Mara North Conservancy's rangers patrol, from the patrols recorded in
EarthRanger. It maps patrol coverage on a 1 km grid, overall and for foot, vehicle and motorbike
patrols; totals patrols, distance and time per transport and per ranger; counts patrols by
purpose; works out how much of each conservancy was patrolled; and charts the events recorded.

Documentation: **[wildlife-dynamics.github.io/mnc-patrol-effort](https://wildlife-dynamics.github.io/mnc-patrol-effort/)**
(User Guide and Troubleshooting).

## What it produces

| Widget | What it shows |
|---|---|
| **Patrol Coverage Map** | The conservancies in 1 km cells, each coloured by how many patrols crossed it (five classes, red for few to green for many) |
| **Patrol Effort by Transport** | Patrols, distance (km) and time on patrol (h) for foot, vehicle and motorbike patrols |
| **Foot / Vehicle / Motorbike Patrol Coverage Map** | The coverage map for each transport on its own |
| **Patrols by Purpose** | Patrols per purpose (Routine, Night, Cattle monitoring, ...) |
| **Patrol Effort by Ranger** | Patrols, distance and time per ranger. Each participant gets the patrol's full distance and time within the time range |
| **Ranger Shifts by Patrol Purpose** | Per ranger, the number of shifts (days or nights) on patrols of each purpose ticked on the form, plus their total. Night and Joint by default |
| **Patrol Coverage by Conservancy** | Each conservancy's area, the area of its 1 km cells that patrols crossed, and that as a percentage |

Every table is in order of its first column: names A to Z, dates oldest first. Click a column
heading in the dashboard to sort by another column.
| **Events Recorded** | Events recorded per period, as a line chart |

The events chart groups by the period on the form. **Auto**, the default, picks it from the span
the events cover, first to last, within the time range: up to 2 months by day, up to 6 months by
week, up to 5 years by month, longer by year. Dates are counted in the time zone chosen on the form
(Africa/Nairobi for Mara North).

**Downloads.** Each table has a download button in its widget, and the dashboard's Files list
offers every table as a CSV and every map and chart as a PNG:

| File | Contents |
|---|---|
| `patrol_coverage_map.png` | Patrol Coverage Map |
| `patrol_effort_by_transport.csv` | Patrol Effort by Transport |
| `foot_patrol_coverage_map.png`, `vehicle_patrol_coverage_map.png`, `motorbike_patrol_coverage_map.png` | The coverage map per transport |
| `patrols_by_purpose.csv` | Patrols by Purpose |
| `patrol_effort_by_ranger.csv` | Patrol Effort by Ranger |
| `ranger_shifts.csv` | Ranger Shifts by Patrol Purpose |
| `patrol_coverage_by_conservancy.csv` | Patrol Coverage by Conservancy |
| `events_recorded_chart.png` | Events Recorded |
| `events_per_day.csv`, `events_per_day_by_type.csv` | Events per day, in all and per event type |

The results folder (`ECOSCOPE_WORKFLOWS_RESULTS`) also holds each map, chart and table as HTML. A
transport with no patrols in the period leaves its map empty and its PNG out of the list; the rest
of the report still runs.

![Foot patrol coverage (made-up test data)](resources/preview-foot.png)

![Patrol effort by transport and by ranger (made-up test data)](resources/preview-tables.png)

## Requirements

- An EarthRanger data source for Mara North Conservancy, with read access to patrols, their
  tracks and events.
- Each patrol's transport, purpose and participants recorded in one of the three places Mara North
  has used (see below). Patrols with none of them are left out.

## Where a patrol's details come from

Mara North has recorded a patrol's transport, purpose and participants in three places over time,
and the workflow reads all three, so a report can span the changes:

| Where | Used | Fields |
|---|---|---|
| **Patrol Information** form (`patrol_information` events, linked to the patrol) | until late 2025 | `transport_type`, `patrol_purpose`, `participants` |
| **Patrol info** form (`patrol_info` events, linked to the patrol) | from late 2025 | `patrolinfomation_transporttype`, `patrolinfomation_patrolpurpose`, `patrolinfomation_participants` |
| **The patrol itself** (the patrol leg's details) | from December 2026 | `transport_type`, `patrol_purpose`, `participants` |

When a patrol has details in more than one place, the patrol itself comes first, then its forms
oldest first: the first one with a transport decides the transport, and the same for the purpose.
Participants are everyone named in any of them. A form linked to two patrols counts for both.

## Quick start

1. In Ecoscope, add this repository as a workflow template:
   `https://github.com/wildlife-dynamics/mnc-patrol-effort.git`
2. Open **MNC Patrol Effort** and fill in the form:

   | Card | Field | What to enter |
   |---|---|---|
   | Workflow Details | Workflow Name *(required)* | A name for this run, e.g. `Patrol effort, October 2026` |
   | | Workflow Description | Optional notes |
   | Time Range | Since, Until *(required)* | The first and last day to report on |
   | | Timezone | Africa/Nairobi. Dates are counted in this time zone; left empty, in UTC |
   | Connect to EarthRanger | Data Source *(required)* | Your Mara North EarthRanger data source |
   | Time Period for Charts | Time Frequency | Auto (default: from the span of the events), or Day, Week, Month, Quarter or Year |

3. Click **Submit**. Most of the run is fetching each patrol's track, one patrol at a time: about
   2 seconds a patrol, so a month of Mara North's patrols takes a few minutes and a year can take
   most of an hour.

The [User Guide](https://wildlife-dynamics.github.io/mnc-patrol-effort/user-guide.html) has each
step in detail and explains every map and table.

## How the numbers are worked out

1. Load the Mara North conservancy boundaries and the parcels across the river, which ship with
   `ecoscope-workflows-ext-mnc`.
2. Fetch every event in the time range. The events chart and CSVs leave out distance-count records
   and airstrip operations, which are logged in bulk, and name each event type as EarthRanger
   shows it.
3. Fetch the finished patrols in the time range, of every type, including patrols that started
   before it or ended after it, and their legs.
4. Read each patrol's transport, purpose and participants (`get_patrol_details`) from its legs and
   its Patrol Information and Patrol info forms, as above. The stored codes are shown by the names
   EarthRanger gives them in Mara North's choice lists (`get_choice_names`: transport, patrol
   purpose and the employee list), whichever of the three places they came from, so
   `human_wildlife_conflict_response` reads "HWC response" and a ranger appears under one name. A
   code that isn't on its list is made readable instead (`snare_sweep` → Snare Sweep). A patrol with no transport or purpose
   shows *Not recorded* for it; a patrol with no details at all is left out.
5. Fetch each patrol's track and turn it into segments (`relocations_to_trajectory`). Segments
   outside the limits for the patrol's transport are dropped as GPS errors or pauses:

   | Transport | Speed | Longest segment | Longest gap between fixes |
   |---|---|---|---|
   | Foot | 0.5 to 9 km/h | 5 km | 4 h |
   | Vehicle, Motorbike | 10 to 100 km/h | 5 km | 5 h |
   | Not recorded | 0.5 to 100 km/h | 5 km | 5 h |

   Each segment is then cut to its patrol leg within the time range
   (`clip_patrol_tracks_to_legs`): the line drawn across a pause between two legs, and any track
   before the time range or after it, are left out with their distance and time.

6. **Effort by transport:** patrols, distance and time on patrol (the segments' durations) per
   transport.
7. **Effort by ranger:** each patrol's distance and time, credited in full to every participant.
   Three rangers on one 10 km patrol each get 10 km.
   **Shifts by patrol purpose** (`count_shifts_by_category`): each patrol leg in the time range
   with its patrol's purpose and participants; per ranger, the distinct shifts on patrols of each
   purpose ticked on the form. A Night leg counts only if it starts between 20:00 and 05:00
   Nairobi time and belongs to the night that began that evening; other purposes count at any
   hour, by calendar day. A day and a night on the same date are two shifts.
8. **Coverage maps** (`create_meshgrid` and `summarize_patrol_grid`): the conservancies in 1 km
   cells, cut to the conservancy boundary at the edges; a cell's value is the number of patrols
   whose segments cross it. The colours split the counts into five classes at the natural breaks
   in the data (k-means, seeded, so the same data always gives the same classes), so a few busy
   tracks don't push every other cell into the lowest class. With fewer than five different
   counts (a transport with only a handful of patrols), there are as many classes as counts. Cells no patrol crossed are left out. Hovering a cell also shows its visits (a patrol
   that leaves the cell for 30 minutes or more and comes back counts again) and the distance and
   time patrolled inside it.
9. **Coverage by conservancy** (`compute_patrol_occupancy`): the area of each conservancy covered
   by crossed cells, in Web Mercator (EPSG:3857) km², and that as a percentage of the conservancy.

A patrol that started before the time range or ended after it counts as one patrol, but only
its track inside the time range counts towards distance, time and coverage. So a patrol that was
left open for weeks and closed late adds only its in-range days to a monthly report, not
everything since it started. Within the time range its distance and time are still only those of
the segments that pass the filters above.

## Development

The workflow package (`ecoscope-workflows-mnc-patrol-effort-workflow/`) is generated from
[`spec.yaml`](spec.yaml). After editing the spec, recompile and commit the result:

```bash
pixi run --manifest-path pixi.toml --locked bash -c "./dev/recompile.sh --update"
```

It runs on `ecoscope-platform` 2.52.0, `ecoscope-workflows-ext-custom` 0.4.2 (the events chart,
the Auto time frequency and the PNG export) and `ecoscope-workflows-ext-mnc` 2.0.0 (the map
layers, the patrol details, the coverage grid and patrolled area). `pydeck` is listed in the spec
only so that ext-custom's copy comes from conda-forge.

### Test cases

[`test-cases.yaml`](test-cases.yaml) has three:

- **`mock`**: offline, no EarthRanger. It replays made-up patrols, legs, tracks and forms from
  `dev/mock-io/`, written by [`dev/fixtures/build_mock_fixtures.py`](dev/fixtures/build_mock_fixtures.py)
  (seeded; October to December 2026). October's patrols use the Patrol Information form,
  November's the Patrol info form, December's the patrol itself, and a few have no details.
- **`mock-utc`**: the same data with no time zone (UTC dates).
- **`mnc-live`**: the real patrols, through a data source named `mnc`. For checks on your own
  machine only.

CI runs the two mock cases on Linux, macOS and Windows.

```bash
./dev/pytest-cli.sh mnc_patrol_effort --all --mock-only
# rebuild the made-up patrols
pixi run --manifest-path ecoscope-workflows-mnc-patrol-effort-workflow/pixi.toml \
    python dev/fixtures/build_mock_fixtures.py
```

The thumbnail (`resources/thumbnail.png`), the catalog preview images (`resources/preview-*.png`)
and the images in `docs/assets/` are drawn by
[`dev/thumbnail/make_thumbnail.py`](dev/thumbnail/make_thumbnail.py). The maps run the spec's own
coverage-map steps on made-up patrols over the Mara census blocks of the MEP-DEV test
EarthRanger, so no image shows Mara North's boundaries or patrols; the tables come from the `mock`
case, so run that first:

```bash
./dev/pytest-cli.sh mnc_patrol_effort --case mock --mock-only
pixi run --manifest-path ecoscope-workflows-mnc-patrol-effort-workflow/pixi.toml \
    python dev/thumbnail/make_thumbnail.py
```

## License

[BSD 3-Clause](LICENSE)
