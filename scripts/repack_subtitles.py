import csv
import os
import struct
import unicodedata

PT_BR_SUBS = [
    # MES_M01EN.MES
    "O mundo de Horodyn,",
    "batizado em honra ao heroi que",
    "se tornaria seu primeiro rei...",
    "Em eras passadas, o heroi viajou",
    "ate aqui de uma terra distante.",
    "Portando poderes misticos e vastos,",
    "ele inaugurou uma era de paz",
    "e esclarecimento.",
    "De onde veio esse homem,",
    "e com que proposito?",
    "Tal conhecimento jaz enterrado",
    "nas areias do tempo.",
    "Contudo, agora,",
    "ouve-se sussurros",
    "de que um novo campeao surgira.",
    "Um campeao vindo da mesma terra",
    "do grande rei de outrora...",
    # MES_M02EN.MES
    "No passado distante, quando as sete",
    "Arcana ainda estavam inteiras...",
    "Um heroi solitario dominou seu poder,",
    "para que pudesse subjugar as feras",
    "e seres dos Sete Reinos.",
    "Saiba disto.",
    "As Arcana sao o proprio alicerce",
    "deste mundo;",
    "delas erguem-se os pilares da Grande Ordem.",
    "Assim tem sido desde tempos imemoriais.",
    "Agora apenas voce resta.",
    "Mas isso tambem e a ordem natural das coisas.",
    "Ouca bem minhas palavras, bravo guerreiro,",
    "pois voce herdara minha vontade.",
    "Voce deve partir para aquele mundo.",
    "Voce deve avancar ",
    "e reivindicar as Arcana.",
    "E empunhando seu poder, ",
    "restaurar o equilibrio ao mundo.",
    "Va em frente, bravo guerreiro...",
    "E lute.",
    # MES_M03EN.MES
    "As Arcana sao sete e inteiras novamente.",
    "Ao recuperar o poder das Arcana, ",
    "voce restaurou a Grande Ordem ao mundo.",
    "Meu digno herdeiro. ",
    "A voce, confio a guardia",
    "dos Sete Reinos.",
    "A partir de hoje, voce presidira",
    "este mundo como seu legitimo soberano.",
    "Mas saiba que nada dura para sempre.",
    "A terra se contorce em concordancia.",
    "Esses sao os doces acordes do equilibrio.",
    "Aquele que empunha o poder das Arcana",
    "reina sobre as feras e os seres.",
    "Por sua vez, quem reina sobre as feras",
    "e os seres governa os Sete Reinos. ",
    "Tal e a natureza da Grande Ordem.",
    "Senhor Soberano.",
    "Saiba que sua jornada apenas comecou.",
    "O Caos sempre ameaca engolir o mundo.",
    "Para acalmar a furia dessa fera implacavel,",
    "voce deve avancar e dominar",
    "o poder de todas as Arcana.",
    "Voce deve avancar...",
    "E lute.",
    "Ah, que tedio. Todos foram para casa,",
    "e isso significa tédio para nos!",
    "E voce, hein? Por que nao esta",
    "voltando para casa como os outros?",
    "Qual e o sentido? ",
    "Eu teria que voltar correndo",
    "na proxima guerra nos Sete Reinos. ",
    "Alem disso, este lugar virou como",
    "um segundo lar para nos, Veddels.",
    "Dificil acreditar que um ano ja passou...",
    "e o inferno se soltou todo de novo.",
    "Pois e. Mesmo aqui, quase nao se voa",
    "sem esbarrar numa fera feroz.",
    "Ja passou da hora do Soberano sair",
    "e mostrar quem e que manda.",
    "Com certeza. ",
    "Horodyn ja estava precisando de uma-- ",
    "Hã!? ",
    "Esse e o nosso incansavel Soberano!",
]


def to_ascii(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def main():
    csv_path = "subtitles_translation.csv"
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(PT_BR_SUBS), f"{len(rows)} != {len(PT_BR_SUBS)}"
    for r, tr in zip(rows, PT_BR_SUBS):
        r["pt_br"] = tr

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["file", "entry_index", "start_word", "end_word", "original_en", "pt_br"])
        w.writeheader()
        w.writerows(rows)

    os.makedirs("work/repacked_subs", exist_ok=True)
    by_file = {}
    for r in rows:
        by_file.setdefault(r["file"], []).append(r)

    for fn, freps in sorted(by_file.items()):
        orig_path = os.path.join("work/mes_subs", fn)
        with open(orig_path, "rb") as f:
            data = f.read()
        magic, ver, count = struct.unpack_from("<4sII", data, 0)
        offs = struct.unpack_from(f"<{count}I", data, 12)
        assert count == 1
        words = list(struct.unpack_from(f"<{(len(data) - offs[0]) // 2}H", data, offs[0]))

        # Replace segments from end to start so word indices never shift
        freps_sorted = sorted(freps, key=lambda r: int(r["start_word"]), reverse=True)
        for r in freps_sorted:
            sw, ew = int(r["start_word"]), int(r["end_word"])
            txt = to_ascii(r["pt_br"])
            codes = [ord(ch) - 0x20 if 0x20 <= ord(ch) < 0x7F else 0 for ch in txt]
            replacement = [len(codes) + 1] + codes
            words[sw:ew] = replacement

        out_bytes = bytearray(data[: 12 + count * 4])
        for w in words:
            out_bytes.extend(struct.pack("<H", w))
        out_path = os.path.join("work/repacked_subs", fn)
        with open(out_path, "wb") as f:
            f.write(out_bytes)
        print(f"[SUB] Repacked {fn}: {len(freps)} lines ({len(data)} -> {len(out_bytes)} bytes)")


if __name__ == "__main__":
    main()
