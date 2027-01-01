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

[ML Engineering](https://gijsovergoor.com/engineering/) connects the research
record with three features and three further studies. NeuroViT and NeuroAd
share one feature with separate examples. Distinguish the published NeuroViT
paper from the NeuroAd paper in preparation and the BoldSignal product.
The catalog in
`templates/engineering/catalog.html.j2` controls their display order and the
next-project links. Use stable work IDs
for related links on Research. Keep project inquiries on the engineering track.

* NeuroViT uses original diagrams and reported study results. The controls
  illustrate the network, subject-specific LoRA and the 18 areas. No model,
  participant records or manuscript files are part of the release.
* NeuroAd links the public BoldSignal review to an illustrated voice-over
  change. Only one timing is observed. The other is a proposed experiment.
* AdShot and AdSum show how to train and evaluate video models with paired
  edits. The schematic coffee spot illustrates the difference between shot
  coverage and duration. The LLM evaluation page reuses the drawings for a
  fictional example of rater disagreement. Retain labels and source links.
* Visual Complexity runs locally in the browser. Its module and worker under
  `static/js/` implement three measures adapted from the
  [IJRM code](https://github.com/Gyys1992/IJRM_visual_complexity).
  Retain the source license. Only this route loads JavaScript. Its policy
  blocks network connections and form submissions. Use local test images
  and a disconnected browser when checking the chooser and measurement maps.
* The Knowledge Base replays saved searches. For each question in
  `static/examples/retrieval.json`, keep the union of the top three results
  in each list, with original ranks, DOI metadata and verified explanations.
  Refresh any corresponding timings, journal counts and example queries.
* Public Traces uses aggregate results of the public generated example in
  `static/examples/public-traces.json`. Check the trajectories and example
  profile names against the 12 linked searches at publictraces.net whenever
  the example changes. The builder draws the curves from those counts.

The Python builder renders every state for the non-photo demos. Native
controls select a view without contacting a service. The original examples
archive stays at its existing URL for compatibility. It packages `replay.py`,
`retrieval.json` and the earlier fictional `reviews.csv` only.

Before release, run `python -m pytest`, `python -m ruff check site_builder tests`,
`python -m site_builder.build` and `python -m site_builder.validate`. The
tests include anchor targets, source exclusions, graph and retrieval results
and, when Node is available, pixel-level calculation checks. The academic
snapshot approval process remains unchanged.
