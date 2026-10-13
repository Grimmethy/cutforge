# CutForge

ffmpeg-only video assembly: stills + timeline + voice + music + SFX -> final.mp4.

> **STUB.** The server, tab and spec exist; the real functionality is not built. See `Docs/PRODUCT_SPEC.md` and the backlog in `Docs/BACKLOG.md`.

Part of the PromptForge / AdForge ecosystem (`SecondBrain/Projects/promptforge-ecosystem.md`, section 4), **Phase 2 (AdForge roadmap)**.

```
./run.sh            # starts the Flask server on 127.0.0.1:7434 (creates .venv on first run)
```

Embedded in the Agent Manager dashboard as the **✂️ CutForge** tab (Forges group) via the manifest-driven tab mechanism
(`ui/cutforge-tab.js`, `plugins.json` entry). The tab shows the role, planned contract, dependencies, risks and the backlog.
