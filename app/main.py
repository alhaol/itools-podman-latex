# /// script
# requires-python = ">=3.11"
# dependencies = ["fastapi", "uvicorn", "jinja2", "python-multipart"]
# ///

import json
import os
import re
import subprocess
import shutil
from glob import glob
from pathlib import Path

from fastapi import FastAPI, Request, UploadFile, File, Form
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

app = FastAPI(title="LaTeX Editor")

OUTPUT_DIR = Path("/data/output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def _safe_path(rel_path: str) -> Path | None:
    """Resolve a relative path under OUTPUT_DIR, rejecting traversal."""
    resolved = (OUTPUT_DIR / rel_path).resolve()
    if not str(resolved).startswith(str(OUTPUT_DIR.resolve())):
        return None
    return resolved


def _parse_error_lines(log_text: str) -> list[dict]:
    """Parse pdflatex log for error line numbers."""
    errors = []
    # Match patterns like "! LaTeX Error:" or "l.42" lines
    lines = log_text.split('\n')
    current_error = None
    for line in lines:
        if line.startswith('!'):
            current_error = line
        elif current_error and re.match(r'^l\.(\d+)', line):
            m = re.match(r'^l\.(\d+)\s*(.*)', line)
            if m:
                errors.append({
                    "line": int(m.group(1)),
                    "message": current_error,
                    "context": m.group(2).strip(),
                })
                current_error = None
    return errors


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.post("/compile")
async def compile_latex(request: Request):
    """Compile LaTeX content to PDF with optional BibTeX support."""
    body = await request.json()
    latex_content = body.get("latex_content", "")
    filename = body.get("filename", "document")
    use_bibtex = body.get("use_bibtex", False)

    filename = Path(filename).stem  # strip any extension (.tex, etc.)
    if not filename:
        filename = "document"

    tex_path = OUTPUT_DIR / f"{filename}.tex"
    pdf_path = OUTPUT_DIR / f"{filename}.pdf"

    try:
        tex_path.write_text(latex_content, encoding="utf-8")
    except Exception as e:
        return JSONResponse(
            content={"success": False, "pdf_url": "", "log": f"Failed to write .tex file: {str(e)}", "errors": []},
            status_code=500,
        )

    # Auto-detect bibtex: check for \bibliography or \addbibresource
    if not use_bibtex:
        use_bibtex = bool(re.search(r'\\(bibliography|addbibresource)\s*\{', latex_content))

    compile_log = ""
    try:
        # Pass 1: pdflatex
        result = subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", f"{filename}.tex"],
            cwd=str(OUTPUT_DIR), capture_output=True, text=True, timeout=120,
        )
        compile_log += "=== pdflatex pass 1 ===\n" + result.stdout
        if result.stderr:
            compile_log += "\nSTDERR:\n" + result.stderr

        if result.returncode != 0:
            errors = _parse_error_lines(compile_log)
            return JSONResponse(content={"success": False, "pdf_url": "", "log": compile_log, "errors": errors})

        # BibTeX / Biber pass (if needed)
        if use_bibtex:
            # Try biber first (for biblatex), fall back to bibtex
            use_biber = bool(re.search(r'\\usepackage.*\{biblatex\}', latex_content))
            bib_cmd = ["biber", filename] if use_biber else ["bibtex", filename]
            bib_result = subprocess.run(
                bib_cmd, cwd=str(OUTPUT_DIR), capture_output=True, text=True, timeout=120,
            )
            compile_log += f"\n=== {'biber' if use_biber else 'bibtex'} ===\n" + bib_result.stdout
            if bib_result.stderr:
                compile_log += "\nSTDERR:\n" + bib_result.stderr

        # Pass 2: pdflatex
        result = subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", f"{filename}.tex"],
            cwd=str(OUTPUT_DIR), capture_output=True, text=True, timeout=120,
        )
        compile_log += "\n=== pdflatex pass 2 ===\n" + result.stdout
        if result.stderr:
            compile_log += "\nSTDERR:\n" + result.stderr

        if result.returncode != 0:
            errors = _parse_error_lines(compile_log)
            return JSONResponse(content={"success": False, "pdf_url": "", "log": compile_log, "errors": errors})

        # Pass 3 if bibtex was used (for references to settle)
        if use_bibtex:
            result = subprocess.run(
                ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", f"{filename}.tex"],
                cwd=str(OUTPUT_DIR), capture_output=True, text=True, timeout=120,
            )
            compile_log += "\n=== pdflatex pass 3 ===\n" + result.stdout
            if result.stderr:
                compile_log += "\nSTDERR:\n" + result.stderr

    except subprocess.TimeoutExpired:
        return JSONResponse(
            content={"success": False, "pdf_url": "", "log": compile_log + "\nERROR: Compilation timed out.", "errors": []})
    except FileNotFoundError as e:
        return JSONResponse(
            content={"success": False, "pdf_url": "", "log": f"ERROR: Command not found: {e}", "errors": []})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "pdf_url": "", "log": compile_log + f"\nERROR: {e}", "errors": []})

    # Clean up auxiliary files
    for ext in [".aux", ".out", ".toc", ".bbl", ".blg", ".bcf", ".run.xml"]:
        aux_file = OUTPUT_DIR / f"{filename}{ext}"
        if aux_file.exists():
            try:
                aux_file.unlink()
            except OSError:
                pass

    if not pdf_path.exists():
        return JSONResponse(
            content={"success": False, "pdf_url": "", "log": compile_log + "\nERROR: PDF not generated.", "errors": []})

    return JSONResponse(content={
        "success": True,
        "pdf_url": f"/pdf/{filename}.pdf",
        "log": compile_log,
        "errors": [],
    })


@app.get("/pdf/{filename}")
async def serve_pdf(filename: str):
    filename = Path(filename).name
    pdf_path = OUTPUT_DIR / filename
    if not pdf_path.exists() or not filename.endswith(".pdf"):
        return JSONResponse(content={"error": "PDF file not found"}, status_code=404)
    return FileResponse(
        path=str(pdf_path), media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=\"{filename}\""},
    )


@app.post("/install-package")
async def install_package(request: Request):
    body = await request.json()
    package_name = body.get("package_name", "")
    if not package_name:
        return JSONResponse(content={"success": False, "output": "No package name provided."}, status_code=400)
    try:
        result = subprocess.run(["tlmgr", "install", package_name], capture_output=True, text=True, timeout=120)
        output = result.stdout + ("\nSTDERR:\n" + result.stderr if result.stderr else "")
        return JSONResponse(content={"success": result.returncode == 0, "output": output})
    except subprocess.TimeoutExpired:
        return JSONResponse(content={"success": False, "output": "Timed out."})
    except FileNotFoundError:
        return JSONResponse(content={"success": False, "output": "tlmgr not found."})
    except Exception as e:
        return JSONResponse(content={"success": False, "output": str(e)})


@app.get("/files")
async def list_files():
    files = []
    for pattern in ["*.tex", "*.pdf"]:
        for filepath in glob(str(OUTPUT_DIR / pattern)):
            p = Path(filepath)
            files.append({"name": p.name, "type": p.suffix.lstrip("."), "size": p.stat().st_size, "modified": p.stat().st_mtime})
    files.sort(key=lambda f: f["name"])
    return JSONResponse(content={"files": files})


@app.get("/load/{filename}")
async def load_file(filename: str):
    filename = Path(filename).name
    if not filename.endswith(".tex"):
        filename += ".tex"
    tex_path = OUTPUT_DIR / filename
    if not tex_path.exists():
        return JSONResponse(content={"error": "File not found"}, status_code=404)
    try:
        content = tex_path.read_text(encoding="utf-8")
        return JSONResponse(content={"filename": filename, "content": content})
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.post("/save")
async def save_file(request: Request):
    body = await request.json()
    latex_content = body.get("latex_content", "")
    filename = body.get("filename", "document")
    filename = Path(filename).stem  # strip any extension (.tex, etc.)
    if not filename:
        filename = "document"
    tex_path = OUTPUT_DIR / f"{filename}.tex"
    try:
        tex_path.write_text(latex_content, encoding="utf-8")
        return JSONResponse(content={"success": True, "message": f"Saved {filename}.tex"})
    except Exception as e:
        return JSONResponse(content={"success": False, "message": str(e)}, status_code=500)


@app.get("/api/tree")
async def file_tree():
    def walk(directory: Path) -> list:
        entries = []
        try:
            items = sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            return entries
        for item in items:
            rel = str(item.relative_to(OUTPUT_DIR))
            if item.is_dir():
                entries.append({"name": item.name, "path": rel, "type": "folder", "children": walk(item)})
            else:
                entries.append({"name": item.name, "path": rel, "type": "file", "ext": item.suffix.lstrip(".")})
        return entries
    return JSONResponse(content={"tree": walk(OUTPUT_DIR)})


@app.post("/api/create-folder")
async def create_folder(request: Request):
    body = await request.json()
    folder_path = body.get("path", "")
    if not folder_path:
        return JSONResponse(content={"success": False, "error": "No path"}, status_code=400)
    target = _safe_path(folder_path)
    if target is None:
        return JSONResponse(content={"success": False, "error": "Invalid path"}, status_code=400)
    try:
        target.mkdir(parents=True, exist_ok=True)
        return JSONResponse(content={"success": True})
    except Exception as e:
        return JSONResponse(content={"success": False, "error": str(e)}, status_code=500)


@app.post("/api/create-file")
async def create_file(request: Request):
    body = await request.json()
    file_path = body.get("path", "")
    content = body.get("content", "")
    if not file_path:
        return JSONResponse(content={"success": False, "error": "No path"}, status_code=400)
    target = _safe_path(file_path)
    if target is None:
        return JSONResponse(content={"success": False, "error": "Invalid path"}, status_code=400)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return JSONResponse(content={"success": True})
    except Exception as e:
        return JSONResponse(content={"success": False, "error": str(e)}, status_code=500)


@app.post("/api/delete")
async def delete_item(request: Request):
    body = await request.json()
    item_path = body.get("path", "")
    if not item_path:
        return JSONResponse(content={"success": False, "error": "No path"}, status_code=400)
    target = _safe_path(item_path)
    if target is None:
        return JSONResponse(content={"success": False, "error": "Invalid path"}, status_code=400)
    if not target.exists():
        return JSONResponse(content={"success": False, "error": "Not found"}, status_code=404)
    try:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return JSONResponse(content={"success": True})
    except Exception as e:
        return JSONResponse(content={"success": False, "error": str(e)}, status_code=500)


@app.post("/api/rename")
async def rename_item(request: Request):
    body = await request.json()
    old_path, new_path = body.get("old_path", ""), body.get("new_path", "")
    if not old_path or not new_path:
        return JSONResponse(content={"success": False, "error": "Both paths required"}, status_code=400)
    src, dst = _safe_path(old_path), _safe_path(new_path)
    if src is None or dst is None:
        return JSONResponse(content={"success": False, "error": "Invalid path"}, status_code=400)
    if not src.exists():
        return JSONResponse(content={"success": False, "error": "Not found"}, status_code=404)
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
        return JSONResponse(content={"success": True})
    except Exception as e:
        return JSONResponse(content={"success": False, "error": str(e)}, status_code=500)


@app.post("/api/move")
async def move_item(request: Request):
    """Move a file or folder to a new parent directory."""
    body = await request.json()
    src_path = body.get("src_path", "")
    dest_dir = body.get("dest_dir", "")
    if not src_path:
        return JSONResponse(content={"success": False, "error": "src_path required"}, status_code=400)
    src = _safe_path(src_path)
    if src is None or not src.exists():
        return JSONResponse(content={"success": False, "error": "Source not found"}, status_code=400)
    dest_parent = _safe_path(dest_dir) if dest_dir else OUTPUT_DIR
    if dest_parent is None:
        return JSONResponse(content={"success": False, "error": "Invalid dest"}, status_code=400)
    try:
        dest_parent.mkdir(parents=True, exist_ok=True)
        src.rename(dest_parent / src.name)
        return JSONResponse(content={"success": True})
    except Exception as e:
        return JSONResponse(content={"success": False, "error": str(e)}, status_code=500)


@app.get("/api/read-file")
async def read_any_file(path: str):
    target = _safe_path(path)
    if target is None:
        return JSONResponse(content={"error": "Invalid path"}, status_code=400)
    if not target.exists() or not target.is_file():
        return JSONResponse(content={"error": "File not found"}, status_code=404)
    try:
        content = target.read_text(encoding="utf-8")
        return JSONResponse(content={"path": path, "content": content})
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...), dest_dir: str = Form("")):
    """Upload a file (image, bib, etc.) to the output directory."""
    parent = _safe_path(dest_dir) if dest_dir else OUTPUT_DIR
    if parent is None:
        return JSONResponse(content={"success": False, "error": "Invalid dest"}, status_code=400)
    parent.mkdir(parents=True, exist_ok=True)
    safe_filename = Path(file.filename).name if file.filename else "upload"
    target = parent / safe_filename
    try:
        content = await file.read()
        target.write_bytes(content)
        rel = str(target.relative_to(OUTPUT_DIR))
        return JSONResponse(content={"success": True, "path": rel, "filename": safe_filename})
    except Exception as e:
        return JSONResponse(content={"success": False, "error": str(e)}, status_code=500)


@app.post("/api/save-file")
async def save_any_file(request: Request):
    """Save content to any text file path (for multi-tab editing)."""
    body = await request.json()
    file_path = body.get("path", "")
    content = body.get("content", "")
    if not file_path:
        return JSONResponse(content={"success": False, "error": "No path"}, status_code=400)
    target = _safe_path(file_path)
    if target is None:
        return JSONResponse(content={"success": False, "error": "Invalid path"}, status_code=400)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return JSONResponse(content={"success": True})
    except Exception as e:
        return JSONResponse(content={"success": False, "error": str(e)}, status_code=500)
