import json
import os
import shutil
from collections import defaultdict
from PIL import Image


def swizzle_psp(linear_data, width_bytes, height):
    """Inverse of unswizzle_psp: converts linear bytes into PSP 16x8 tiled layout."""
    out = bytearray(len(linear_data))
    rowblocks = width_bytes // 16
    if rowblocks == 0 or height < 8:
        return linear_data
    for y in range(height):
        for x in range(width_bytes):
            block_x = x // 16
            block_y = y // 8
            block_index = block_x + block_y * rowblocks
            block_addr = block_index * 16 * 8
            src = y * width_bytes + x
            dst = block_addr + (y % 8) * 16 + (x % 16)
            if src < len(linear_data) and dst < len(out):
                out[dst] = linear_data[src]
    return bytes(out)


def encode_image_for_tex(img_path, width, height, bpp):
    """Load a PNG, resize to exact (width, height), quantize to 16 or 256 RGBA colors, and swizzle."""
    num_colors = 16 if bpp == 4 else 256
    with Image.open(img_path) as im:
        rgba = im.convert("RGBA")
        if rgba.size != (width, height):
            rgba = rgba.resize((width, height), Image.Resampling.LANCZOS)

        # Quantize RGBA using FASTOCTREE (supports alpha properly)
        quant = rgba.quantize(colors=num_colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        indices = list(quant.getdata())

        # Build RGBA palette matching exact num_colors
        pal_rgba = quant.getpalette("RGBA")
        pal_bytes = bytearray(num_colors * 4)
        for i in range(num_colors):
            base = i * 4
            if pal_rgba and base + 3 < len(pal_rgba):
                pal_bytes[base : base + 4] = pal_rgba[base : base + 4]
            else:
                pal_bytes[base : base + 4] = b"\x00\x00\x00\x00"

    if bpp == 4:
        linear = bytearray((width * height) // 2)
        for i in range(0, width * height, 2):
            p0 = indices[i] & 0x0F
            p1 = indices[i + 1] & 0x0F if i + 1 < len(indices) else 0
            linear[i // 2] = p0 | (p1 << 4)
        width_bytes = width // 2
    else:
        linear = bytes(idx & 0xFF for idx in indices[: width * height])
        width_bytes = width

    swizzled = swizzle_psp(bytes(linear), width_bytes, height)
    return swizzled, bytes(pal_bytes)


def main():
    manifest_path = "images_manifest.json"
    translated_dir = "images_translated"
    backup_root = "work/original_tex"
    out_root = "work/repacked_tex"

    os.makedirs(out_root, exist_ok=True)

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # Group manifest entries by (original_dir, original_file)
    grouped = defaultdict(list)
    for flat_name, info in manifest.items():
        key = (info["original_dir"], info["original_file"])
        grouped[key].append((flat_name, info))

    # Also copy every original file first as fallback
    copied_orig = 0
    for dirpath, _, filenames in os.walk(backup_root):
        rel = os.path.relpath(dirpath, backup_root)
        for fn in filenames:
            src = os.path.join(dirpath, fn)
            dst = os.path.join(out_root, rel, fn)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            copied_orig += 1

    patched_files = 0
    patched_subimgs = 0
    fallback_subimgs = 0

    for (orig_dir, orig_file), items in sorted(grouped.items()):
        dst_path = os.path.join(out_root, orig_dir, orig_file)
        if not os.path.exists(dst_path):
            continue

        any_translated = any(
            os.path.exists(os.path.join(translated_dir, flat_name))
            for flat_name, _ in items
        )
        if not any_translated:
            fallback_subimgs += len(items)
            continue

        first_fmt = items[0][1]["format"]
        if first_fmt == "PNG":
            flat_name, info = items[0]
            tr_path = os.path.join(translated_dir, flat_name)
            with Image.open(tr_path) as im:
                if im.size != (info["width"], info["height"]):
                    im = im.resize((info["width"], info["height"]), Image.Resampling.LANCZOS)
                im.save(dst_path, format="PNG")
            patched_files += 1
            patched_subimgs += 1
            print(f"[PNG] Patched {orig_dir}/{orig_file}")
            continue

        # Binary patch original .TEX in-place (preserving exact original size)
        with open(dst_path, "rb") as f:
            buf = bytearray(f.read())
        orig_len = len(buf)

        for flat_name, info in items:
            tr_path = os.path.join(translated_dir, flat_name)
            if not os.path.exists(tr_path):
                fallback_subimgs += 1
                continue
            bpp = 4 if info["format"] == "XET_T4" else 8
            w, h = info["width"], info["height"]
            pix_off, pix_size = info["pix_off"], info["pix_size"]
            pal_off, pal_size = info["pal_off"], info["pal_size"]

            if pix_size <= 0 or pal_size <= 0 or pix_size != (w * h * bpp // 8):
                print(f"[SKIP] {flat_name}: size mismatch (pix_size={pix_size}, expected={w*h*bpp//8})")
                fallback_subimgs += 1
                continue

            swizzled, pal_bytes = encode_image_for_tex(tr_path, w, h, bpp)
            buf[pix_off : pix_off + pix_size] = swizzled[:pix_size]
            buf[pal_off : pal_off + pal_size] = pal_bytes[:pal_size]
            patched_subimgs += 1
            print(f"[TEX] Patched {orig_dir}/{orig_file} <- {flat_name} ({w}x{h} {info['format']})")

        assert len(buf) == orig_len, f"Size changed for {dst_path}!"
        with open(dst_path, "wb") as f:
            f.write(buf)
        patched_files += 1

    print(
        f"\nDone! Repacked textures into {out_root}/: "
        f"{copied_orig} originals staged (fallback), "
        f"{patched_files} files patched ({patched_subimgs} sub-images replaced, {fallback_subimgs} fell back to original)."
    )


if __name__ == "__main__":
    main()
