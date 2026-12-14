#!/usr/bin/env python3
"""Strip image metadata by whitelist rebuild: pixels only, nothing written back.

Companion to the video-scrub rule (bare profile): decode the image, bake in
EXIF orientation, convert any embedded ICC profile to sRGB, then save a fresh
file with no EXIF / XMP / IPTC / PNG text / comment / ICC metadata.

Usage:
  image-scrub.py inspect <image>
  image-scrub.py run <image> -o <output>
  image-scrub.py verify <source> <output>

Zero dependencies beyond Pillow (already on this machine).
"""
import argparse
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageCms, ImageOps, ImageSequence

SUPPORTED = {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF"}
EXT_FORMAT = {
    ".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP",
    ".gif": "GIF", ".bmp": "BMP", ".tif": "TIFF", ".tiff": "TIFF",
}
META_INFO_KEYS = ("exif", "xmp", "iptc", "icc_profile", "comment", "XML:com.adobe.xmp")


def metadata_strings(img):
    """Collect human-meaningful metadata strings from a source image (needles)."""
    needles = set()
    try:
        exif = img.getexif()
        for tag_id, value in exif.items():
            for v in (value,):
                if isinstance(v, bytes):
                    try:
                        v = v.decode("utf-8", "ignore")
                    except Exception:
                        continue
                if isinstance(v, str) and len(v.strip()) >= 5:
                    needles.add(v.strip())
            try:
                ifd = exif.get_ifd(tag_id)
                if isinstance(ifd, dict):
                    for v in ifd.values():
                        if isinstance(v, str) and len(v.strip()) >= 5:
                            needles.add(v.strip())
            except Exception:
                pass
    except Exception:
        pass
    for key, value in (img.info or {}).items():
        if key in META_INFO_KEYS or key not in ("dpi", "jfif", "jfif_version",
                                                "jfif_unit", "jfif_density",
                                                "loop", "duration", "background",
                                                "transparency", "gamma"):
            if isinstance(value, bytes):
                text = value.decode("utf-8", "ignore")
                # XMP packets: keep the whole printable payload fragments
                for frag in text.replace("<", "\n<").splitlines():
                    frag = frag.strip()
                    if len(frag) >= 8:
                        needles.add(frag)
            elif isinstance(value, str) and len(value.strip()) >= 5:
                needles.add(value.strip())
    text = getattr(img, "text", None)
    if isinstance(text, dict):
        for v in text.values():
            if isinstance(v, str) and len(v.strip()) >= 5:
                needles.add(v.strip())
    return sorted(needles)


def to_srgb(img):
    """Convert embedded ICC profile to sRGB so dropping ICC keeps colors right."""
    icc = (img.info or {}).get("icc_profile")
    if not icc or img.mode not in ("RGB", "RGBA", "L", "LA", "CMYK"):
        return img
    try:
        src_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        srgb = ImageCms.createProfile("sRGB")
        mode = "RGB" if img.mode in ("RGB", "CMYK") else img.mode
        converted = ImageCms.profileToProfile(
            img, src_profile, srgb, outputMode=mode)
        return converted if converted is not None else img
    except Exception:
        return img


def clean_frame(frame):
    frame = ImageOps.exif_transpose(frame)
    frame = to_srgb(frame)
    # Fresh image from pixels only: no info dict carries over.
    clean = Image.new(frame.mode, frame.size)
    clean.paste(frame)
    if frame.mode == "P" and frame.palette is not None:
        clean.putpalette(frame.getpalette())
        if "transparency" in frame.info:
            clean.info["transparency"] = frame.info["transparency"]
    return clean


def scrub(src_path, out_path):
    with Image.open(src_path) as img:
        fmt = img.format
        if fmt not in SUPPORTED:
            raise SystemExit(f"unsupported image format: {fmt} ({src_path})")
        out_fmt = EXT_FORMAT.get(Path(out_path).suffix.lower(), fmt)
        n_frames = getattr(img, "n_frames", 1)
        durations = []
        frames = []
        if n_frames > 1 and out_fmt in ("GIF", "WEBP", "TIFF"):
            for frame in ImageSequence.Iterator(img):
                durations.append(frame.info.get("duration", img.info.get("duration", 0)))
                frames.append(clean_frame(frame.convert("RGBA") if out_fmt == "WEBP"
                                          else frame.copy()))
            loop = img.info.get("loop", 0)
        else:
            frames = [clean_frame(img.copy())]
            loop = 0
        first, rest = frames[0], frames[1:]
        if out_fmt == "JPEG":
            if first.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", first.size, (255, 255, 255))
                rgba = first.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[-1])
                first = bg
            elif first.mode != "RGB":
                first = first.convert("RGB")
            try:
                first.save(out_path, "JPEG", quality="keep", subsampling="keep")
            except Exception:
                first.save(out_path, "JPEG", quality=95, subsampling=1)
        elif out_fmt == "PNG":
            first.save(out_path, "PNG")
        elif out_fmt == "WEBP":
            if rest:
                first.save(out_path, "WEBP", save_all=True, append_images=rest,
                           duration=durations, loop=loop, lossless=True)
            else:
                first.save(out_path, "WEBP", lossless=True)
        elif out_fmt == "GIF":
            if rest:
                first.save(out_path, "GIF", save_all=True, append_images=rest,
                           duration=durations, loop=loop)
            else:
                first.save(out_path, "GIF")
        elif out_fmt == "TIFF":
            if rest:
                first.save(out_path, "TIFF", save_all=True, append_images=rest)
            else:
                first.save(out_path, "TIFF")
        else:  # BMP
            first.save(out_path, "BMP")
    return fmt, out_fmt


def inspect(path):
    with Image.open(path) as img:
        exif = {}
        try:
            exif = {str(k): str(v)[:120] for k, v in img.getexif().items()}
        except Exception:
            pass
        return {
            "file": str(path), "format": img.format, "size": img.size,
            "mode": img.mode, "frames": getattr(img, "n_frames", 1),
            "info_keys": sorted((img.info or {}).keys()),
            "exif": exif,
            "png_text": getattr(img, "text", {}) or {},
            "needles": metadata_strings(img),
        }


def verify(src_path, out_path):
    problems = []
    with Image.open(src_path) as src:
        needles = metadata_strings(src)
        src_size = ImageOps.exif_transpose(src.copy()).size
    out_bytes = Path(out_path).read_bytes()
    for needle in needles:
        if needle.encode("utf-8", "ignore") in out_bytes:
            problems.append(f"metadata string still present: {needle[:60]!r}")
    with Image.open(out_path) as out:
        out.load()
        if out.size != src_size:
            problems.append(f"size changed: {src_size} -> {out.size}")
        try:
            exif = dict(out.getexif())
        except Exception:
            exif = {}
        if exif:
            problems.append(f"EXIF still present: {list(exif.keys())}")
        for key in META_INFO_KEYS:
            if (out.info or {}).get(key):
                problems.append(f"info[{key}] still present")
        png_text = getattr(out, "text", {}) or {}
        if png_text:
            problems.append(f"PNG text still present: {list(png_text.keys())}")
    return needles, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_inspect = sub.add_parser("inspect")
    p_inspect.add_argument("image")
    p_run = sub.add_parser("run")
    p_run.add_argument("image")
    p_run.add_argument("-o", "--out", required=True)
    p_verify = sub.add_parser("verify")
    p_verify.add_argument("source")
    p_verify.add_argument("output")
    args = parser.parse_args(argv)

    if args.cmd == "inspect":
        print(json.dumps(inspect(args.image), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "verify":
        needles, problems = verify(args.source, args.output)
        print(f"scanned {len(needles)} metadata strings")
        if problems:
            for p in problems:
                print(f"FAIL {p}")
            return 1
        print("OK no source metadata remains")
        return 0
    # run = scrub + verify, fail loudly rather than pass a dirty file on
    fmt, out_fmt = scrub(args.image, args.out)
    needles, problems = verify(args.image, args.out)
    print(f"{args.image} -> {args.out} ({fmt} -> {out_fmt}), "
          f"scanned {len(needles)} metadata strings")
    if problems:
        for p in problems:
            print(f"FAIL {p}")
        return 1
    print("OK metadata scrubbed, verification passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
