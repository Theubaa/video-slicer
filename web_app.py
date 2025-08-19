#!/usr/bin/env python3
"""
web_app.py

FastAPI web server providing a browser UI to upload very large video files
(tested up to multi‑GB locally), split them into 60-second chunks named
"chun1", "chun2", ... and generate a downloadable zip archive.

Requires: ffmpeg and ffprobe in PATH (see README for Windows install tips).

Run locally:
  uvicorn web_app:app --host 0.0.0.0 --port 8000
Then open: http://localhost:8000
"""

import os
import shutil
import time
from pathlib import Path
from typing import List

from fastapi import FastAPI, Request, UploadFile, Form
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from video_splitter_zip import (
    check_dependencies,
    run_ffmpeg_segment,
    safe_rename_chunks,
    zip_chunks,
)


BASE_DIR = Path(__file__).parent.resolve()
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
JOBS_DIR = DATA_DIR / "jobs"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

for d in (DATA_DIR, UPLOAD_DIR, JOBS_DIR, TEMPLATES_DIR, STATIC_DIR):
    d.mkdir(parents=True, exist_ok=True)


app = FastAPI(title="Video Splitter (60s chunks)")

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def _save_upload_to_disk(upload: UploadFile, dest_path: Path) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with dest_path.open("wb") as out_f:
        shutil.copyfileobj(upload.file, out_f, length=1024 * 1024)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/upload", response_class=HTMLResponse)
def upload(
    request: Request,
    file: UploadFile,
    chunk_seconds: int = Form(60),
):
    check_dependencies()

    # Persist upload to disk (streamed) to avoid memory blowups with huge files
    # Use a unique job id directory per upload
    job_id = str(int(time.time() * 1000))
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    input_ext = Path(file.filename).suffix or ".mp4"
    input_path = job_dir / f"input{input_ext}"
    _save_upload_to_disk(file, input_path)

    # Split to chunks
    chunks_dir = job_dir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)

    files: List[Path] = run_ffmpeg_segment(
        input_path=input_path,
        out_dir=chunks_dir,
        chunk_seconds=max(1, int(chunk_seconds)),
        ext=input_ext,
        reencode=False,
    )
    if not files:
        return templates.TemplateResponse(
            "error.html",
            {"request": request, "message": "No chunks were generated."},
            status_code=500,
        )

    # Rename to chun1.ext, chun2.ext, ...
    renamed: List[Path] = safe_rename_chunks(files, "chun", input_ext)

    # Zip chunks
    zip_base = job_dir / "chun_chunks"
    zip_path = zip_chunks(chunks_dir, zip_base)

    # Prepare links
    chunk_links = [
        {
            "name": p.name,
            "href": f"/download/{job_id}/chunk/{p.name}",
            "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
        }
        for p in renamed
    ]
    zip_link = {
        "name": Path(zip_path).name,
        "href": f"/download/{job_id}/zip",
        "size_mb": round(Path(zip_path).stat().st_size / (1024 * 1024), 2),
    }

    return templates.TemplateResponse(
        "result.html",
        {
            "request": request,
            "job_id": job_id,
            "original_filename": file.filename,
            "chunk_seconds": int(chunk_seconds),
            "chunks": chunk_links,
            "zip": zip_link,
        },
    )


@app.get("/download/{job_id}/zip")
def download_zip(job_id: str):
    job_dir = JOBS_DIR / job_id
    # Zip file name is chun_chunks.zip
    zip_path = job_dir / "chun_chunks.zip"
    if not zip_path.exists():
        return RedirectResponse(url=f"/", status_code=303)
    return FileResponse(path=str(zip_path), filename=zip_path.name, media_type="application/zip")


@app.get("/download/{job_id}/chunk/{filename}")
def download_chunk(job_id: str, filename: str):
    file_path = JOBS_DIR / job_id / "chunks" / filename
    if not file_path.exists():
        return RedirectResponse(url=f"/", status_code=303)
    return FileResponse(path=str(file_path), filename=file_path.name)


