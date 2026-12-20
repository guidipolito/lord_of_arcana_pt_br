import glob
import json
import math
import os
import shutil
import struct
from PIL import Image


def choose_dims(num_pixels):
    """Choose a clean power-of-two (or rectangular) PSP texture dimension for num_pixels."""
    if num_pixels <= 0:
        return 1, 1
    # Common PSP texture widths (preferring wider than tall for UI/text banners)
    preferred = [
        (512, 256), (512, 128), (512, 64), (512, 32),
        (256, 256), (256, 128), (256, 64), (256, 32), (256, 16),
        (128, 128), (128, 64), (128, 32), (128, 16),
        (64, 64), (64, 32), (64, 16),
        (32, 32), (32, 16), (16, 16),
    ]
    for w, h in preferred:
        if w * h == num_pixels:
            return w, h
    w = int(math.isqrt(num_pixels))
    while w > 1 and num_pixels % w != 0:
        w -= 1
    h = num_pixels // w
    if w < h:
        w, h = h, w
    return w, h


def decode_rgba_palette(pal_bytes, num_colors):
    colors = []
    for i in range(num_colors):
        if i * 4 + 4 <= len(pal_bytes):
            r, g, b, a = pal_bytes[i * 4 : i * 4 + 4]
            colors.append((r, g, b, a))
        else:
            colors.append((0, 0, 0, 0))
    return colors


def decode_tex_to_pngs(tex_path, rel_dir, fname, out_dir, backup_dir, manifest):
    with open(tex_path, "rb") as f:
        data = f.read()

    if len(data) < 0x30 or data[:4] != b"XET.":
        return 0

    magic, ver, ntex, npal, unk, td_off, pd_off, nm_off = struct.unpack_from(
        "<4sIHHIIII", data, 0
    )

    backup_path = os.path.join(backup_dir, rel_dir, fname)
    os.makedirs(os.path.dirname(backup_path), exist_ok=True)
    shutil.copy2(tex_path, backup_path)

    # Parse palette descriptors (0x10 bytes each)
    pals = []
    for p in range(npal):
        p_off = pd_off + p * 0x10
        pal_fmt = data[p_off]
        pal_data_off = struct.unpack_from("<I", data, p_off + 4)[0]
        pals.append((pal_fmt, pal_data_off))

    # Parse texture descriptors (0x30 bytes each)
    tex_descs = []
    for t in range(ntex):
        t_off = td_off + t * 0x30
        psm = data[t_off]
        td_end = struct.unpack_from("<I", data, t_off + 12)[0]
        tname = data[nm_off + t * 16 : nm_off + (t + 1) * 16].split(b"\x00", 1)[0].decode("ascii", "replace")
        tex_descs.append((psm, td_end, tname))

    # Compute pixel/palette slices sequentially
    base_name = os.path.splitext(fname)[0]
    count = 0
    cur_off = 0x30
    for t in range(ntex):
        psm, td_end, tname = tex_descs[t]
        pal_fmt, pal_data_off = pals[t] if t < len(pals) else (3, td_end)
        pix_off = cur_off
        if psm == 4:
            bpp = 4
            num_colors = 16
            pal_size = 0x40
            fmt_name = "XET_T4"
        elif psm == 5:
            bpp = 8
            num_colors = 256
            pal_size = 0x400
            fmt_name = "XET_T8"
        else:
            bpp = 8
            num_colors = 256
            pal_size = max(0, td_end - pal_data_off)
            fmt_name = f"XET_PSM{psm}"

        if pal_data_off >= pix_off and pal_data_off <= len(data):
            pix_size = pal_data_off - pix_off
            pal_off = pal_data_off
        else:
            pix_size = max(0, td_end - pix_off - pal_size)
            pal_off = pix_off + pix_size

        pix_bytes = data[pix_off : pix_off + pix_size]
        pal_bytes = data[pal_off : pal_off + pal_size]

        if bpp == 4:
            indices = []
            for byte in pix_bytes:
                indices.append(byte & 0x0F)
                indices.append((byte >> 4) & 0x0F)
        else:
            indices = list(pix_bytes)

        w, h = choose_dims(len(indices))
        palette = decode_rgba_palette(pal_bytes, num_colors)
        img = Image.new("RGBA", (w, h))
        pixels = []
        for idx in indices[: w * h]:
            if idx < len(palette):
                pixels.append(palette[idx])
            else:
                pixels.append((0, 0, 0, 0))
        img.putdata(pixels)

        if ntex == 1:
            flat_name = f"{rel_dir}__{base_name}.png"
        else:
            safe_tname = tname if tname else f"sub{t}"
            flat_name = f"{rel_dir}__{base_name}__{t}_{safe_tname}.png"

        out_path = os.path.join(out_dir, flat_name)
        img.save(out_path)

        manifest[flat_name] = {
            "original_dir": rel_dir,
            "original_file": fname,
            "original_size": len(data),
            "format": fmt_name,
            "psm": psm,
            "tex_index": t,
            "tex_count": ntex,
            "tex_name": tname,
            "width": w,
            "height": h,
            "pix_off": pix_off,
            "pix_size": pix_size,
            "pal_off": pal_off,
            "pal_size": pal_size,
            "backup_path": backup_path.replace("\\", "/"),
        }
        cur_off = td_end + 0x10 if td_end + 0x10 <= td_off else td_end
        count += 1

    return count


def main():
    src_root = "images_to_translate"
    backup_dir = "work/original_tex"
    os.makedirs(backup_dir, exist_ok=True)
    os.makedirs("images_translated", exist_ok=True)

    manifest = {}
    converted = 0
    copied_png = 0

    subdirs = sorted(
        d for d in os.listdir(src_root) if os.path.isdir(os.path.join(src_root, d))
    )

    for rel_dir in subdirs:
        full_dir = os.path.join(src_root, rel_dir)
        for fname in sorted(os.listdir(full_dir)):
            fpath = os.path.join(full_dir, fname)
            if not os.path.isfile(fpath):
                continue
            upper = fname.upper()
            if upper.endswith(".TEX"):
                converted += decode_tex_to_pngs(
                    fpath, rel_dir, fname, src_root, backup_dir, manifest
                )
            elif upper.endswith(".PNG"):
                flat_name = f"{rel_dir}__{fname}"
                backup_path = os.path.join(backup_dir, rel_dir, fname)
                os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                shutil.copy2(fpath, backup_path)
                out_path = os.path.join(src_root, flat_name)
                shutil.copy2(fpath, out_path)
                with Image.open(out_path) as im:
                    w, h = im.size
                manifest[flat_name] = {
                    "original_dir": rel_dir,
                    "original_file": fname,
                    "original_size": os.path.getsize(fpath),
                    "format": "PNG",
                    "width": w,
                    "height": h,
                    "backup_path": backup_path.replace("\\", "/"),
                }
                copied_png += 1

    # Remove nested subdirectories so images_to_translate is a single flat folder
    for rel_dir in subdirs:
        shutil.rmtree(os.path.join(src_root, rel_dir))

    manifest_path = "images_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    print(
        f"Done! Converted {converted} TEX sub-images to PNG, copied {copied_png} PNGs into {src_root}/."
    )
    print(f"Manifest saved to {manifest_path} ({len(manifest)} entries).")


if __name__ == "__main__":
    main()
