# LocalReel Toolkit

A privacy-first, local photo and video composer for 9:16 vertical videos. It is designed for people who assemble event recaps, classroom highlights and social-media clips from media they already own, without uploading their original files to a service.

**Status:** early public release, v0.1.0. Feedback and reproducible bug reports are welcome. It is not a generative video model, a social-network uploader, or a substitute for a full editing application.

[Turkish documentation](README.tr.md)

## What it does

- Makes standard H.264 MP4 videos in **720 × 1280** or **1080 × 1920**.
- Uses explicit file order or natural filename order (2.jpg before 10.jpg).
- Keeps original aspect ratios. Default **contain** fits on a solid background; **fill** explicitly crops. No stretching, face reconstruction, or AI filters.
- Pairs consecutive landscape **photos** into a two-image vertical collage, without dropping an unpaired final photo. Portraits and clips remain separate.
- Sets photo durations in seconds or manually entered BPM/beats; limits video duration to a user-selected maximum. BPM mode does not detect musical beats automatically.
- Supports an optional cover, outro, transparent PNG frame, and user-supplied audio. Source audio is muted; optional audio loops/trims with a gentle end fade. It does not download songs.
- Offers cut/fade transitions, a JSON dry-run of the sequence, optional desktop UI, and safe output handling.
- Runs locally using the standard Python library and FFmpeg. No account, API key, or network is required.

## Setup

Install Python 3.10 or newer and a build of [FFmpeg](https://ffmpeg.org/download.html) with H.264/libx264 and AAC support. Put ffmpeg and ffprobe on your PATH. Clone or download this repository.

    python localreel.py --help

If necessary, use python3 or (on Windows) py -3 instead. The optional GUI requires Tkinter (bundled with standard Windows/macOS Python installers; on Debian/Ubuntu install python3-tk).

## Examples

Render a folder of photos/clips to a 1080p vertical video:

    python localreel.py ./media -o recap.mp4

Use a user-owned music file, align photo duration to 128 BPM, include a logo frame and custom cover/outro:

    python localreel.py ./media -o recap.mp4 --bpm 128 --beats 4 --audio ./music.wav --overlay ./frame.png --cover ./cover.jpg --outro ./outro.mp4 --transition fade

Keep every image in a single scene with a navy background and test the plan before rendering:

    python localreel.py ./media -o reel.mp4 --layout single --background 132C45 --dry-run

The dry-run prints local paths, frame counts and planned duration to your console. Do not paste private paths or media into a public issue.

### Desktop interface

    python gui.py

Add files or folders, reorder them if desired, choose settings and optional assets, preview the plan, then click Render MP4. The GUI invokes the same CLI locally. Folder inputs are not recursive. Existing output files are not replaced without explicit confirmation.

### A synthetic demo

Create geometric test-only images and a short video locally, then render them:

    python examples/make_demo.py demo-media
    python localreel.py demo-media --resolution 720 -o example.mp4 --photo-seconds 1.5 --transition fade

The demo contains no private photos or music. Replace the demo media with your own authorized assets.

## Technical notes

- Image extensions: JPEG, PNG, WebP, BMP, TIFF. Clip extensions: MP4, MOV, MKV, WebM, M4V, AVI. Actual decodability depends on FFmpeg's installed codecs.
- Default video sampling is 30 FPS. Unsupported/corrupt media produce an error rather than silently being omitted.
- Scenes use one consistent size and pixel format; the final MP4 is fully decoded locally before saving. No output is overwritten unless explicitly allowed.
- Source video audio is intentionally muted. Use only audio you have permission to include.
- The transparent PNG overlay should match the target 9:16 ratio. It applies to body and cover, not the outro.
- The first release uses hard cuts or short fades. Manual timelines, automatic beat detection, advanced motion effects, subtitles and hardware acceleration are not implemented.
- Tested locally with synthetic fixtures. GUI behavior across operating systems and codecs has not yet been independently confirmed.

## Tests and contributions

    python -m unittest discover -s tests -v

Integration tests create synthetic media and check actual FFmpeg rendering, frame size, duration, audio handling, cover/outro, and uncropped aspect-ratio behavior. They skip if FFmpeg is missing. See [CONTRIBUTING.md](CONTRIBUTING.md) for the safest way to report a bug.

## License

MIT. See [LICENSE](LICENSE). FFmpeg is a separately installed program under its own license; this repository does not bundle FFmpeg or third-party media.
