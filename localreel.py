#!/usr/bin/env python3
"""LocalReel Toolkit — offline, aspect-safe vertical video builds."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable

VERSION = "0.1.0"
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
VIDEOS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
SUPPORTED = IMAGES | VIDEOS


class ReelError(RuntimeError):
    """A friendly error that the CLI and GUI can report."""


@dataclass(frozen=True)
class Media:
    path: str
    kind: str
    width: int
    height: int
    duration: float

    @property
    def landscape(self) -> bool:
        return self.width > self.height


@dataclass(frozen=True)
class Scene:
    media: tuple[Media, ...]
    frames: int
    role: str = "body"

    @property
    def layout(self) -> str:
        return "pair" if len(self.media) == 2 else "single"


@dataclass(frozen=True)
class Config:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    photo_seconds: float = 2.5
    video_seconds: float = 5.0
    cover_seconds: float = 2.5
    outro_seconds: float = 3.0
    background: str = "F2E8D8"
    fit: str = "contain"
    layout: str = "pair-landscape"
    bpm: float | None = None
    beats: int = 4
    transition: str = "cut"
    quality: int = 20
    overlay: str | None = None
    audio: str | None = None
    audio_volume: float = 0.85


def require_tools() -> None:
    for program in ("ffmpeg", "ffprobe"):
        if not shutil.which(program):
            raise ReelError(f"{program} was not found. Install FFmpeg and add it to PATH.")


def run(args: list[str]) -> str:
    """No shell; local paths always remain single arguments."""
    try:
        result = subprocess.run(
            args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        return result.stdout
    except FileNotFoundError as exc:
        raise ReelError(f"Missing executable: {args[0]}") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.strip()[-1000:] or str(exc)
        raise ReelError(f"Media command failed ({args[0]}): {detail}") from exc


def media_info(path: Path) -> Media:
    p = path.expanduser().resolve()
    if not p.is_file() or p.suffix.lower() not in SUPPORTED:
        raise ReelError(f"Unsupported or missing media: {path.name}")
    raw = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-select_streams", "v:0",
               "-show_streams", "-show_format", "-of", "json", str(p)])
    try:
        data = json.loads(raw)
        stream = data["streams"][0]
        w, h = int(stream["width"]), int(stream["height"])
        rotation = next((sd.get("rotation", 0) for sd in stream.get("side_data_list", [])
                         if "rotation" in sd), stream.get("tags", {}).get("rotate", 0))
        if abs(round(float(rotation))) % 180 == 90:
            w, h = h, w
        kind = "image" if p.suffix.lower() in IMAGES else "video"
        duration = 0.0
        if kind == "video":
            for v in (stream.get("duration"), data.get("format", {}).get("duration")):
                try:
                    candidate = float(v)
                    if math.isfinite(candidate) and candidate > 0:
                        duration = candidate
                        break
                except (ValueError, TypeError):
                    continue
        if w <= 0 or h <= 0 or (kind == "video" and (not math.isfinite(duration) or duration <= 0)):
            raise ValueError("no valid dimensions or duration")
        return Media(str(p), kind, w, h, duration)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ReelError(f"Cannot read video or image information for {p.name}.") from exc


def natural_key(path: Path) -> tuple:
    """Sort 2 before 10, including mixed numeric and textual names."""
    chunks = re.split(r"(\d+)", path.name.casefold())
    return tuple((1, int(x)) if x.isdigit() else (0, x) for x in chunks)


def collect_sources(paths: Iterable[str], excluded: Iterable[Path] = ()) -> list[Path]:
    seen = {p.expanduser().resolve() for p in excluded}
    result: list[Path] = []
    for name in paths:
        p = Path(name).expanduser()
        if p.is_dir():
            candidates = sorted(
                (x for x in p.iterdir() if x.is_file() and x.suffix.lower() in SUPPORTED),
                key=natural_key,
            )
        elif p.is_file() and p.suffix.lower() in SUPPORTED:
            candidates = [p]
        else:
            raise ReelError(f"Input is not a supported file or folder: {name}")
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved not in seen:
                seen.add(resolved)
                result.append(resolved)
    if not result:
        raise ReelError("No supported input media were found.")
    return result


def validate(c: Config) -> None:
    if c.width <= 0 or c.height <= 0 or c.width % 2 or c.height % 2:
        raise ReelError("Width and height must be positive even numbers.")
    if c.fps not in (24, 25, 30, 60):
        raise ReelError("FPS must be 24, 25, 30 or 60.")
    if any(not math.isfinite(v) or not 0.25 <= v <= 120 for v in
           (c.photo_seconds, c.video_seconds, c.cover_seconds, c.outro_seconds)):
        raise ReelError("Scene times must be between 0.25 and 120 seconds.")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", c.background):
        raise ReelError("Background must be six hexadecimal digits, e.g. F2E8D8.")
    if c.bpm is not None and (not math.isfinite(c.bpm) or not 30 <= c.bpm <= 250):
        raise ReelError("BPM must be between 30 and 250.")
    if not 1 <= c.beats <= 16:
        raise ReelError("Beats per photo must be between 1 and 16.")
    if c.fit not in ("contain", "fill") or c.layout not in ("single", "pair-landscape"):
        raise ReelError("Unsupported fit or layout.")
    if c.transition not in ("cut", "fade"):
        raise ReelError("Unsupported transition.")
    if not 15 <= c.quality <= 35:
        raise ReelError("CRF quality must be between 15 and 35.")
    if not math.isfinite(c.audio_volume) or not 0 <= c.audio_volume <= 2:
        raise ReelError("Audio volume must be between 0 and 2.")


def frames_for(media: Media, c: Config, role: str = "body") -> int:
    if role == "cover":
        seconds = c.cover_seconds
    elif role == "outro":
        seconds = c.outro_seconds
    elif media.kind == "image":
        seconds = c.beats * 60 / c.bpm if c.bpm else c.photo_seconds
    else:
        seconds = c.video_seconds
    if media.kind == "video":
        seconds = min(media.duration, seconds)
    return max(1, round(seconds * c.fps))


def plan_scenes(media: list[Media], c: Config, cover: Media | None = None,
                outro: Media | None = None) -> list[Scene]:
    validate(c)
    scenes: list[Scene] = []
    if cover:
        scenes.append(Scene((cover,), frames_for(cover, c, "cover"), "cover"))
    i = 0
    while i < len(media):
        a = media[i]
        pair = c.layout == "pair-landscape" and a.kind == "image" and a.landscape
        if pair and i + 1 < len(media):
            b = media[i + 1]
            if b.kind == "image" and b.landscape:
                scenes.append(Scene((a, b), frames_for(a, c)))
                i += 2
                continue
        scenes.append(Scene((a,), frames_for(a, c)))
        i += 1
    if outro:
        scenes.append(Scene((outro,), frames_for(outro, c, "outro"), "outro"))
    return scenes


def scale_filter(w: int, h: int, c: Config) -> str:
    color = "0x" + c.background
    if c.fit == "fill":
        return (f"scale={w}:{h}:force_original_aspect_ratio=increase:"
                f"force_divisible_by=2,crop={w}:{h},setsar=1")
    return (f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:{color},setsar=1")


def input_arg(m: Media, fps: int) -> list[str]:
    return ["-protocol_whitelist", "file,pipe", "-loop", "1", "-framerate", str(fps), "-i", m.path] if m.kind == "image" else ["-protocol_whitelist", "file,pipe", "-i", m.path]


def render_scene(scene: Scene, c: Config, destination: Path) -> None:
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-filter_complex_threads", "1"]
    for m in scene.media:
        args.extend(input_arg(m, c.fps))
    filters: list[str] = []
    if scene.layout == "pair":
        # Two landscape photos, both wholly visible; no stretching. A gentle
        # central gutter is part of the designed background, not a cropped edge.
        gap = max(4, (c.width // 36) // 2 * 2)
        top = ((c.height - gap) // 2) // 2 * 2
        bottom = c.height - gap - top
        for i, ht in enumerate((top, bottom)):
            filters.append(f"[{i}:v]fps={c.fps},{scale_filter(c.width, ht, c)},format=yuv420p[p{i}]")
        filters.append(f"[p0]pad={c.width}:{top + gap}:0:0:0x{c.background}[withgap]")
        filters.append("[withgap][p1]vstack=inputs=2[base]")
    else:
        filters.append(f"[0:v]fps={c.fps},{scale_filter(c.width,c.height,c)},format=yuv420p[base]")
    duration = scene.frames / c.fps
    current = "base"
    if c.transition == "fade" and scene.role == "body":
        t = min(.15, duration / 5)
        filters.append(f"[{current}]fade=t=in:st=0:d={t:.6f}:color=0x{c.background},"
                       f"fade=t=out:st={duration-t:.6f}:d={t:.6f}:color=0x{c.background}[soft]")
        current = "soft"
    if c.overlay and scene.role != "outro":
        idx = len(scene.media)
        args.extend(["-protocol_whitelist", "file,pipe", "-i", str(Path(c.overlay).expanduser().resolve())])
        filters.append(f"[{idx}:v]scale={c.width}:{c.height},format=rgba[logo]")
        filters.append(f"[{current}][logo]overlay=0:0:eof_action=repeat[overlaid]")
        current = "overlaid"
    # Constant frame count; a video with irregular timestamps may end early.
    # tpad extends its actual last frame only if needed for a rounded frame.
    filters.append(f"[{current}]tpad=stop_mode=clone:stop_duration={1/c.fps:.6f},"
                   f"trim=duration={duration:.9f},setpts=PTS-STARTPTS,format=yuv420p[outv]")
    args += ["-filter_complex", ";".join(filters), "-map", "[outv]", "-an",
             "-frames:v", str(scene.frames), "-r", str(c.fps), "-c:v", "libx264",
             "-threads", "4", "-preset", "medium", "-crf", str(c.quality),
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destination)]
    run(args)


def check_audio(path: str) -> None:
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise ReelError("Audio file does not exist.")
    raw = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-select_streams", "a:0", "-show_entries",
               "stream=codec_type", "-of", "json", str(p)])
    if not json.loads(raw).get("streams"):
        raise ReelError("The chosen audio file does not contain an audio stream.")


def build(scenes: list[Scene], c: Config, output: Path, overwrite: bool = False,
          progress=print) -> None:
    validate(c)
    if not scenes:
        raise ReelError("No clips to render.")
    output = output.expanduser().resolve()
    if output.suffix.lower() != ".mp4":
        raise ReelError("Output must have the .mp4 extension.")
    if output.exists() and not overwrite:
        raise ReelError("Output already exists; choose another name or use --overwrite.")
    if any(output == Path(m.path).resolve() for s in scenes for m in s.media):
        raise ReelError("Output must not be one of the input files.")
    if c.audio:
        check_audio(c.audio)
        if output == Path(c.audio).expanduser().resolve():
            raise ReelError("Output must not overwrite the supplied audio.")
    if c.overlay:
        p = Path(c.overlay).expanduser().resolve()
        if p.suffix.lower() != ".png" or not p.is_file():
            raise ReelError("Overlay must be an existing transparent PNG.")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Use a temporary directory under the output parent, so final rename is atomic.
    with tempfile.TemporaryDirectory(prefix=".localreel-", dir=output.parent) as td:
        tmp = Path(td)
        for i, scene in enumerate(scenes):
            progress(f"Rendering {i+1}/{len(scenes)}: {scene.role} / {scene.layout}")
            render_scene(scene, c, tmp / f"scene-{i:05d}.mp4")
        # The concat list contains controlled basenames, not user-supplied strings.
        listing = tmp / "concat.txt"
        listing.write_text("".join(f"file 'scene-{i:05d}.mp4'\n" for i in range(len(scenes))),
                           encoding="utf-8")
        video = tmp / "video.mp4"
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
             "-safe", "1", "-i", str(listing), "-map", "0:v", "-c", "copy",
             "-movflags", "+faststart", str(video)])
        finished = tmp / "finished.mp4"
        total = sum(s.frames for s in scenes) / c.fps
        if c.audio:
            progress("Adding your local audio track.")
            fade = min(.5, total/4)
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video),
                 "-protocol_whitelist", "file,pipe", "-stream_loop", "-1", "-i", str(Path(c.audio).expanduser().resolve()),
                 "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                 "-b:a", "160k", "-af", f"volume={c.audio_volume},afade=t=out:st={total-fade:.6f}:d={fade:.6f}",
                 "-t", f"{total:.9f}", "-movflags", "+faststart", str(finished)])
        else:
            finished = video
        if output.exists() and not overwrite:
            raise ReelError("Output appeared during rendering; refusing to overwrite it.")
        # FFmpeg must be able to decode the complete file before publication.
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-xerror", "-i", str(finished),
             "-f", "null", "-"])
        if overwrite:
            os.replace(finished, output)
        else:
            try:
                os.link(finished, output)
            except FileExistsError as exc:
                raise ReelError("Output appeared during rendering; refusing to overwrite it.") from exc
            except OSError as exc:
                raise ReelError("Could not save output atomically. Try a local filesystem or --overwrite with a new output filename.") from exc
    progress(f"Finished: {output} ({total:.2f}s planned)")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, epilog="Images and clips only leave your computer if you share the result.")
    p.add_argument("inputs", nargs="*", help="Media files or folders; explicit file order is preserved.")
    p.add_argument("-o", "--output", default="reel.mp4")
    p.add_argument("--resolution", type=int, choices=(720, 1080), default=1080)
    p.add_argument("--fps", type=int, choices=(24, 25, 30, 60), default=30)
    p.add_argument("--photo-seconds", type=float, default=2.5)
    p.add_argument("--video-seconds", type=float, default=5.0)
    p.add_argument("--bpm", type=float, help="Manual BPM; each image scene lasts --beats beats.")
    p.add_argument("--beats", type=int, default=4)
    p.add_argument("--fit", choices=("contain", "fill"), default="contain")
    p.add_argument("--layout", choices=("single", "pair-landscape"), default="pair-landscape")
    p.add_argument("--background", default="F2E8D8")
    p.add_argument("--transition", choices=("cut", "fade"), default="cut")
    p.add_argument("--cover", help="Optional image/video shown before the body.")
    p.add_argument("--cover-seconds", type=float, default=2.5)
    p.add_argument("--outro", help="Optional image/video shown after the body.")
    p.add_argument("--outro-seconds", type=float, default=3.0)
    p.add_argument("--overlay", help="Optional transparent PNG to composite on body/cover.")
    p.add_argument("--audio", help="Optional local, authorized audio file. Loops/trims to the cut.")
    p.add_argument("--audio-volume", type=float, default=.85)
    p.add_argument("--quality", type=int, default=20, help="H.264 CRF 15–35; lower is higher quality.")
    p.add_argument("--dry-run", action="store_true", help="Print planned scenes as JSON; do not render.")
    p.add_argument("--overwrite", action="store_true")
    p.add_argument("--version", action="version", version=VERSION)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        require_tools()
        if not args.inputs:
            raise ReelError("Choose one or more source files or folders.")
        c = Config(width=args.resolution, height=args.resolution * 16 // 9,
                   fps=args.fps, photo_seconds=args.photo_seconds, video_seconds=args.video_seconds,
                   cover_seconds=args.cover_seconds, outro_seconds=args.outro_seconds,
                   background=args.background, fit=args.fit, layout=args.layout, bpm=args.bpm,
                   beats=args.beats, transition=args.transition,
                   quality=args.quality, overlay=args.overlay, audio=args.audio,
                   audio_volume=args.audio_volume)
        validate(c)
        excluded = [Path(p) for p in (args.output, args.cover, args.outro, args.overlay, args.audio) if p]
        media = [media_info(p) for p in collect_sources(args.inputs, excluded)]
        scenes = plan_scenes(media, c, media_info(Path(args.cover)) if args.cover else None,
                             media_info(Path(args.outro)) if args.outro else None)
        if args.dry_run:
            print(json.dumps({"config": asdict(c), "scenes": [asdict(s) for s in scenes],
                              "seconds": sum(s.frames for s in scenes)/c.fps}, indent=2, ensure_ascii=False))
        else:
            build(scenes, c, Path(args.output), args.overwrite)
        return 0
    except ReelError as exc:
        print(f"LocalReel: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
