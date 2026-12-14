"""Build docs/demo.gif: a captioned slideshow of the screenshots in docs/screenshots/."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
W, H, BAR = 960, 720, 70
FRAMES = [
    ("telegram_intake.png", "1. Send a meeting recording to the Telegram bot (or a form / Drive folder)"),
    ("wf_01_intake.png", "2. 01 Intake: three entry points, one normalised payload"),
    ("wf_02_transcribe_extract.png", "3. 02: chunk audio, Whisper transcript, LLM extraction, validation, quote check"),
    ("telegram_approval.png", "4. Review on your phone: Approve, Edit or Reject"),
    ("telegram_approved.png", "5. Approved: Notion tasks, Gmail draft (never sent), Calendar event"),
    ("telegram_digest.png", "6. Every day at 9:00 IST: what is overdue or due today"),
]


def font(size):
    for name in ("segoeuib.ttf", "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def frame(img_path, caption):
    canvas = Image.new("RGB", (W, H), (24, 24, 27))
    draw = ImageDraw.Draw(canvas)
    f = font(22)
    draw.text((W // 2, BAR // 2), caption, font=f, fill=(240, 240, 240), anchor="mm")
    im = Image.open(img_path).convert("RGB")
    im.thumbnail((W - 40, H - BAR - 20), Image.LANCZOS)
    canvas.paste(im, ((W - im.width) // 2, BAR + (H - BAR - 20 - im.height) // 2 + 10))
    return canvas


def main():
    frames = [frame(SHOTS / name, cap) for name, cap in FRAMES]
    out = ROOT / "docs" / "demo.gif"
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=4500, loop=0, optimize=True)
    print(f"wrote {out} ({len(frames)} frames, {out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
