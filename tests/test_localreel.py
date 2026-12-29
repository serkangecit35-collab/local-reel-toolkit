import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from localreel import Config, Media, ReelError, Scene, collect_sources, frames_for, plan_scenes, validate, build, media_info

def image(name, w=160, h=90):
    return Media(name, "image", w, h, 0.0)

def video(name, length=6):
    return Media(name, "video", 90, 160, length)


class PlanTests(unittest.TestCase):
    def test_adjacent_landscape_pair(self):
        s = plan_scenes([image("a"), image("b"), image("c", 90, 160), image("d")], Config())
        self.assertEqual([x.layout for x in s], ["pair", "single", "single"])
        self.assertEqual([m.path for x in s for m in x.media], ["a", "b", "c", "d"])

    def test_video_not_paired(self):
        s = plan_scenes([image("a"), video("b"), image("c")], Config())
        self.assertEqual(len(s), 3)

    def test_natural_order_and_dedup(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            for name in ["photo10.jpg", "photo2.JPG", "photo1.png", "skip.txt"]:
                (p / name).touch()
            files = collect_sources([str(p), str(p/"photo1.png")])
            self.assertEqual([x.name for x in files], ["photo1.png", "photo2.JPG", "photo10.jpg"])

    def test_output_excluded(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td); (p/"good.png").touch(); (p/"output.mp4").touch()
            self.assertEqual([x.name for x in collect_sources([str(p)], [p/"output.mp4"])], ["good.png"])

    def test_short_video_duration(self):
        self.assertEqual(frames_for(video("short", .9), Config(video_seconds=6)), 27)

    def test_bpm_rounding(self):
        self.assertEqual(frames_for(image("a"), Config(bpm=120, beats=4)), 60)

    def test_cover_outro_roles(self):
        s = plan_scenes([image("a")], Config(), image("cover"), image("outro"))
        self.assertEqual([x.role for x in s], ["cover", "body", "outro"])
        self.assertEqual([x.frames for x in s], [75, 75, 90])

    def test_invalid_settings(self):
        for c in (Config(bpm=float("nan")), Config(background="bad"), Config(fps=10),
                  Config(photo_seconds=-1), Config(width=721), Config(audio_volume=3)):
            with self.subTest(c=c), self.assertRaises(ReelError): validate(c)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable")
class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.cfg = Config(width=180, height=320, fps=24, photo_seconds=.5,
                          video_seconds=.5, cover_seconds=.5, outro_seconds=.5)
        for name, size, col in [("01.png", "320x180", "red"), ("02.png", "320x180", "green"),
                                ("03.png", "180x320", "blue")]:
            self.ff(" -f lavfi -i color=c="+col+":s="+size+" -frames:v 1 -threads 1", self.p/name)
        self.ff(" -f lavfi -i testsrc2=s=180x320:r=24:d=0.6 -c:v libx264 -pix_fmt yuv420p -threads 1", self.p/"04.mp4")
        # An original synthetic test tone, not commercial or recognizable music.
        self.ff(" -f lavfi -i sine=frequency=440:duration=0.5", self.p/"tone.wav")

    def ff(self, args, target):
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args.split(), str(target)], check=True)

    def probe(self, p):
        return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)]))

    def test_actual_mixed_render_pair_audio(self):
        from dataclasses import replace
        c = replace(self.cfg, audio=str(self.p/"tone.wav"), transition="fade")
        inputs = [media_info(self.p/x) for x in ["01.png", "02.png", "03.png", "04.mp4"]]
        out = self.p/"result.mp4"
        scenes = plan_scenes(inputs, c)
        build(scenes, c, out, progress=lambda _: None)
        data = self.probe(out); streams = data["streams"]
        self.assertEqual([(s["width"], s["height"]) for s in streams if s["codec_type"]=="video"], [(180,320)])
        self.assertTrue(any(s["codec_type"]=="audio" for s in streams))
        self.assertNotEqual(out.stat().st_size, 0)
        self.assertAlmostEqual(float(data["format"]["duration"]), 1.5, delta=.15)
        with self.assertRaises(ReelError):
            build(scenes, c, out, progress=lambda _: None)

    def test_contain_preserves_sides_and_no_audio(self):
        c = Config(width=180, height=320, fps=24, photo_seconds=.5, layout="single")
        scene = Scene((media_info(self.p/"01.png"),), 12)
        out = self.p/"contain.mp4"
        build([scene], c, out, progress=lambda _: None)
        b = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(out), "-frames:v", "1",
                                     "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        def pix(x,y): return tuple(b[(y*180+x)*3:(y*180+x)*3+3])
        top = pix(90,10); middle = pix(90,160)
        self.assertTrue(top[0]>180 and top[1]>165 and top[2]>140, top)
        self.assertTrue(middle[0]>180 and middle[1]<60 and middle[2]<60, middle)
        self.assertFalse(any(s["codec_type"]=="audio" for s in self.probe(out)["streams"]))

    def test_clip_cover_outro_overlay(self):
        from dataclasses import replace
        self.ff(" -f lavfi -i color=c=white@0.0:s=180x320,format=rgba -frames:v 1 -threads 1",
                self.p/"overlay.png")
        c=replace(self.cfg, overlay=str(self.p/"overlay.png"), layout="single")
        out=self.p/"cover-outro.mp4"
        scenes=plan_scenes([media_info(self.p/"03.png")],c,media_info(self.p/"01.png"),media_info(self.p/"04.mp4"))
        build(scenes,c,out,progress=lambda _:None)
        self.assertAlmostEqual(float(self.probe(out)["format"]["duration"]),1.5,delta=.15)

    def test_cli_dry_run_does_not_create_file(self):
        out=self.p/"dry.mp4"
        script=Path(__file__).resolve().parents[1]/"localreel.py"
        result=subprocess.run([sys.executable,str(script),str(self.p/"01.png"),str(self.p/"02.png"),
                            "-o",str(out),"--dry-run","--bpm","120","--beats","4"],
                           capture_output=True,text=True,check=True)
        doc=json.loads(result.stdout)
        self.assertEqual(len(doc["scenes"]),1);self.assertEqual(doc["seconds"],2)
        self.assertFalse(out.exists())


if __name__=="__main__":
    unittest.main()
