import csv
import os
import re
import struct
import subprocess
import unicodedata
import zlib
from collections import defaultdict

TAG_RE = re.compile(r"<([0-9A-Fa-f]{4})>")


def normalize_for_font(text):
    """Map PT-BR accented chars to closest ASCII so they render cleanly in standard 0x20-0x7E glyph range."""
    out = []
    pos = 0
    for m in TAG_RE.finditer(text):
        seg = text[pos : m.start()]
        seg = unicodedata.normalize("NFKD", seg).encode("ascii", "ignore").decode("ascii")
        out.append(seg)
        out.append(m.group(0))
        pos = m.end()
    seg = text[pos:]
    seg = unicodedata.normalize("NFKD", seg).encode("ascii", "ignore").decode("ascii")
    out.append(seg)
    return "".join(out)


def encode_line(line):
    codes = []
    pos = 0
    for m in TAG_RE.finditer(line):
        for ch in line[pos : m.start()]:
            v = ord(ch) - 0x20
            codes.append(v if 0x00 <= v < 0x5F else 0)
        codes.append(int(m.group(1), 16))
        pos = m.end()
    for ch in line[pos:]:
        v = ord(ch) - 0x20
        codes.append(v if 0x00 <= v < 0x5F else 0)
    return codes


def encode_mes_string(text):
    text = normalize_for_font(text)
    lines = text.split("\n")
    all_codes = []
    for li, line in enumerate(lines):
        lc = encode_line(line)
        if li == 0:
            first_len = len(lc) + 1
        else:
            all_codes.append(0xFFFE)
            all_codes.append(len(lc) + 1)
        all_codes.extend(lc)
    all_codes.append(0xFFFF)
    return first_len, all_codes


def repack_mes_files(csv_path, orig_mes_dir, out_mes_dir):
    os.makedirs(out_mes_dir, exist_ok=True)
    by_file = defaultdict(dict)
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            txt = row["pt_br"] if row["pt_br"].strip() else row["original_en"]
            by_file[row["file"]][int(row["index"])] = txt

    for fname, entries in sorted(by_file.items()):
        orig_path = os.path.join(orig_mes_dir, fname)
        if not os.path.exists(orig_path):
            continue
        with open(orig_path, "rb") as f:
            data = f.read()
        magic, ver, count = struct.unpack_from("<4sII", data, 0)
        offsets = struct.unpack_from(f"<{count}I", data, 12)

        header = bytearray(struct.pack("<4sII", magic, ver, count))
        new_offsets = []
        body = bytearray()
        base_off = 12 + count * 4

        for i in range(count):
            off = offsets[i]
            hdr8 = data[off : off + 8] if off + 8 <= len(data) else b"\x00" * 8
            text = entries.get(i, "")
            first_len, codes = encode_mes_string(text)
            new_offsets.append(base_off + len(body))
            body.extend(hdr8)
            body.extend(struct.pack("<H", first_len))
            body.extend(struct.pack(f"<{len(codes)}H", *codes))

        for no in new_offsets:
            header.extend(struct.pack("<I", no))
        out_path = os.path.join(out_mes_dir, fname)
        with open(out_path, "wb") as f:
            f.write(header)
            f.write(body)
        print(f"[MES] Repacked {fname}: {count} entries ({len(header) + len(body)} bytes)")


def rebuild_rzl_rzp(orig_rzl_path, orig_rzp_path, repacked_mes_dir, repacked_tex_root, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(orig_rzl_path, "rb") as f:
        rzl = bytearray(f.read())

    ver, count, unk, table_off, dir_off, end_off = struct.unpack_from("<HHIIII", rzl, 4)
    offsets = struct.unpack_from(f"<{count}I", rzl, table_off)

    out_rzp_path = os.path.join(out_dir, "REG_E.RZP")
    out_rzl_path = os.path.join(out_dir, "REG_E.RZL")

    # Map dir_name -> {filename: replacement_path}
    replacements = {}
    if os.path.isdir(repacked_mes_dir):
        replacements["MES_COMMONEN"] = {
            fn: os.path.join(repacked_mes_dir, fn)
            for fn in os.listdir(repacked_mes_dir)
            if fn.upper().endswith(".MES")
        }
    for dname in ("TITLE", "TITLEEN", "MNU_COMMON", "MNU_COMMONEN"):
        dp = os.path.join(repacked_tex_root, dname)
        if os.path.isdir(dp):
            replacements[dname] = {
                fn: os.path.join(dp, fn)
                for fn in os.listdir(dp)
                if os.path.isfile(os.path.join(dp, fn))
            }

    # Build list of (dir_table_idx, entry_off, rzp_off, comp_size, uncomp_size, dname, files)
    entries = []
    for i, off in enumerate(offsets):
        nfiles, rzp_off, comp_size, uncomp_size = struct.unpack_from("<IIII", rzl, off)
        pos = off + 16
        dname_len = rzl[pos]
        dname = rzl[pos + 1 : pos + dname_len].rstrip(b"\x00").decode("ascii", "replace")
        pos += dname_len
        files = []
        for j in range(nfiles - 1):
            fsize_pos = pos
            fsize, fid = struct.unpack_from("<IH", rzl, pos)
            pos += 6
            fname_len = rzl[pos]
            fname = rzl[pos + 1 : pos + fname_len].rstrip(b"\x00").decode("ascii", "replace")
            pos += fname_len
            files.append((fsize_pos, fsize, fid, fname))
        entries.append((i, off, rzp_off, comp_size, uncomp_size, dname, files))

    # Process in original rzp_off order to keep REG_E.RZP layout clean and sequential
    entries.sort(key=lambda e: (e[2], e[0]))

    def align_2048(n):
        return (n + 0x7FF) & ~0x7FF

    new_rzp_pos = 0
    replaced_dirs = 0
    with open(orig_rzp_path, "rb") as fin, open(out_rzp_path, "wb") as fout:
        for i, off, rzp_off, comp_size, uncomp_size, dname, files in entries:
            if dname in replacements:
                fin.seek(rzp_off)
                raw = bytearray(zlib.decompress(fin.read(comp_size)))
                cur = 0
                new_raw = bytearray()
                dir_map = replacements[dname]
                changed = False
                for fsize_pos, fsize, fid, fname in files:
                    orig_chunk = raw[cur : cur + fsize]
                    cur += fsize
                    if fname in dir_map:
                        with open(dir_map[fname], "rb") as rf:
                            rep_data = rf.read()
                        new_raw.extend(rep_data)
                        struct.pack_into("<I", rzl, fsize_pos, len(rep_data))
                        changed = True
                    else:
                        new_raw.extend(orig_chunk)
                # Keep any trailing bytes after the listed files verbatim
                if cur < len(raw):
                    new_raw.extend(raw[cur:])
                if changed:
                    comp = zlib.compress(bytes(new_raw), level=6)
                    new_uncomp = len(new_raw)
                    new_comp_aligned = align_2048(len(comp))
                    padded = comp + b"\x00" * (new_comp_aligned - len(comp))
                    struct.pack_into("<III", rzl, off + 4, new_rzp_pos, new_comp_aligned, new_uncomp)
                    fout.write(padded)
                    new_rzp_pos += len(padded)
                    replaced_dirs += 1
                    print(f"[RZP] Updated {dname}: {uncomp_size} -> {new_uncomp} bytes (comp {new_comp_aligned})")
                    continue

            # Unchanged directory: copy compressed block verbatim
            fin.seek(rzp_off)
            blk = fin.read(comp_size)
            struct.pack_into("<I", rzl, off + 4, new_rzp_pos)
            fout.write(blk)
            new_rzp_pos += len(blk)

    with open(out_rzl_path, "wb") as f:
        f.write(rzl)
    print(f"[RZP/RZL] Wrote {out_rzl_path} and {out_rzp_path} ({new_rzp_pos} bytes, {replaced_dirs} dirs updated)")


def rebuild_iso(orig_iso, out_iso, rzl_path, rzp_path):
    if os.path.exists(out_iso):
        os.remove(out_iso)
    cmd = [
        "xorriso",
        "-indev", orig_iso,
        "-outdev", out_iso,
        "-boot_image", "any", "discard",
        "-volid", "PSP_GAME",
        "-map", rzl_path, "/PSP_GAME/USRDIR/UPDATA/REG_E.RZL",
        "-map", rzp_path, "/PSP_GAME/USRDIR/UPDATA/REG_E.RZP",
    ]
    print("[ISO] Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print(f"[ISO] Created {out_iso} ({os.path.getsize(out_iso)} bytes)")


def main():
    repack_mes_files("translation_texts.csv", "work/mes_en", "work/repacked_mes")
    rebuild_rzl_rzp(
        "work/iso_extract/PSP_GAME/USRDIR/UPDATA/REG_E.RZL",
        "work/iso_extract/PSP_GAME/USRDIR/UPDATA/REG_E.RZP",
        "work/repacked_mes",
        "work/repacked_tex",
        "work/rebuilt_iso_files",
    )
    rebuild_iso(
        "Lord of Arcana (Europe) (En,Fr,De,Es).iso",
        "Lord of Arcana (PT-BR).iso",
        "work/rebuilt_iso_files/REG_E.RZL",
        "work/rebuilt_iso_files/REG_E.RZP",
    )


if __name__ == "__main__":
    main()
