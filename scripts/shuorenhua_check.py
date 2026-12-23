#!/usr/bin/env python3
"""shuorenhua_check.py — Zero-dependency human-voice, HKRR, and custom-style checker.

Subcommands:
  style    Extract a quantitative voice profile from user-uploaded favorite samples (.md/.txt).
  check    Lint a single draft for hard safety rules, structural AI slop, HKRR cues, breath length,
           and (optionally) deviation from the user's favorite style samples.
  compare  Compare OLD vs NEW drafts and print measurable deltas.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HARD_WORDS_ALL = ["梯子", "VPN", "vpn", "科学上网", "海外卡", "虚拟卡", "绑卡", "白嫖"]
HARD_WORDS_XHS = [
    "微信", "加V", "加v", "VX", "vx", "微信号", "公众号", "私下转账", "咸鱼", "闲鱼",
    "飞书链接", "网盘链接", "扣1私发", "私信我领", "推特", "Telegram", "Discord",
    "github.com", "http://", "https://", "日入", "月入", "搞钱", "割韭菜",
]

STRUCTURAL_PATTERNS = [
    ("破折号", r"——", "删掉破折号，改用逗号或拆两句"),
    ("播音腔虚词", r"(?:总而言之|综上所述|不仅如此|值得注意的是|不可否认|让我们一起来看看|不容错过|赋能|全方位|颠覆性|史诗级|断崖式)", "换成具体发生了什么"),
    ("翻案腔(不是…而是)", r"(?:不是|并非|不在于|与其说)[^，。！？\n]{1,20}[，]?(?:而是|而在于|不如说)", "直接正面说结论"),
    ("冒号起手式", r"(?:一句话(?:总结|说|概括)|简单说|说白了|总结|小结|结论|核心(?:是|在于|观点)?|关键(?:是|在于)?|重点(?:是)?|本质(?:是|上)?|换句话说|也就是说)[：:]", "删掉提示前缀，直接接话"),
    ("前置话题壳", r"(?:对于[^，。\n]{2,15}来说|对[^，。\n]{2,15}而言|就[^，。\n]{2,15}而言|在[^，。\n]{2,12}方面)", "把对象放主语位置"),
    ("公文句首词", r"(?:^|\n)\s*(?:然而|因此|此外|与此同时|换言之)[，、]", "换成「不过」「其实」或直接删"),
    ("拟人化比喻", r"(?:像|如同|好比|犹如|相当于)[^，。！？\n]{0,6}一[位名个][^，。！？\n]{0,12}(?:导师|秘书|助手|顾问|管家|审查员|实习生|军师|教练|伙伴|专家|灯塔)", "改成它实际干了啥"),
    ("顿号三连", r"[^，。！？；：、\n]{1,14}、[^，。！？；：、\n]{1,14}、[^，。！？；：、\n]{1,14}", "太像公文罗列，合并或改口语"),
    ("客服式反问结尾", r"(?:你觉得是.*还是|你怎么看\s*[？?]$)", "讲完就停，别强行反问"),
]

COLON_LIST_RE = re.compile(r"^\s*(?:[-*•]|\d+[.、\)])\s*[^：:\n]{1,12}[：:]")
CLAUSE_SPLIT_RE = re.compile(r"[，。！？；;\n]+")
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")

HKRR_HEURISTICS = {
    "H": (r"(?:😂|🤣|哈哈|看笑了|翻车|爽|离谱|扎心|蠢|尬|吐槽)", "快乐/自嘲/爽感线索"),
    "K": (r"(?:\d+[%万亿千百]|\d+\s*(?:B|KB|MB|GB|行|处|个|秒|分钟|字|倍)|\d+/\d+|->|→)", "真数据/增量线索"),
    "R1": (r"(?:以前我|我自己|前两天|昨天|你平时|是不是也|太真实|踩过|受不了|崩溃|干巴巴|没劲|磕磕绊绊)", "具体共鸣/体感线索"),
    "R2": (r"(?:^.{0,60}(?:结果|直到|反手|其实|却|偏偏|突然|再读一遍|一开口))", "开头落差/节奏钩子线索"),
}


def compute_style_metrics(texts: list[str]) -> dict:
    """Compute reusable quantitative voice metrics from 1 or more text samples."""
    paras: list[str] = []
    clause_lens: list[int] = []
    no_period_paras = 0
    emoji_count = 0
    question_count = 0
    total_chars = 0

    for raw in texts:
        cleaned = raw.strip()
        if not cleaned:
            continue
        total_chars += len(re.sub(r"\s+", "", cleaned))
        emoji_count += len(EMOJI_RE.findall(cleaned))
        question_count += cleaned.count("？") + cleaned.count("?")
        for p in re.split(r"\n\s*\n", cleaned):
            ps = p.strip()
            if not ps:
                continue
            paras.append(ps)
            last_ch = ps[-1]
            if last_ch not in "。！？!?.…":
                no_period_paras += 1
            for cl in CLAUSE_SPLIT_RE.split(ps):
                cjk = len(re.findall(r"[\u4e00-\u9fff]", cl))
                if cjk >= 2:
                    clause_lens.append(cjk)

    para_lens = [len(re.sub(r"\s+", "", p)) for p in paras]
    avg_para = round(sum(para_lens) / len(para_lens), 1) if para_lens else 0.0
    avg_clause = round(sum(clause_lens) / len(clause_lens), 1) if clause_lens else 0.0
    short_ratio = round(sum(1 for x in clause_lens if x <= 10) / len(clause_lens) * 100, 1) if clause_lens else 0.0
    no_period_pct = round(no_period_paras / len(paras) * 100, 1) if paras else 0.0
    emoji_per_1k = round(emoji_count / max(total_chars, 1) * 1000, 1)
    q_per_1k = round(question_count / max(total_chars, 1) * 1000, 1)

    return {
        "samples_count": len([t for t in texts if t.strip()]),
        "total_chars": total_chars,
        "paragraphs": len(paras),
        "avg_para_chars": avg_para,
        "avg_clause_chars": avg_clause,
        "short_clause_pct": short_ratio,
        "no_period_para_pct": no_period_pct,
        "emoji_per_1k": emoji_per_1k,
        "question_per_1k": q_per_1k,
    }


def load_sample_texts(samples_dir: str | None) -> list[str]:
    if not samples_dir:
        return []
    p = Path(samples_dir).expanduser()
    if not p.exists():
        return []
    files = [p] if p.is_file() else sorted(
        f for f in p.iterdir()
        if f.is_file() and f.suffix.lower() in {".md", ".txt"} and f.name.lower() != "readme.md"
    )
    return [f.read_text(encoding="utf-8", errors="replace") for f in files]


def compare_to_profile(draft_metrics: dict, profile: dict) -> list[str]:
    notes: list[str] = []
    if profile["avg_clause_chars"] > 0:
        diff_c = round(draft_metrics["avg_clause_chars"] - profile["avg_clause_chars"], 1)
        if abs(diff_c) >= 4.0:
            direction = "偏长" if diff_c > 0 else "偏短"
            tip = "适当拆短或加逗号" if diff_c > 0 else "可以把几句碎话合并成顺嘴长句"
            notes.append(
                f"分句均长 {draft_metrics['avg_clause_chars']} 字，比范文（{profile['avg_clause_chars']} 字）{direction} {abs(diff_c)} 字 -> {tip}"
            )
    if profile["avg_para_chars"] > 0:
        diff_p = round(draft_metrics["avg_para_chars"] - profile["avg_para_chars"], 1)
        if abs(diff_p) >= 35.0:
            direction = "偏厚" if diff_p > 0 else "偏碎"
            notes.append(
                f"段落均长 {draft_metrics['avg_para_chars']} 字，比范文（{profile['avg_para_chars']} 字）{direction}"
            )
    diff_np = round(draft_metrics["no_period_para_pct"] - profile["no_period_para_pct"], 1)
    if profile["no_period_para_pct"] >= 35 and draft_metrics["no_period_para_pct"] < 15:
        notes.append(
            f"范文 {profile['no_period_para_pct']}% 段落结尾省掉了句号（更像微信聊天），你这篇只有 {draft_metrics['no_period_para_pct']}%"
        )
    elif profile["no_period_para_pct"] <= 15 and draft_metrics["no_period_para_pct"] >= 50:
        notes.append(
            f"范文偏完整标点（仅 {profile['no_period_para_pct']}% 省句号），你这篇省了 {draft_metrics['no_period_para_pct']}%"
        )
    return notes


def check_hkrr(text: str) -> dict:
    hits: dict[str, bool] = {}
    first_screen = text.strip()[:220]
    for k, (rx, _) in HKRR_HEURISTICS.items():
        hay = first_screen if k == "R2" else text
        hits[k] = bool(re.search(rx, hay, re.S))
    score = sum(1 for v in hits.values() if v)
    return {"hits": hits, "score": score}


def analyze(text: str, platform: str, style_profile: dict | None = None) -> dict:
    lines = text.splitlines()
    hard_hits: list[dict] = []
    style_hits: list[dict] = []
    colon_list_lines: list[int] = []
    long_spoken: list[dict] = []

    for idx, ln in enumerate(lines, start=1):
        s = ln.strip()
        if not s:
            continue
        for w in HARD_WORDS_ALL:
            if w in s:
                hard_hits.append({"line": idx, "kind": "红线词", "detail": f"命中「{w}」"})
        if platform == "xhs":
            for w in HARD_WORDS_XHS:
                if w.lower() in s.lower():
                    hard_hits.append({"line": idx, "kind": "小红书外链/限流", "detail": f"命中「{w}」"})
        if platform in ("x", "xhs") and ("**" in s or re.match(r"^#{1,6}\s+", s)):
            hard_hits.append({"line": idx, "kind": "Markdown残留", "detail": "含 ** 或 # 标题符号"})

        for label, rx, tip in STRUCTURAL_PATTERNS:
            for m in re.finditer(rx, s):
                style_hits.append({"line": idx, "kind": label, "sample": m.group(0)[:24], "tip": tip})

        if COLON_LIST_RE.match(s):
            colon_list_lines.append(idx)

        if platform == "douyin":
            for clause in CLAUSE_SPLIT_RE.split(s):
                c = clause.strip()
                cjk_len = len(re.findall(r"[\u4e00-\u9fff]", c))
                if cjk_len > 22:
                    long_spoken.append({"line": idx, "chars": cjk_len, "sample": c[:26]})

    if len(colon_list_lines) >= 3:
        style_hits.append({
            "line": colon_list_lines[0],
            "kind": "冒号清单腔",
            "sample": f"连续 {len(colon_list_lines)} 行「小标题：解释」",
            "tip": "改成自然接话的口语段落",
        })

    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    rhythm_note = ""
    if len(paras) >= 3:
        lens = [len(re.sub(r"\s+", "", p)) for p in paras]
        avg = sum(lens) / len(lens)
        if avg >= 20 and (max(lens) - min(lens)) <= max(10, avg * 0.2):
            rhythm_note = f"各段字数过于均匀（{min(lens)}~{max(lens)} 字），建议拉开长短段反差"

    voice_metrics = compute_style_metrics([text])
    profile_notes = compare_to_profile(voice_metrics, style_profile) if style_profile else []

    return {
        "chars": len(re.sub(r"\s+", "", text)),
        "paragraphs": len(paras),
        "hard_hits": hard_hits,
        "style_hits": style_hits,
        "colon_list_count": len(colon_list_lines),
        "long_spoken": long_spoken,
        "rhythm_note": rhythm_note,
        "hkrr": check_hkrr(text),
        "voice_metrics": voice_metrics,
        "profile_notes": profile_notes,
    }


def print_style_profile(profile: dict, title: str = "范文文风指纹") -> None:
    print(f"=== {title}（样本 {profile['samples_count']} 篇 / 共 {profile['total_chars']} 字）===")
    print(f"  平均段长:     {profile['avg_para_chars']} 字")
    print(f"  平均分句长:   {profile['avg_clause_chars']} 字（短句 ≤10 字占比 {profile['short_clause_pct']}%）")
    print(f"  段尾省句号比: {profile['no_period_para_pct']}%（越高越像微信聊天）")
    print(f"  表情密度:     每千字 {profile['emoji_per_1k']} 个")
    print(f"  问号密度:     每千字 {profile['question_per_1k']} 个")


def print_report(res: dict, title: str) -> None:
    print(f"=== {title} ({res['chars']} 字 / {res['paragraphs']} 段) ===")
    hk = res["hkrr"]
    hk_tags = " ".join(k for k, v in hk["hits"].items() if v) or "无"
    hk_verdict = "PASS" if hk["score"] >= 2 else ("WEAK 建议补强" if hk["score"] == 1 else "FAIL 建议重写")
    print(f"  致命红线: {len(res['hard_hits'])} | AI 结构味: {len(res['style_hits'])} | 冒号清单行: {res['colon_list_count']}")
    print(f"  HKRR 线索: {hk['score']}/4 [{hk_tags}] -> {hk_verdict}（机器粗筛，终审靠人念一遍）")
    for h in res["hard_hits"]:
        print(f"  [HARD L{h['line']}] {h['kind']}: {h['detail']}")
    for s in res["style_hits"]:
        print(f"  [STYLE L{s['line']}] {s['kind']}: 「{s['sample']}」 -> {s['tip']}")
    for sp in res["long_spoken"][:6]:
        print(f"  [BREATH L{sp['line']}] {sp['chars']} 字过长: 「{sp['sample']}…」 -> 拆短更好念")
    if res["rhythm_note"]:
        print(f"  [RHYTHM] {res['rhythm_note']}")
    for note in res["profile_notes"]:
        print(f"  [VOICE] {note}")


def read_input(file_arg: str | None, text_arg: str | None) -> str:
    if file_arg:
        return Path(file_arg).read_text(encoding="utf-8")
    if text_arg is not None:
        return text_arg
    return sys.stdin.read()


def main() -> int:
    ap = argparse.ArgumentParser(description="Shuorenhua Skill — human voice, HKRR & custom style checker.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_style = sub.add_parser("style", help="Extract voice profile from favorite sample files.")
    p_style.add_argument("--dir", required=True, help="Directory or single file of favorite .md/.txt samples")
    p_style.add_argument("--save", help="Optional path to save profile JSON")
    p_style.add_argument("--json", action="store_true")

    p_check = sub.add_parser("check", help="Check a single draft.")
    p_check.add_argument("--file")
    p_check.add_argument("--text")
    p_check.add_argument("--platform", choices=["x", "xhs", "douyin"], default="x")
    p_check.add_argument("--samples", help="Optional favorite samples dir/file to compare voice against")
    p_check.add_argument("--json", action="store_true")

    p_cmp = sub.add_parser("compare", help="Compare OLD vs NEW draft.")
    p_cmp.add_argument("--old", required=True)
    p_cmp.add_argument("--new", required=True)
    p_cmp.add_argument("--platform", choices=["x", "xhs", "douyin"], default="x")
    p_cmp.add_argument("--samples", help="Optional favorite samples dir/file to compare voice against")
    p_cmp.add_argument("--json", action="store_true")

    args = ap.parse_args()
    if args.cmd == "style":
        texts = load_sample_texts(args.dir)
        if not texts:
            print(f"ERROR: no .md/.txt samples found in {args.dir} (README.md is ignored)", file=sys.stderr)
            return 1
        profile = compute_style_metrics(texts)
        if args.save:
            Path(args.save).write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.json:
            print(json.dumps(profile, ensure_ascii=False, indent=2))
        else:
            print_style_profile(profile)
            if args.save:
                print(f"\nSaved profile: {args.save}")
        return 0

    sample_texts = load_sample_texts(args.samples)
    style_profile = compute_style_metrics(sample_texts) if sample_texts else None

    if args.cmd == "check":
        res = analyze(read_input(args.file, args.text), args.platform, style_profile=style_profile)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print_report(res, f"说人话体检 [{args.platform}]")
        return 1 if res["hard_hits"] else 0

    old_res = analyze(Path(args.old).read_text(encoding="utf-8"), args.platform, style_profile=style_profile)
    new_res = analyze(Path(args.new).read_text(encoding="utf-8"), args.platform, style_profile=style_profile)
    if args.json:
        print(json.dumps({"before": old_res, "after": new_res}, ensure_ascii=False, indent=2))
        return 0
    print_report(old_res, "BEFORE")
    print()
    print_report(new_res, "AFTER")
    print("\n=== SHUORENHUA DELTA ===")
    print(f"  致命红线:   {len(old_res['hard_hits'])} -> {len(new_res['hard_hits'])}")
    print(f"  AI 结构味:  {len(old_res['style_hits'])} -> {len(new_res['style_hits'])}")
    print(f"  冒号清单行: {old_res['colon_list_count']} -> {new_res['colon_list_count']}")
    print(f"  HKRR 线索:  {old_res['hkrr']['score']}/4 -> {new_res['hkrr']['score']}/4")
    if args.platform == "douyin":
        print(f"  口播超长句: {len(old_res['long_spoken'])} -> {len(new_res['long_spoken'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
