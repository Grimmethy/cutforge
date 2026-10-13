# CutForge backlog

Shown in the dashboard tab. `- [ ]` open, `- [x]` done. Edit this file; the tab re-reads it on every load.

## Needs you
- [ ] Decide where Reel videos get a public URL: Instagram needs a public `video_url` and Square only hosts images (R2/Cloudflare? small tunnel? Drive?)

## Next build
- [ ] Define and pin the timeline JSON schema (`server/core/timeline.py`)
- [ ] ffmpeg filter-graph builder: zoompan Ken-Burns + xfade crossfade + drawtext overlay
- [ ] Audio mix: narration over music with ducking, SFX at cue points
- [ ] `/api/assemble` + job runner + `output/<slug>/final.mp4`
- [ ] Reel preset 9:16 1080x1920, 15-30 s showcase montage from an inventory item's photos
- [ ] Hook into PostForge: a Reel draft type with the same approve gate
- [ ] Splice VideoForge (Wan i2v) clips into the timeline on hero shots

## Done
- [x] Stub repo, tab and ports reserved
