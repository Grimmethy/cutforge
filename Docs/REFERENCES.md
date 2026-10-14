# Reference projects for CutForge

Scouted on GitHub (2026-10-13) as prior art for this project (ffmpeg video assembly). Read them for ideas, data models, pitfalls and
code worth adapting; check each licence before copying anything.

These are also the leads Agent Manager's **Scouted Repos** pipeline works on **when this repo is the active project**: it
only picks up leads whose "Relevant to" tag is exactly `cutforge` (this repo's directory name) in the shared index
`UsefulProjectIndex/INDEX.md`. To add one, add a table row and a matching `### org/repo` note there, tagged with that name:

    | [org/repo](https://github.com/org/repo) | github | what it is | cutforge -- why it matters here | lead |

## References

### [calesthio/OpenMontage](https://github.com/calesthio/OpenMontage)

Agentic video production system with many pipelines and 100+ tools.

**Why it matters here:** Whole-pipeline reference for assembling stills, voice and music into finished video; pipeline definitions and tool wrappers. Also relevant to: voiceforge, storyforge.

### [FujiwaraChoki/MoneyPrinter](https://github.com/FujiwaraChoki/MoneyPrinter)

Automates YouTube Shorts creation with MoviePy.

**Why it matters here:** Small, readable end-to-end generator: script, footage, subtitles, music, render.

### [RayVentura/ShortGPT](https://github.com/RayVentura/ShortGPT)

Framework for automated short-form video: script, voice, captions, editing.

**Why it matters here:** Caption styling and voice-over timing logic for short clips. Also relevant to: voiceforge.

### [linyqh/NarratoAI](https://github.com/linyqh/NarratoAI)

LLM-driven narrated video editing.

**Why it matters here:** Narration-to-timeline alignment: how narration lines are matched to clips. Also relevant to: voiceforge.

### [rendi-api/ffmpeg-cheatsheet](https://github.com/rendi-api/ffmpeg-cheatsheet)

Categorized FFmpeg commands for video automation.

**Why it matters here:** Ready patterns for zoompan, xfade, overlays and audio mixing to harden CutForge's filter graphs.
