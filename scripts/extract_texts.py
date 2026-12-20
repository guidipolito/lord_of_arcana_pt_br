import csv
import glob
import os
import struct


def decode_codes(codes):
    out = []
    for c in codes:
        if c == 0xFFFF:
            break
        elif 0x0000 <= c < 0x005F:
            out.append(chr(c + 0x20))
        elif c == 0xFFFE:
            out.append("\n")
        else:
            out.append(f"<{c:04X}>")
    return "".join(out)


def extract_mes_to_csv(mes_dir, out_csv):
    files = sorted(glob.glob(os.path.join(mes_dir, "*.MES")))
    rows = []
    for path in files:
        fname = os.path.basename(path)
        with open(path, "rb") as f:
            data = f.read()
        if len(data) < 12 or data[:4] != b".MES":
            continue
        ver, count = struct.unpack_from("<II", data, 4)
        offsets = struct.unpack_from(f"<{count}I", data, 12)
        for i, off in enumerate(offsets):
            end = offsets[i + 1] if i + 1 < count else len(data)
            if off >= len(data) or end <= off + 10:
                rows.append((fname, i, "", "", ""))
                continue
            chunk = data[off:end]
            entry_id = struct.unpack_from("<H", chunk, 0)[0]
            # 8-byte header, uint16 char_count, then uint16 glyph codes until 0xFFFF
            codes = struct.unpack_from(f"<{(len(chunk) - 10) // 2}H", chunk, 10)
            text = decode_codes(codes)
            rows.append((fname, i, entry_id, text, ""))

    with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["file", "index", "entry_id", "original_en", "pt_br"])
        w.writerows(rows)

    print(f"Extracted {len(rows)} entries from {len(files)} .MES files into {out_csv}")


if __name__ == "__main__":
    extract_mes_to_csv("work/mes_en", "translation_texts.csv")
