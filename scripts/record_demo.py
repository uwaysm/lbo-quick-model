"""Record the offline sample with python scripts/record_demo.py [--screenshots]."""

import argparse
from array import array
from collections.abc import Iterator
from contextlib import contextmanager
from html import escape
import json
from math import cos, sin, tau
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from typing import TypedDict
from urllib.error import URLError
from urllib.request import urlopen
import wave

from openpyxl import load_workbook
from PIL import ImageFont
from playwright.sync_api import Locator, Page, expect, sync_playwright

from lbo_quick.excel import AUD, MULTIPLE, PERCENT, YEAR

if __package__:
    from .capture_screenshots import ROOT, SIZE, capture, scroll_to, wait_for_dashboard
else:
    from capture_screenshots import ROOT, SIZE, capture, scroll_to, wait_for_dashboard

WORK = ROOT / "exports/demo_work"
MEDIA = ROOT / "docs/media"
STAGING = ROOT.parent / "_staging"
FPS = 30


class Scene(TypedDict):
    id: str
    action: str
    narration: str
    caption: str
    start: float
    end: float
    narration_seconds: float


def ffmpeg(*args: str | float | Path, report: bool = False) -> str:
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel",
         "info" if report else "error", *map(str, args)],
        cwd=WORK, check=True, text=True, stderr=subprocess.PIPE if report else None,
    ).stderr or ""


def duration(path: Path) -> float:
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", path,
    ]))


def narrate(voice: str) -> list[Scene]:
    """Pad each spoken line to whole video frames and preserve sample alignment."""
    scenes = json.loads((ROOT / "scripts/demo_narration.json").read_text())
    model = Path(voice)
    if not model.is_file():
        model = STAGING / "voices" / model.with_suffix(".onnx")
    if not model.is_file():
        raise FileNotFoundError(f"Local Piper voice missing at {model}")
    piper = STAGING / "tts/bin/piper"
    # Piper writes one timestamped file per line. Load the model only once.
    with TemporaryDirectory(dir=WORK) as tmp:
        subprocess.run([
            piper if piper.exists() else "piper", "-m", model.resolve(),
            "-d", tmp, "--sentence-silence", "0.13",
        ], input="\n".join(s["narration"] for s in scenes), text=True, check=True)
        clips = sorted(Path(tmp).glob("*.wav"), key=lambda p: int(p.stem))
        seconds = sum(map(duration, clips))
        # Allow for different speaking rates while keeping the pauses natural.
        padding = .8 * len(scenes)
        tempo = 1 if 62 <= seconds + padding <= 88 else seconds / (76 - padding)
        with wave.open(str(WORK / "voice.wav"), "wb") as track:
            track.setparams((1, 2, 48000, 0, "NONE", ""))
            frame = 0
            for scene, clip in zip(scenes, clips, strict=True):
                if len(scene["caption"]) > 65:
                    raise ValueError(f"Caption too long in {scene['id']}")
                path = WORK / f"{scene['id']}.wav"
                ffmpeg("-i", clip, "-af", f"atempo={tempo}" if tempo != 1 else "anull",
                       "-ar", 48000, "-ac", 1, path)
                with wave.open(str(path)) as wav:
                    n = wav.getnframes()
                    frames = round((n / 48000 + .8) * FPS)
                    scene.update(start=frame / FPS, end=(frame + frames) / FPS,
                                 narration_seconds=n / 48000)
                    frame += frames
                    lead = 14400  # 300 ms
                    track.writeframes(bytes(lead * 2))
                    track.writeframes(wav.readframes(n))
                    track.writeframes(bytes((frames * (48000 // FPS) - lead - n) * 2))
    (WORK / "timeline.json").write_text(json.dumps(scenes, indent=2) + "\n")
    return scenes


def music() -> None:
    """One seamless loop. Overlap the last two seconds of each chord with the next."""
    rate = 24000
    chords = [(48, 55, 59, 64), (45, 52, 55, 60), (41, 48, 57, 64), (43, 50, 55, 59)]
    samples = array("h", [0]) * (20 * rate)
    for index, chord in enumerate(chords):
        notes = [tau * 440 * 2 ** ((key - 69) / 12) for key in chord]
        for i in range(7 * rate):
            t = i / rate
            ramp = min(t, 2, 7 - t) / 2
            envelope = (1 - cos(tau / 2 * ramp)) / 2
            sound = sum(sin(f * t) + .09 * sin(2 * f * t) for f in notes)
            samples[(index * 5 * rate + i) % len(samples)] += round(850 * envelope * sound)
    with wave.open(str(WORK / "pad.wav"), "wb") as pad:
        pad.setparams((1, 2, rate, 0, "NONE", ""))
        pad.writeframes(samples.tobytes())


LOUDNESS = "loudnorm=I=-16:TP=-2.5:LRA=9"  # Leave headroom for AAC encoding.


def measure(path: str | Path) -> dict[str, str]:
    log = ffmpeg("-i", path, "-vn", "-af", LOUDNESS + ":print_format=json",
                 "-f", "null", "-", report=True)
    return json.loads(log[log.rindex("{"):log.rindex("}") + 1])


def mix_audio(total: float) -> dict[str, str]:
    music()
    graph = (
        "[0:a]highpass=f=75,pan=stereo|c0=c0|c1=c0,asplit[voice][key];"
        f"[1:a]atrim=duration={total},lowpass=f=600,pan=stereo|c0=c0|c1=c0,"
        f"adelay=0|17,afade=in:d=2,afade=out:st={total-3}:d=3[pad];"
        "[pad][key]sidechaincompress=threshold=0.045:ratio=3:attack=40:release=650[bed];"
        "[voice][bed]amix=inputs=2:duration=first:normalize=0"
    )
    ffmpeg("-i", "voice.wav", "-stream_loop", -1, "-i", "pad.wav",
           "-filter_complex", graph, "-ar", 48000, "-c:a", "pcm_f32le", "mix.wav")
    levels = measure("mix.wav")
    params = ":".join(f"measured_{key}={levels['input_' + key.lower()]}"
                      for key in ("I", "TP", "LRA", "thresh"))
    ffmpeg("-i", "mix.wav", "-af",
           f"{LOUDNESS}:{params}:offset={levels['target_offset']}:linear=true",
           "-ar", 48000, "-ac", 2, "-c:a", "aac", "-b:a", "160k", "audio.m4a")
    return measure("audio.m4a")


@contextmanager
def serve() -> Iterator[str]:
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
    except PermissionError:
        raise SystemExit("Recording needs a local TCP port. This environment blocks loopback sockets.") from None
    url = f"http://127.0.0.1:{port}"
    with (WORK / "streamlit.log").open("w") as log:
        process = subprocess.Popen([
            sys.executable, "-m", "streamlit", "run", "app/streamlit_app.py",
            "--server.port", str(port), "--server.address", "127.0.0.1",
            "--server.headless", "true", "--server.fileWatcherType", "none",
        ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    break
                try:
                    with urlopen(url + "/_stcore/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError(f"Streamlit startup timed out. See {log.name}")
            if process.poll() is not None:
                raise RuntimeError(f"Streamlit failed to start. See {log.name}")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def workbook_card(path: Path) -> str:
    """Preview the actual downloaded Summary in the workbook's AUD formats."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book["Summary"]
        table = [f"<strong>{escape(path.name)} · Summary</strong>",
                 f"<small>{escape(sheet['A2'].value)}</small>",
                 f'<table><tr><th colspan="4">{escape(sheet["A3"].value)}</th></tr>']
        for row in sheet.iter_rows(min_row=4, max_row=9):
            table.append("<tr>")
            for cell in row:
                value = cell.value
                if cell.number_format == AUD:
                    value = f"A${value:,.0f}"
                elif cell.number_format == PERCENT:
                    value = f"{value:.1%}"
                elif cell.number_format == MULTIPLE:
                    value = f"{value:.2f}x"
                elif cell.number_format == YEAR:
                    value = f"Year {value}"
                table.append(f"<td>{escape(str(value))}</td>")
            table.append("</tr>")
        tabs = "".join(f"<span>{escape(name)}</span>" for name in book.sheetnames)
        return "".join(table) + f"</table><nav>{tabs}</nav>"
    finally:
        book.close()


class Walkthrough:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.main = page.get_by_test_id("stMain")
        self.sidebar = page.get_by_test_id("stSidebarContent")
        self.metrics = self.main.get_by_test_id("stMetric")
        self.chart = self.main.get_by_test_id("stPlotlyChart")
        self.tabs = self.main.get_by_role("tablist")
        self.grids = self.main.locator("table.heat")
        self.pointer = (330., 185.)
        self.check_returns("26.3%", "3.22x")
        page.evaluate("""() => {
            const pointer = document.querySelector('#demo-pointer');
            document.addEventListener('mousemove', e => {
                pointer.style.transform = 'translate('+e.clientX+'px,'+e.clientY+'px)';
            }, true);
            document.addEventListener('mousedown', e => {
                const dot = document.createElement('div');
                dot.style.cssText = 'position:fixed;width:32px;height:32px;background:#00786e55;'
                    + 'border:2px solid #00786e;border-radius:50%;pointer-events:none;z-index:2147483644';
                dot.style.left = e.clientX-16+'px';
                dot.style.top = e.clientY-16+'px';
                document.body.append(dot);
                dot.animate([{transform:'scale(.5)'},{transform:'scale(1.5)',opacity:0}],
                            430).finished.then(() => dot.remove());
            }, true);
        }""")
        page.mouse.move(*self.pointer)
        page.wait_for_timeout(500)

    def check_returns(self, irr: str, moic: str) -> None:
        """Wait on both outputs of the WebSocket rerun before continuing."""
        values = self.metrics.get_by_test_id("stMetricValue")
        expect(values.nth(0)).to_have_text(irr, timeout=20000)
        expect(values.nth(1)).to_have_text(moic, timeout=20000)
        wait_for_dashboard(self.page)
        self.page.wait_for_timeout(450)

    def move(self, x: float, y: float, ms: int = 650) -> None:
        x0, y0 = self.pointer
        start = time.monotonic()
        while True:
            t = min(1, (time.monotonic() - start) * 1000 / ms)
            k = (1 - cos(t * tau / 2)) / 2
            self.page.mouse.move(x0 + (x-x0)*k, y0 + (y-y0)*k)
            if t == 1:
                break
            self.page.wait_for_timeout(24)
        self.pointer = (x, y)

    def point(self, target: Locator, ms: int = 600, fraction: float = .5) -> None:
        target.wait_for(state="visible")
        box = target.bounding_box()
        self.move(box["x"] + box["width"] * fraction, box["y"] + box["height"]/2, ms)

    def click(self, target: Locator, ms: int = 600) -> None:
        self.point(target, ms)
        self.page.wait_for_timeout(160)
        target.click(delay=100)

    def card(self, name: str, html: str = "") -> None:
        self.page.evaluate("""([name, html]) => {
            const card = document.querySelector('#demo-card');
            card.querySelector('section').innerHTML = html;
            card.className = name;
            card.style.opacity = '1';
        }""", [name, html])

    def title(self) -> None:
        self.page.locator("#demo-sync").evaluate("el => el.remove()")

    def show_sample(self) -> None:
        self.page.locator("#demo-card").evaluate("el => el.style.opacity = '0'")
        self.page.wait_for_timeout(1400)
        self.point(self.metrics.nth(3), 1000, .84)
        self.page.wait_for_timeout(1650)
        self.point(self.metrics.nth(1), 1100, .82)

    def show_funding(self) -> None:
        scroll_to(self.main, self.tabs, y=370, ms=1050)
        table = self.main.locator("table.dataframe:visible")
        self.point(table.get_by_text("A$2,600,000", exact=True), 800, .52)
        self.page.wait_for_timeout(2300)
        self.point(table.get_by_text("Senior debt", exact=True), 700, .55)
        self.point(table.get_by_text("Mezzanine debt", exact=True), 550, .65)
        self.page.wait_for_timeout(850)
        self.point(table.get_by_text("Minimum cash", exact=True), 800, .47)
        self.page.wait_for_timeout(1100)
        scroll_to(self.main, ms=850)

    def increment(self, label: str, irr: str, moic: str) -> None:
        control = self.sidebar.get_by_test_id("stNumberInput").filter(has_text=label)
        button = control.get_by_test_id("stNumberInputStepUp")
        if button.is_visible():
            self.click(button)
        else:
            field = control.locator("input")
            self.click(field)
            field.press("ArrowUp")
        self.check_returns(irr, moic)

    def raise_offer(self) -> None:
        self.increment("Entry multiple", "22.9%", "2.81x")
        self.point(self.metrics.first, 700, .82)
        self.page.wait_for_timeout(1150)
        senior = self.sidebar.get_by_text("Senior debt", exact=True)
        self.click(senior)
        loan = self.sidebar.get_by_test_id("stNumberInput").filter(has_text="Senior multiple")
        loan.wait_for()
        self.page.wait_for_timeout(350)
        scroll_to(self.sidebar, loan, y=520, ms=600)
        self.increment("Senior multiple", "24.7%", "3.02x")
        self.point(self.metrics.nth(1), 650, .82)
        self.page.wait_for_timeout(550)
        scroll_to(self.sidebar, ms=550)
        self.click(senior, 450)

    def change_sale(self) -> None:
        thumb = self.sidebar.get_by_test_id("stSliderThumbValue").locator("..")
        self.point(thumb)
        # A keyboard step moves exactly one year at any sidebar width.
        self.sidebar.get_by_role("slider").press("ArrowLeft")
        expect(self.sidebar.get_by_test_id("stSliderThumbValue")).to_have_text("4")
        self.point(thumb, 250)
        self.check_returns("25.6%", "2.48x")
        self.page.wait_for_timeout(800)
        self.increment("Exit multiple", "27.7%", "2.66x")
        self.point(self.metrics.first, 800, .82)
        self.page.wait_for_timeout(700)
        self.point(self.metrics.nth(1), 750, .82)

    def show_debt(self) -> None:
        bars = self.chart.locator(".barlayer .trace").first.locator(".point path")
        expect(bars).to_have_count(5)
        self.point(bars.first)
        self.page.wait_for_timeout(600)
        self.point(bars.last, 1200)
        self.page.wait_for_timeout(600)
        self.click(self.tabs.get_by_role("tab", name="Debt schedule"))
        senior = self.main.locator("table.dataframe:visible").first
        senior.get_by_text("Closing debt", exact=True).wait_for()
        scroll_to(self.main, self.tabs, y=140, ms=1000)
        self.point(senior.get_by_text("Mandatory repayments", exact=True), 650, .68)
        self.page.wait_for_timeout(550)
        self.point(senior.get_by_text("Cash sweep", exact=True), 520, .45)
        self.point(senior.locator("tr").last.locator("td").last, 1050, .34)

    def compare_prices(self) -> None:
        self.click(self.tabs.get_by_role("tab", name="Sensitivity"))
        expect(self.grids).to_have_count(4)
        scroll_to(self.main, self.tabs, y=70, ms=550)
        base = self.grids.first.locator(".selected")
        lower = base.locator("xpath=preceding-sibling::td[1]")
        expect(lower).to_have_text("23.3%")
        self.point(base, 750, .29)
        self.page.wait_for_timeout(1550)
        self.point(lower, 800, .29)

    def compare_years(self) -> None:
        heading = self.main.get_by_text("Leverage × exit year · IRR", exact=True)
        scroll_to(self.main, heading, y=100, ms=1250)
        # Show the change in total proceeds first, then the annual rate.
        for i in (3, 2):
            base = self.grids.nth(i).locator(".selected")
            self.point(base, 750, .26)
            self.page.wait_for_timeout(450)
            self.point(base.locator("xpath=following-sibling::td[1]"), 750, .26)
            self.page.wait_for_timeout(850)

    def download_excel(self) -> None:
        scroll_to(self.main, ms=1250)
        button = self.main.get_by_test_id("stDownloadButton").get_by_role("button")
        with self.page.expect_download() as download:
            self.click(button, 750)
        path = WORK / "lbo_model.xlsx"
        download.value.save_as(path)
        self.page.wait_for_timeout(400)
        self.card("workbook", workbook_card(path))
        self.page.wait_for_timeout(3500)

    def credits(self) -> None:
        self.card("credits")


def record(url: str, scenes: list[Scene], screenshots: bool = False) -> tuple[int, list[float]]:
    with sync_playwright() as api:
        browser = api.chromium.launch()
        if screenshots:
            # Take clean stills in a separate session without the video overlays.
            sample = browser.new_page(viewport=SIZE, device_scale_factor=1)
            capture(sample, url)
            sample.close()
        context = browser.new_context(
            viewport=SIZE, device_scale_factor=1, accept_downloads=True,
            record_video_dir=WORK, record_video_size=SIZE, record_video_fps=FPS,
        )
        # Cover the dashboard as soon as the parser creates the body, before
        # Streamlit paints. Keep the card in place throughout the cold start.
        overlay = (ROOT / "scripts/demo_overlay.html").read_text()
        context.add_init_script(script="""
            if (window === window.top) {
                const observer = new MutationObserver(() => {
                    if (!document.body) return;
                    observer.disconnect();
                    document.body.insertAdjacentHTML('beforeend', %s);
                });
                observer.observe(document, {childList: true, subtree: true});
            }
        """ % json.dumps(overlay))
        page = context.new_page()
        video = page.video
        try:
            page.goto(url, wait_until="domcontentloaded")
            tour = Walkthrough(page)
            # Record actual boundaries too. A long rerun can borrow time within
            # its own shot without pushing all subsequent actions out of sync.
            start = time.monotonic()
            boundaries = [0.]
            for scene in scenes:
                print(f"Recording {scene['id']}", flush=True)
                getattr(tour, scene["action"])()
                budget = scene["end"] - scene["start"]
                remaining = start + boundaries[-1] + budget - time.monotonic()
                page.wait_for_timeout(max(250, remaining * 1000))
                boundaries.append(time.monotonic() - start)
            # Keep a still tail past Playwright's minimum final frame hold.
            page.wait_for_timeout(1250)
        finally:
            context.close()
            browser.close()
        path = video.path()
    path = path.replace(WORK / "capture.webm")
    return first_title_frame(path), boundaries


def first_title_frame(path: Path) -> int:
    """Find the first clean frame after the grey corner marker disappears."""
    # Decode the actual recording at its native frame rate. Browser startup,
    # static-frame holds and encoder shutdown don't share the action clock.
    pixels = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path), "-vf",
        "crop=32:32:8:8,scale=1:1,format=gray", "-fps_mode", "passthrough",
        "-f", "rawvideo", "-",
    ])
    marked = 0
    for frame, level in enumerate(pixels):
        if marked >= 3 and level > 200:
            return frame
        marked = marked + 1 if 70 <= level <= 90 else 0
    raise RuntimeError("Opening card timing marker missing from capture")


def ass_time(seconds: float) -> str:
    minutes, ticks = divmod(round(seconds * 100), 6000)
    return f"0:{minutes:02}:{ticks//100:02}.{ticks%100:02}"


def captions(scenes: list[Scene]) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1600
PlayResY: 1000
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,42,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    # libass scales DejaVu Sans to its line height (42 units ≈ 36 px em).
    font = ImageFont.truetype("DejaVuSans.ttf", 36)
    with (WORK / "captions.ass").open("w", encoding="utf-8") as file:
        file.write(header)
        for scene in scenes:
            text = scene["caption"]
            if not text:
                continue
            start, end = ass_time(scene["start"] + .12), ass_time(scene["end"] - .1)
            event = f"{start},{end},Default,,0,0,0,,"
            # Two layers keep the capsule translucent and the lettering opaque.
            w = round(font.getlength(text)) + 84
            if w > SIZE["width"] - 40:
                raise ValueError(f"Caption exceeds frame width in {scene['id']}")
            shape = (f"m 34 0 l {w-34} 0 b {w+11} 0 {w+11} 68 {w-34} 68 "
                     "l 34 68 b -11 68 -11 0 34 0")
            file.write(rf"Dialogue: 0,{event}{{\an7\pos({800-w//2},891)\fad(160,160)"
                       rf"\1c&H462D10&\1a&H18&\p1}}{shape}" + "\n")
            file.write(rf"Dialogue: 1,{event}{{\pos(800,925)\fad(160,160)}}{text}" + "\n")


def render(scenes: list[Scene], first_frame: int, boundaries: list[float]) -> Path:
    # Compress only overruns, linearly within each affected scene.
    pts = "PTS-STARTPTS"
    for scene, a, b in zip(scenes, boundaries[:-1], boundaries[1:], strict=True):
        extra = b - a - (scene["end"] - scene["start"])
        if abs(extra) > .001:
            pts += f"-({extra:.6f}/TB)*clip((T-STARTT-{a:.6f})/{b-a:.6f},0,1)"
    total = scenes[-1]["end"]
    filters = (f"trim=start_frame={first_frame},setpts='{pts}',fps={FPS},tpad=stop_mode=clone:stop_duration=1,"
               f"ass=captions.ass,fade=out:st={total-.45}:d=0.45")
    path = WORK / "demo.mp4"
    for crf in (23, 26, 29, 32):
        ffmpeg("-i", "capture.webm", "-i", "audio.m4a",
               "-vf", filters, "-t", total, "-c:v", "libx264", "-crf", crf,
               "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", path)
        if path.stat().st_size < 10_000_000:
            if abs(duration(path) - total) > .1:
                raise RuntimeError("Movie length does not match the narration timeline")
            return path
    raise RuntimeError("MP4 exceeds 10 MB")


def preview(movie: Path, scenes: list[Scene]) -> Path:
    # Take four seconds apiece, keeping transitions between captions out of the loop.
    timeline = {s["id"]: s for s in scenes}
    inputs = []
    for key, offset in (("sale", 1.6), ("debt", .4), ("pricing", 1.8)):
        scene = timeline[key]
        start = min(scene["start"] + offset, scene["end"] - 4.1)
        inputs.extend(["-ss", start, "-t", 4, "-i", movie])
    path = WORK / "demo-preview.gif"
    for width, colours in [(800, 256), (800, 128), (760, 96)]:
        graph = (
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0,fps=10,"
            f"scale={width}:-1:flags=lanczos,split[p][v];"
            f"[p]palettegen=max_colors={colours}:stats_mode=diff[map];"
            "[v][map]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
        )
        ffmpeg(*inputs, "-filter_complex", graph, "-an", "-loop", 0, path)
        if path.stat().st_size < 8_000_000:
            return path
    raise RuntimeError("Preview exceeds 8 MB")


def check_stills(movie: Path, scenes: list[Scene]) -> None:
    """Sample the encoded movie, including frame zero and the downloaded workbook."""
    folder = WORK / "stills"
    folder.mkdir(exist_ok=True)
    times = {s["id"]: s for s in scenes}
    for i, key in enumerate(("intro", "sale", "debt", "pricing", "export", "outro"), 1):
        scene = times[key]
        at = scene["end"] - 1.5
        if key == "intro":
            at = 0
        elif key == "sale":
            at = scene["start"] + .68 * (scene["end"] - scene["start"])
        ffmpeg("-ss", at, "-i", movie, "-frames:v", 1, folder / f"{i:02}-{key}.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", default="en_GB-alba-medium",
                        help="Piper model name in ../_staging/voices or a local .onnx path")
    parser.add_argument("--screenshots", action="store_true",
                        help="Also capture the default deal in docs/img before recording")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    scenes = narrate(args.voice)
    total = scenes[-1]["end"]
    if not 60 <= total <= 90:
        raise RuntimeError(f"Narration outside the 60–90 second window ({total:.1f}s)")
    for scene in scenes:
        print(f"{scene['start']:5.2f} – {scene['end']:5.2f}s  {scene['id']}  "
              f"{scene['narration']}", flush=True)
    captions(scenes)
    levels = mix_audio(total)
    print(f"AAC mix {levels['input_i']} LUFS, {levels['input_tp']} dBTP", flush=True)
    if abs(float(levels["input_i"]) + 16) > 1 or float(levels["input_tp"]) > -1.5:
        raise RuntimeError("Encoded audio outside the target loudness range")
    with serve() as url:
        first_frame, boundaries = record(url, scenes, args.screenshots)
    movie = render(scenes, first_frame, boundaries)
    check_stills(movie, scenes)
    gif = preview(movie, scenes)
    MEDIA.mkdir(parents=True, exist_ok=True)
    for path in (movie, gif):
        shutil.copyfile(path, MEDIA / path.name)
        print(f"docs/media/{path.name}  {duration(path):.2f}s  {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
