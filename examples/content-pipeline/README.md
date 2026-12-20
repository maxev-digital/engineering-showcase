# Content pipeline: one brief in, finished videos out

A production line for short AI video. An operator writes a YAML brief. The pipeline writes the script,
narrates it, generates and animates every scene, cuts one video per screen size with word-timed
captions, and runs automated quality checks. Nothing ships unless every check passes, and no paid
step is ever paid for twice.

```
brief.yaml ─▶ script (Claude, schema-checked) ─▶ content rules ──fail──▶ revise with the violations as notes
                                                      │ pass
                                                      ▼
              narration per scene (ElevenLabs, word timings)
                                                      ▼
              still per scene (Seedream) ─▶ animate (Kling, falls back to PixVerse)
                                                      ▼
              assemble per aspect: fit clips to the voice, captions, end card, music bed, -14 LUFS
                                                      ▼
              QC ──black/frozen scene──▶ regenerate only that scene (once) ─▶ re-assemble
                 ──any other failure───▶ halt, file renamed *.REJECTED.mp4
                 ──all pass────────────▶ deliverable + review.html
```

It runs offline by default with mock providers (tones and moving test patterns of the right length),
so CI and anyone who clones it can run the whole thing with no keys at $0. `--live` switches on Claude,
ElevenLabs and Hedra.

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev,live]'
.venv/bin/contentpipe run briefs/reel.yaml                      # offline, $0
.venv/bin/contentpipe run briefs/reel.yaml --live --budget 10   # real providers, hard $10 cap
.venv/bin/pytest -q && .venv/bin/mypy                           # 20 tests, strict typing
```

Needs `ffmpeg` built with libass. Live keys come from the environment (`ANTHROPIC_API_KEY`,
`ELEVENLABS_API_KEY`, `HEDRA_API_KEY`) or `--env-file`. They are never printed or logged.

## Guardrails, and the test that proves each one

| Guardrail | How | Test |
|---|---|---|
| Never pay twice | Each paid step is keyed by a hash of its stage, model and exact inputs. A finished key is a $0 cache hit, and prices are only fetched for steps that will actually run. | `test_brief_to_passing_video_then_free_rerun` reruns with a **$0 budget** and must succeed |
| Crash-safe paid jobs | A job id is written to the ledger the moment the provider accepts it. After that, only a provider **FAILED** status clears it; a dropped connection or broken download leaves it pending, and the next run recovers it by id. | `test_network_error_after_submit_keeps_job_pending`, `test_job_still_running_is_recovered_not_repaid` |
| Budget cap before the call | Each step is priced with the provider's estimate endpoint and refused if it would pass the run budget. | `test_budget_is_checked_before_the_call`, `test_budget_halts_before_overspending` |
| Half-written files never count | A cache hit needs both the file and a `done` row in the ledger; downloads land as `.part` and are renamed into place. | `test_file_without_done_row_is_not_a_cache_hit` |
| Script rules before any media spend | Scene count, length against target, words per scene (sized so every line fits the longest clip), headline length, banned phrases, no URLs, no text in images. Violations go back to the writer as notes, up to 3 drafts. | `test_each_rule_fires`, `test_rule_violation_is_revised_before_any_media` |
| Model output is typed | Claude's reply is parsed straight into the `Script` schema with structured outputs, then rule-checked. | `ClaudeWriter` + `rules.check` |
| Model fallback | If the first video model fails, the next one is tried. A budget stop or a still-running job is never "fallen back" past. | `stages.visualize` |
| QC regenerates only what failed | Black or frozen picture is mapped to the scene it falls in; only that scene's clip is regenerated, once. | `test_qc_regenerates_only_the_black_scene` |
| A failed video never looks shippable | Variants render to `*.pending.mp4` and are promoted only after QC passes; failures become `*.REJECTED.mp4`. | `test_unsafe_caption_margin_is_rejected` |

**QC checks on every variant:** resolution, duration against the timeline, A/V sync (≤ 0.1 s), loudness
(-14 ± 1.5 LUFS, true peak ≤ -1 dBTP), black frames, frozen frames, captions match the narration word for
word, no caption runs into the end card, and the caption margin keeps text out of each platform's UI zone.

## What an operator touches

Only [`briefs/reel.yaml`](briefs/reel.yaml): topic, audience, tone, visual style, scene count, target
length, which aspect ratios to deliver, banned phrases, and the brand pack (colours, font, end card,
caption margins). Every run writes `runs/<id>/review.html` (videos, QC table, script, cost) and
`report.json` for automation.

## Layout

```
src/contentpipe/
  spec.py        brief + script schemas          rules.py     content rules
  ledger.py      cache, budget, job recovery     stages.py    script / voice / visuals stages
  pipeline.py    orchestration + halt reasons    qc.py        automated checks
  review.py      the operator's review page      cli.py       contentpipe run ...
  media/         ffmpeg wrappers, captions (ASS), assembly
  providers/     base protocols, claude, elevenlabs, hedra, mock
```

Halt reasons are explicit: `RULES_FAILED`, `BUDGET`, `JOB_PENDING`, `PROVIDER_FAILED`,
`ASSEMBLY_FAILED`, `QC_FAILED`. A halted run still writes its report.

## Known limits

- Visuals are generated once per aspect ratio, which is simple and looks right, but costs scale with the number of formats.
- Price tables for Claude and ElevenLabs are list or plan rates kept in code; Hedra prices come live from its estimate endpoint.
- The vision-model judge (faces, hands, artifacts) is not included; QC here is signal-level.
