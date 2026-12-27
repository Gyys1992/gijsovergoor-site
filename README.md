# gijsovergoor-site

A static site generator for the site owner's academic website. Public
content is sourced from a private Vault via a sanitized, owner-approved
snapshot: nothing in the private Vault is read by the build or deploy
path, only the committed, reviewed `data/public/snapshot.yaml` is.

## Install

```bash
python -m pip install --editable ".[dev]"
```

## Update cycle

Routine content updates follow this cycle:

1. Update Vault records.
2. `python -m site_builder.update`
3. Review `review/public-content-inventory.md` and the logged snapshot
   diff.
4. `python -m site_builder.approve`
5. `python -m site_builder.update` (now passes)
6. Commit `data/public/snapshot.yaml` and `data/public/APPROVED.sha256`.
7. Push (GitHub Pages deploys).

Step 2 fails on the first run of a new content cycle because the snapshot
has changed since the last approval — that is the review gate working as
intended. Step 3 is the only step that requires human judgment; every other
step is mechanical.

`python -m site_builder.links` is an optional release-time check that the
external links in the approved snapshot still resolve. It is not part of
the routine cycle above.

Routine content changes that add or remove a public project also require
updating the expected inventory in `tests/test_content_contract.py`.

## Engineering pages

The application link is [ML Engineering](https://gijsovergoor.com/engineering/).
The three case studies live under `templates/engineering/`. They share the
academic header, footer and typography. Research project IDs connect the two
sections. The site renders every demo state in Python. HTML controls select
the visible state without contacting a service.

The downloadable ZIP contains only `site_builder/replay.py`, the selected
bibliographic metadata and ranks in `static/examples/retrieval.json`, and
the fictional records in `static/examples/reviews.csv`. Run
`python -m site_builder.replay` to inspect the calculations. A release build
recreates the ZIP from those files. No trained model or database is needed.

For a new search snapshot, keep the union of the top three records in each
of the three lists for every question. Keep the original ranks from the
complete search, verify the DOI metadata and review the displayed
explanations. Rerun or remove any timings that no longer describe that
snapshot. The academic snapshot approval process remains unchanged.

Before release, run `python -m pytest`, `python -m ruff check site_builder tests`,
`python -m site_builder.build` and `python -m site_builder.validate`. The tests
cover deep links, the 18 feature labels, saved rank fusion, window boundaries
and execution of the unzipped examples with only the standard library.
