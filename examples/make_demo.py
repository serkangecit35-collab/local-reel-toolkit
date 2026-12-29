"""Create simple original test artwork, not user images or music."""
import shutil
import subprocess
import sys
from pathlib import Path

def gen(out: Path, source: str, filt: str, extras: list[str]):
    if out.exists():
        raise SystemExit(f"Refusing to replace {out}")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-n",
                    "-f", "lavfi", "-i", source, "-vf", filt, *extras, str(out)], check=True)

if __name__ == "__main__":
    if not shutil.which("ffmpeg"):
        raise SystemExit("Install FFmpeg first.")
    dst = Path(sys.argv[1] if len(sys.argv)>1 else "demo-media")
    dst.mkdir(parents=True, exist_ok=True)
    for name, color, size, filt in [
        ("01.png", "0x153A4E", "1080x608", "drawbox=x=220:y=100:w=640:h=400:color=0xE7A858:t=fill"),
        ("02.png", "0xC96552", "1080x608", "drawbox=x=220:y=100:w=640:h=400:color=0xEEDBB9:t=fill"),
        ("03.png", "0xD8E7D8", "608x1080", "drawbox=x=100:y=300:w=408:h=480:color=0x235849:t=fill"),
    ]:
        gen(dst/name, f"color=c={color}:s={size}", filt, ["-frames:v","1","-threads","1"])
    gen(dst/"04.mp4", "testsrc2=s=608x1080:r=30:d=1.5", "format=yuv420p",
        ["-c:v","libx264","-threads","2","-an"])
    print(f"Created synthetic demo media in {dst}")
