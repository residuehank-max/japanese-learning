#!/usr/bin/env python3
"""每日日語新詞：自動安全檢查＋上架準備。

用法：python3 -I tools/check_daily.py <候選檔.json> <repo資料夾> [--apply]

只檢查「格式與安全」（機器能判斷的部分）。內容是否正確、適不適合入門，
由 Claude 另外看過再決定。--apply 時，通過才會寫入 daily/<日期>.json 與 daily/all.json，
其他檔案（例如 index.html）一律不碰。
結束碼：0＝通過，1＝不通過（原因印在畫面上）。
"""
import json, os, re, sys, unicodedata

MAX_BYTES = 8000
MIN_WORDS, MAX_WORDS = 5, 10
RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_ID = re.compile(r"^[a-z]{1,16}$")
RE_KANA = re.compile(r"^[ぁ-ゖァ-ヺー]{1,8}$")
RE_ZH = re.compile(r"^[一-鿿、（）]{1,10}$")
RE_THEME = re.compile(r"^[一-鿿ぁ-ゖァ-ヺー、・]{1,10}$")
TOP_KEYS = {"date", "theme", "words"}
WORD_KEYS = {"id", "kana", "zh", "pic"}


def emoji_ok(p):
    if not isinstance(p, str) or not (1 <= len(p) <= 8):
        return False
    for ch in p:
        cp = ord(ch)
        if cp in (0x200D, 0xFE0F, 0x20E3, 0xA9, 0xAE):
            continue
        cat = unicodedata.category(ch)
        if cat != "So" and not (0x1F3FB <= cp <= 0x1F3FF):  # So = 符號（emoji）；膚色修飾也允許
            return False
    return True


def existing_words(repo):
    ids, kanas = set(), set()
    html = open(os.path.join(repo, "index.html"), encoding="utf-8").read()
    ids |= set(re.findall(r"\bid:'([a-z]+)'", html))
    kanas |= set(re.findall(r"\bkana:'([^']+)'", html))
    allp = os.path.join(repo, "daily", "all.json")
    days = []
    if os.path.exists(allp):
        days = json.load(open(allp, encoding="utf-8"))["days"]
        for d in days:
            for w in d["words"]:
                ids.add(w["id"]); kanas.add(w["kana"])
    return ids, kanas, days


def check(cand_path, repo, expect_date=None):
    errs = []
    raw = open(cand_path, "rb").read()
    if len(raw) > MAX_BYTES:
        return [f"檔案太大（{len(raw)} bytes，上限 {MAX_BYTES}）"], None
    try:
        txt = raw.decode("utf-8-sig")
        data = json.loads(txt)
    except Exception as e:
        return [f"不是正確的 JSON：{e}"], None
    if not isinstance(data, dict) or set(data) != TOP_KEYS:
        return [f"最外層只能有 {sorted(TOP_KEYS)} 三個欄位"], None
    date, theme, words = data["date"], data["theme"], data["words"]
    if not (isinstance(date, str) and RE_DATE.match(date)):
        errs.append("date 格式要是 YYYY-MM-DD")
    elif expect_date and date != expect_date:
        errs.append(f"date 是 {date}，但檔名是 {expect_date}")
    if not (isinstance(theme, str) and RE_THEME.match(theme)):
        errs.append("theme 只能是 1–10 個中文／假名")
    if not isinstance(words, list) or not (MIN_WORDS <= len(words) <= MAX_WORDS):
        errs.append(f"words 要有 {MIN_WORDS}–{MAX_WORDS} 個")
        return errs, None
    ids, kanas, days = existing_words(repo)
    if any(d["date"] == date for d in days):
        errs.append(f"{date} 已經上架過了")
    seen_id, seen_kana = set(), set()
    for i, w in enumerate(words, 1):
        tag = f"第{i}個字"
        if not isinstance(w, dict) or set(w) != WORD_KEYS:
            errs.append(f"{tag}：只能有 id、kana、zh、pic 四個欄位"); continue
        if not (isinstance(w["id"], str) and RE_ID.match(w["id"])):
            errs.append(f"{tag}：id 只能是小寫英文字母（羅馬拼音）")
        elif w["id"] in ids or w["id"] in seen_id:
            errs.append(f"{tag}：id「{w['id']}」跟已有的字重複")
        if not (isinstance(w["kana"], str) and RE_KANA.match(w["kana"])):
            errs.append(f"{tag}：kana 只能是 1–8 個平假名／片假名")
        elif w["kana"] in kanas or w["kana"] in seen_kana:
            errs.append(f"{tag}：「{w['kana']}」已經學過了")
        if not (isinstance(w["zh"], str) and RE_ZH.match(w["zh"])):
            errs.append(f"{tag}：zh 只能是 1–10 個中文字")
        if not emoji_ok(w["pic"]):
            errs.append(f"{tag}：pic 只能是 1 個 emoji 圖")
        if isinstance(w.get("id"), str): seen_id.add(w["id"])
        if isinstance(w.get("kana"), str): seen_kana.add(w["kana"])
    return errs, (data, days)


def apply(repo, data, days):
    d = os.path.join(repo, "daily")
    os.makedirs(d, exist_ok=True)
    clean = {"date": data["date"], "theme": data["theme"],
             "words": [{k: w[k] for k in ("id", "kana", "zh", "pic")} for w in data["words"]]}
    with open(os.path.join(d, data["date"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=1)
    days = sorted(days + [clean], key=lambda x: x["date"])
    with open(os.path.join(d, "all.json"), "w", encoding="utf-8") as f:
        json.dump({"days": days}, f, ensure_ascii=False, indent=1)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(a) != 2:
        print(__doc__); sys.exit(2)
    cand, repo = a
    base = os.path.basename(cand)
    m = re.match(r"^(\d{4}-\d{2}-\d{2})\.json$", base)
    errs, ok = check(cand, repo, m.group(1) if m else None)
    if not m:
        errs.insert(0, "檔名要是 YYYY-MM-DD.json")
    if errs:
        print("❌ 不通過："); [print(" -", e) for e in errs]; sys.exit(1)
    data, days = ok
    print(f"✅ 格式與安全檢查通過：{data['date']}「{data['theme']}」{len(data['words'])} 個字")
    for w in data["words"]:
        print(f"   {w['pic']} {w['kana']}（{w['id']}）＝{w['zh']}")
    if "--apply" in sys.argv:
        apply(repo, data, days); print("已寫入 daily/" + data["date"] + ".json 與 daily/all.json")


if __name__ == "__main__":
    main()
