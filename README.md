# LaTeX Editor

A browser-based LaTeX editor with live PDF preview, containerized with Podman. Write LaTeX on the left, see the rendered PDF on the right.

**Author:** Ibrahim Abu Alhaol

## Features

- **Live PDF Preview** -- compile LaTeX and view the PDF side-by-side in the browser
- **Auto-compile** -- toggle automatic compilation on every edit (with debounce)
- **CodeMirror Editor** -- syntax highlighting, line numbers, bracket matching, and Dracula/Eclipse themes
- **LaTeX Autocomplete** -- 36 built-in snippets for common commands and environments
- **Error Highlighting** -- clickable error markers with line numbers parsed from pdflatex logs
- **Multi-tab Editing** -- open and edit multiple files simultaneously with tab switching
- **Search & Replace** -- full find/replace with regex support (Ctrl+F / Ctrl+H)
- **PDF Zoom** -- adjustable zoom level for the PDF viewer
- **Persistent Scroll** -- PDF scroll position is preserved across recompilations
- **Terminal / Log Panel** -- collapsible panel showing full compilation output
- **Template Gallery** -- 7 starter templates (article, report, beamer, letter, resume, book, minimal)
- **BibTeX Support** -- auto-detects `\bibliography` / `\addbibresource` and runs bibtex/biber automatically
- **Image Upload** -- upload images (PNG, JPG, SVG, etc.) and insert them into your document
- **Auto-save** -- automatically saves your work at regular intervals
- **Dark / Light Theme** -- toggle between Dracula (dark) and Eclipse (light) themes
- **Document Outline** -- collapsible outline panel showing sections extracted from your LaTeX source
- **File Explorer Sidebar** -- full file tree with folder icons, drag-and-drop, context menus, create/rename/delete/move operations
- **Breadcrumb Path** -- shows the current file path in the editor header
- **Unsaved Indicator** -- visual dot on tabs with unsaved changes

## Prerequisites

- [Podman](https://podman.io/) installed and available on your `PATH`
- A web browser

> Docker works too -- just replace `podman` with `docker` in `bootstrap.sh`.

## Quick Start

```bash
git clone <repo-url> && cd Latex-podman
chmod +x bootstrap.sh
./bootstrap.sh
```

Open **http://localhost:7777** in your browser.

The first build takes a while (~60-70 minutes) because it installs `texlive-full`. Subsequent rebuilds are fast thanks to layer caching -- only the application code layer is rebuilt.

## Project Structure

```
Latex-podman/
  Containerfile        # Container image definition (Ubuntu 24.04 + TeX Live + FastAPI)
  bootstrap.sh         # One-command build & run script
  output/              # Mounted volume -- compiled PDFs and working files persist here
  app/
    main.py            # FastAPI backend (compilation, file management, upload APIs)
    templates/
      index.html       # Single-page frontend (CodeMirror editor, PDF viewer, all UI)
    static/
      .gitkeep
```

## How It Works

| Layer | Technology |
|-------|-----------|
| Container | Ubuntu 24.04 via Podman (rootless) |
| LaTeX | `texlive-full` + `latexmk` |
| Backend | Python 3.12 + FastAPI + Uvicorn |
| Frontend | Vanilla JS + CodeMirror 5 |
| Package manager | `uv` (for Python deps inside the container) |

The backend runs inside the container on port 8080, mapped to **port 7777** on the host. LaTeX files are stored in `/data/output` inside the container, which is bind-mounted to the `output/` directory on the host so your work persists across container restarts.

### Compilation Pipeline

1. Frontend sends LaTeX source to `POST /compile`
2. Backend writes `.tex` file to the output directory
3. Runs `pdflatex` (pass 1)
4. If BibTeX/Biber is needed (auto-detected), runs the appropriate bibliography processor
5. Runs `pdflatex` again (pass 2, and pass 3 if bibliography was processed)
6. Returns the PDF URL and full compilation log (with parsed error line numbers)

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Serve the editor UI |
| `POST` | `/compile` | Compile LaTeX to PDF |
| `GET` | `/pdf/{filename}` | Serve a compiled PDF |
| `POST` | `/install-package` | Install a TeX Live package via `tlmgr` |
| `GET` | `/files` | List `.tex` and `.pdf` files |
| `GET` | `/load/{filename}` | Load a `.tex` file's content |
| `POST` | `/save` | Save LaTeX content to a `.tex` file |
| `GET` | `/api/tree` | Get the full directory tree as JSON |
| `POST` | `/api/create-folder` | Create a new folder |
| `POST` | `/api/create-file` | Create a new file with optional content |
| `POST` | `/api/delete` | Delete a file or folder |
| `POST` | `/api/rename` | Rename a file or folder |
| `POST` | `/api/move` | Move a file or folder to a new location |
| `GET` | `/api/read-file` | Read any text file's content |
| `POST` | `/api/upload` | Upload a file (multipart form) |
| `POST` | `/api/save-file` | Save content to any file path |

## Configuration

Edit the variables at the top of `bootstrap.sh`:

```bash
CONTAINER_NAME="latex-editor"   # Podman container name
IMAGE_NAME="latex-editor-app"   # Image tag
PORT=7777                       # Host port
```

## Common Commands

```bash
# Start (build + run)
./bootstrap.sh

# Stop
podman stop latex-editor

# View logs
podman logs latex-editor

# Restart without rebuilding
podman start latex-editor

# Rebuild after code changes (uses cache, fast)
./bootstrap.sh

# Enter the container shell
podman exec -it latex-editor bash

# Install a TeX package manually
podman exec latex-editor tlmgr install <package-name>
```

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+S` | Save current file |
| `Ctrl+Enter` | Compile |
| `Ctrl+F` | Find |
| `Ctrl+H` | Find & Replace |
| `Ctrl+Space` | Trigger autocomplete |
| `Ctrl+W` | Close current tab |

## Troubleshooting

**First build is very slow**
This is expected. `texlive-full` is ~5 GB. The layer is cached after the first build.

**Port 7777 already in use**
Change `PORT=7777` in `bootstrap.sh` to another port.

**PDF not generating**
Check the compilation log in the Terminal panel at the bottom of the editor. Common causes:
- Missing LaTeX packages (use the package installer or `tlmgr install`)
- Syntax errors in your `.tex` file (error lines are highlighted in the editor)

**Container won't start**
```bash
podman logs latex-editor
```

## License

MIT License - Copyright (c) 2026 Ibrahim Abu Alhaol
