#!/usr/bin/env python3
"""上線前檢查：單字是不是真的日語、手機會不會念錯。

用法：python3 -I tools/check_words.py <repo資料夾> [候選檔.json]

對照日語重音字典 kanjium（CC BY-SA 4.0，第一次執行會下載到暫存資料夾），檢查頁面、daily/all.json 和候選檔的每個字：
1. 字典查得到這個讀音。
2. 有重音不同的同音字時（箸／橋、雨／飴），daily/say.json 要寫明念哪個漢字，手機才不會念錯。
3. daily/say.json 的漢字，讀音要真的是那個假名。
字典沒有收、但確定正確的字，在 daily/say.json 寫成跟假名一樣（"ぎょうざ":"ぎょうざ"），代表人工確認過。
中文意思和圖對不對，機器判斷不了，要由 Claude 看印出來的漢字再確認。
結束碼：0＝通過，1＝有錯，2＝沒辦法檢查（不能當作通過）。
"""
import collections, json, os, re, sys, tempfile, urllib.request

URL = "https://raw.githubusercontent.com/mifunetoshiro/kanjium/master/data/source_files/raw/accents.txt"


def load_dict():
    path = os.path.join(tempfile.gettempdir(), "kanjium-accents.txt")
    if not os.path.exists(path):
        data = urllib.request.urlopen(URL, timeout=60).read()
        if len(data) < 1_000_000:
            raise RuntimeError("字典檔不完整")
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    d = collections.defaultdict(dict)
    for line in open(path, encoding="utf-8"):
        word, kana, acc = line.rstrip("\n").split("\t")
        d[kana or word][word] = [int(x) for x in re.findall(r"\d+", acc)]
    return d


def melody(acc, kana):
    """單獨念時聽起來的高低：平板和尾高聽起來一樣，所以算同一種。"""
    n = len(re.sub(r"[ゃゅょぁぃぅぇぉャュョァィゥェォ]", "", kana))
    return 0 if acc >= n and n > 1 else acc


def words(repo, cand):
    html = open(os.path.join(repo, "index.html"), encoding="utf-8").read()
    out = [(k, z, p) for k, z, p in re.findall(r"kana:'([^']+)',\s*zh:'([^']+)',\s*pic:'([^']+)'", html)]
    out += [(k, "", p) for k, p in re.findall(r"\['[ぁ-ん]','([ぁ-ん]+)','([^']+)'\]", html)]
    data = json.load(open(os.path.join(repo, "daily", "all.json"), encoding="utf-8"))["days"]
    if cand:
        data = data + [json.load(open(cand, encoding="utf-8-sig"))]
    for d in data:
        out += [(w["kana"], w["zh"], w["pic"]) for w in d["words"]]
    seen = {}
    for k, z, p in out:
        if k not in seen or (z and not seen[k][0]):
            seen[k] = (z, p)
    return seen


def main():
    if len(sys.argv) not in (2, 3):
        print(__doc__); return 2
    repo, cand = sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else None
    try:
        dic = load_dict()
    except Exception as e:
        print("⚠️ 字典下載不到，沒辦法檢查：", e); return 2
    say = json.load(open(os.path.join(repo, "daily", "say.json"), encoding="utf-8"))
    errs, todo = [], words(repo, cand)
    for kana, (zh, pic) in todo.items():
        entry, picked = dic.get(kana, {}), say.get(kana)
        if picked == kana:
            note = "人工確認過"
        elif picked:
            note = picked
            parts = list(zip(picked.split("を"), kana.split("を")))   # 「本を読む」分開查
            if picked.count("を") != kana.count("を") or any(w not in dic.get(k, {}) for w, k in parts):
                errs.append(f"「{kana}」：say.json 寫「{picked}」，但字典裡這個漢字不是念「{kana}」")
        elif not entry:
            note = "?"
            errs.append(f"「{kana}」（{zh}）：字典查不到這個讀音")
        else:
            note = "／".join(list(entry)[:4])
            tones = [{melody(a, kana) for a in v} for v in entry.values()]
            if any(not x & y for x in tones for y in tones if x and y):
                errs.append(f"「{kana}」（{zh}）：有重音不同的同音字 "
                            + "、".join(f"{w}{a}" for w, a in list(entry.items())[:6]) + "，要在 say.json 寫明念哪一個")
        print(f"  {pic} {kana}＝{zh}　字典：{note}")
    if errs:
        print("❌ 不通過："); [print(" -", e) for e in errs]; return 1
    print(f"✅ {len(todo)} 個字都查得到，讀音沒有疑問"); return 0


if __name__ == "__main__":
    sys.exit(main())
