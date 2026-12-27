# CutForge

Turns a list of still pictures into a finished video with ffmpeg: slow zooms and pans, crossfades and text on screen.

**Status: works for silent films.** Widescreen, vertical (9:16) and square. The first film was 41 stills, 136 seconds at 1080p,
and took about 5 minutes to encode on the processor: no graphics card needed. Sound mixing, a logo card and video clips on the
timeline are not built yet (`Docs/BACKLOG.md`).

## Run
```
./run.sh            # http://127.0.0.1:7434 (creates .venv on first run); needs ffmpeg
```
The timeline format is described at the top of `server/core/timeline.py`.

Tests: `.venv/bin/python -m unittest discover -s test`

## Part of a family
Each tool is its own small Flask app with a browser page, and also opens as a tab in Agent Manager's dashboard.
PromptForge (stills) -> SceneForge (layered scenes) -> VideoForge (moving clips) -> CutForge (the finished film).
StageForge (3D staging) and VoiceForge (voice, music, sound) are planned pieces.

MIT licence. The models and their weights have their own licences: check those before you use the output commercially.
