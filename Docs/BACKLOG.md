# CutForge backlog

Shown in the dashboard tab. `- [ ]` open, `- [x]` done. Edit this file; the tab re-reads it on every load.

## Needs you
- [ ] Decide where Reel videos get a public URL: Instagram needs a public `video_url` and Square only hosts images (R2/Cloudflare? small tunnel? Drive?)

## Next build
- [ ] Audio mix: narration over music with ducking, SFX at cue points (needs VoiceForge)
- [ ] Logo compositing / end card (a small brand mark) on the last shot
- [ ] Reel preset polish: smart crop for 16:9 stills into 9:16
- [ ] Hook into PostForge: a Reel draft type with the same approve gate
- [ ] Splice VideoForge (Wan i2v) clips into the timeline on hero shots
- [ ] Per-shot transition choice (cut / dip to black) and per-shot overlay position/timing in the UI
- [ ] Re-assemble only changed shots (cache per-shot clips)

## Done
- [x] Stub repo, tab and ports reserved
- [x] Timeline JSON schema + validation (`server/core/timeline.py`)
- [x] ffmpeg graph: zoompan Ken-Burns + xfade crossfade + drawtext overlay + fade in/out (`server/core/assemble.py`)
- [x] `/api/assemble`, job progress, `output/<slug>/final.mp4`, MP4 streaming
- [x] Import a timeline from StoryForge (includes unapproved shots; rejected/missing listed as skipped); edit seconds, move, overlay text per shot in the UI
