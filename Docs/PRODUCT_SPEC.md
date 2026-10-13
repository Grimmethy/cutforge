# CutForge -- PRODUCT_SPEC (v0.1, stub)

ffmpeg-only video assembly: stills + timeline + voice + music + SFX -> final.mp4.

**Status:** v0.1 BUILT (2026-10-13): timeline -> silent MP4 with Ken-Burns moves, crossfades and text overlays; StoryForge import. Audio, logo end card and Reel polish are in the backlog.
**Roadmap position:** Phase 2 (AdForge roadmap) -- see `SecondBrain/Projects/promptforge-ecosystem.md` (section 4) and `SecondBrain/Projects/adforge-project-status-and-backlog.md`.
**Port:** 7434 (127.0.0.1 only).

## Purpose
Turns finished stills and a timeline description into a finished MP4 using `ffmpeg` only (no NLE, no UI editing). First usable ad is a motion montage: per-shot pan/zoom/hold/crossfade plus text overlay, with narration, music and SFX mixed under it. Also the engine for Instagram Reels made from the showcase photos PostForge already posts as stills.

## Planned contract
| Route | What it will do |
|---|---|
| `POST /api/assemble` | stills + timeline JSON (+ VO, music, SFX) -> output/<slug>/final.mp4; returns {job_id} |
| `GET /api/job/<id>` | poll an assemble job |
| `GET /api/presets` | output presets (ad 16:9, Reel 9:16 1080x1920, square) |

Also: `GET /api/outputs`, `GET /api/output/<slug>/final.mp4`, and StoryForge proxies `GET /api/storyforge/stories|story|timeline`. Schema: `server/core/timeline.py`.

## Connections
- **Consumes:** PromptForge stills, VoiceForge VO + music + SFX, later VideoForge clips on hero shots
- **Consumed by:** AdForge (step sequencer), PostForge (Reels)
- Connects to siblings **only over HTTP**; no shared code.

## Needs before it works
- ffmpeg on PATH (version check)
- Timeline JSON schema (per-shot pan, zoom, hold, crossfade, text overlay)

## Risks and standing constraints
- Reels need a publicly reachable video URL; there is no video hosting yet.
- Commercial licensing of any music/SFX used (CC0 / ad-cleared only; enforced in VoiceForge's library).
- ffmpeg encode on the shared box competes with the pipeline for CPU; run at low priority.
- Human-in-the-loop on publish, always: nothing here posts to the business account; PostForge owns publishing and its approve gate.

## Out of scope
Generating images, audio or video with models. Editing UI. Scheduling or posting.

## Agent Manager integration
- `plugins.json` entry (key `cutforge`, group `Forges`, lazy-started process `./.venv/bin/python server/app.py`, health `/api/health`).
- `register.js` is a documented no-op; the dashboard tab is `ui/cutforge-tab.js`.
- The tab's "What to work on" panel reads `Docs/BACKLOG.md`.
