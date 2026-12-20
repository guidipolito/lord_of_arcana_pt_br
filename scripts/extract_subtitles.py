import csv
import glob
import os
import struct


def is_text_code(c):
    return 0x0000 <= c < 0x005F


def extract_segments_from_mes(path):
    """Extract (entry_idx, start_word, end_word, text) for every printable ASCII text run in a .MES file."""
    with open(path, "rb") as f:
        data = f.read()
    magic, ver, count = struct.unpack_from("<4sII", data, 0)
    offsets = struct.unpack_from(f"<{count}I", data, 12)
    segments = []
    for ei in range(count):
        o = offsets[ei]
        e = offsets[ei + 1] if ei + 1 < count else len(data)
        codes = struct.unpack_from(f"<{(e - o) // 2}H", data, o)
        # Scan for [len_word][len_word-1 printable codes] preceded by timestamp or 0xFFFE
        i = 0
        while i < len(codes):
            # Detect subtitle/dialogue line: preceded by 0xFFFE or after 0xEFF6 + 8 words
            if codes[i] == 0xEFF6 and i + 9 < len(codes):
                j = i + 9  # points to first line's len_word
                while j < len(codes):
                    ln = codes[j]
                    if 2 <= ln <= 120 and j + ln <= len(codes):
                        line_codes = codes[j + 1 : j + ln]
                        if all(is_text_code(c) for c in line_codes):
                            txt = "".join(chr(c + 0x20) for c in line_codes)
                            if any(ch.isalpha() for ch in txt):
                                segments.append((ei, j, j + ln, txt))
                            j += ln
                            if j < len(codes) and codes[j] == 0xFFFE:
                                j += 1
                                continue
                    break
                i = j
            else:
                i += 1
    return segments


def main():
    files = sorted(glob.glob("work/mes_subs/*.MES"))
    rows = []
    for p in files:
        fn = os.path.basename(p)
        segs = extract_segments_from_mes(p)
        print(f"  {fn}: {len(segs)} subtitle lines")
        for ei, sw, ew, txt in segs:
            rows.append((fn, ei, sw, ew, txt, ""))

    out_csv = "subtitles_translation.csv"
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["file", "entry_index", "start_word", "end_word", "original_en", "pt_br"])
        w.writerows(rows)
    print(f"Extracted {len(rows)} subtitle lines into {out_csv}")


if __name__ == "__main__":
    main()
