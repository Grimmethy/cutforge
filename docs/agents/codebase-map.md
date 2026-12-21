# Codebase Map

Where each file of cutforge is, and what it is for. Written once by the wiki index from git's file list; add or correct
rows by hand. The last column of each table, Context, holds wiki links only.

## Section 1 — root folder

| File | What it is for | Context |
|---|---|---|
| `.gitignore` | Lists directories and file patterns to ignore in a git repository including Python, Node, and agent pipeline outputs. | [[doc/index/cutforge-root]] |
| `README.md` | A stub project for ffmpeg-only video assembly with a Flask server, dashboard tab, and product spec documentation. | [[doc/index/cutforge-root]] |
| `package.json` | A package.json declaring a private Node project named cutforge with an MIT license and a Node engine requirement of 22.5.0 or higher. | [[doc/index/cutforge-root]] |
| `register.js` | It is a no-op file that exports an empty object to satisfy a plugin manifest requirement. | [[doc/index/cutforge-root]] |
| `requirements.txt` | Lists two Python dependencies: Flask version 3.0 or higher and Pillow. | [[doc/index/cutforge-root]] |
| `run.sh` | It creates a Python virtual environment, installs dependencies, and executes server/app.py on port 7434. | [[doc/index/cutforge-root]] |

## Section 2 — `Docs/`

| File | What it is for | Context |
|---|---|---|
| `Docs/BACKLOG.md` | The file lists open and completed tasks for a video editing project including timeline assembly, audio mixing, and character video integration. | [[doc/index/cutforge-docs]] |
| `Docs/PRODUCT_SPEC.md` | It describes CutForge, an ffmpeg-only video assembly service with API routes, connections, and constraints. | [[doc/index/cutforge-docs]] |
| `Docs/REFERENCES.md` | Lists five reference projects for CutForge, explaining each's relevance to the ffmpeg video assembly project. | [[doc/index/cutforge-docs]] |

## Section 3 — `server/`

| File | What it is for | Context |
|---|---|---|
| `server/app.py` | Flask app with INFO dict, routes for assembly and outputs, and static file serving. | [[doc/index/cutforge-server]] |

## Section 4 — `server/core/`

| File | What it is for | Context |
|---|---|---|
| `server/core/__init__.py` | an empty file | [[doc/index/cutforge-server-core]] |
| `server/core/assemble.py` | It defines a Python module that uses ffmpeg to assemble a video from still images with Ken Burns effects and crossfades. | [[doc/index/cutforge-server-core]] |
| `server/core/timeline.py` | Defines a timeline schema, presets, validation, and duration calculation for video editing. | [[doc/index/cutforge-server-core]] |

## Section 5 — `test/`

| File | What it is for | Context |
|---|---|---|
| `test/test_app.py` | Unit tests for timeline normalisation, graph assembly, end-to-end ffmpeg rendering, and API endpoints. | [[doc/index/cutforge-test]] |

## Section 6 — `ui/`

| File | What it is for | Context |
|---|---|---|
| `ui/cutforge-tab.js` | It registers a plugin tab renderer that starts a server and embeds it as an iframe. | [[doc/index/cutforge-ui]] |

## Section 7 — `web/`

| File | What it is for | Context |
|---|---|---|
| `web/app.js` | The file defines a client-side UI for selecting stories, configuring shots, and triggering video assembly via API endpoints. | [[doc/index/cutforge-web]] |
| `web/index.html` | The file is an HTML document for a CutForge interface with story selection, preset configuration, video assembly controls, and dependency tracking sections. | [[doc/index/cutforge-web]] |
| `web/style.css` | CSS styles for a dark and light theme UI with components for shots, tables, buttons, and a viewer overlay. | [[doc/index/cutforge-web]] |
