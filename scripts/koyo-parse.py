#!/usr/bin/env python3
"""解析 weathernews 的「紅葉情報」所别实况，输出结构化结果。

用法：
    python3 scripts/koyo-parse.py kyoto nagano kanagawa tokyo

背景：weathernews 的紅葉页是 Nuxt SPA，`curl` 拿到的 HTML 里没有实况字段，
扁平文本抽取又会把「所名 → 状态」的顺序打乱（状态会跑到上一条目后面）。
所以这里用 headless Chrome 渲染后读 DOM 结构：

    spotList__name        所名
    spotList__text        当前状态（見頃 / 半分以上色づいた / 落葉中 / 終わり …）
    spotList__icon lvN    状态等级（lv3=見頃, lv4=落葉中, lv5=終わり）
    spotListInfo__title   "例年の見頃" / "見頃予想日"

只输出能由官网页面复核的字段；雪况与价格等别处写，不要在这里推断。
"""

import html
import json
import re
import subprocess
import sys

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
AREAS = ("kyoto", "nagano", "kanagawa", "tokyo", "hokkaido", "tohoku", "chubu", "kanto")


def dump(url: str, timeout: int = 120) -> str:
    proc = subprocess.run(
        [CHROME, "--headless", "--disable-gpu", "--dump-dom",
         "--virtual-time-budget=9000", url],
        capture_output=True, text=True, timeout=timeout,
    )
    return proc.stdout


def _strip(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse(dom: str) -> list[dict]:
    """从渲染后的 DOM 里抽出每个所的状态。"""
    spots = []
    for match in re.finditer(
        r'<div class="spotList__item[^"]*"[^>]*>(.*?)(?=<div class="spotList__item|<div class="spotList__more|$)',
        dom, re.S,
    ):
        block = match.group(1)
        name = re.search(r'class="spotList__name"[^>]*>(.*?)</h2>', block, re.S)
        status = re.search(r'class="spotList__text"[^>]*>(.*?)</p>', block, re.S)
        level = re.search(r'class="spotList__icon (lv\d)"', block)
        normal = re.search(r"例年の見頃</span>(.*?)</p>", block, re.S)
        forecast = re.search(r"見頃予想日</span>(.*?)</p>", block, re.S)
        if not name:
            continue
        spots.append({
            "name": _strip(name.group(1)),
            "status": _strip(status.group(1)) if status else None,
            "level": level.group(1) if level else None,
            "normal_season": _strip(normal.group(1)) if normal else None,
            "forecast_date": _strip(forecast.group(1)) if forecast else None,
        })
    return spots


def main() -> None:
    args = sys.argv[1:] or list(AREAS)
    as_json = "--json" in args
    areas = [a for a in args if a != "--json"] or list(AREAS)
    for area in areas:
        url = f"https://weathernews.jp/koyo/area/{area}/"
        try:
            spots = parse(dump(url))
        except Exception as exc:  # 网络或渲染失败时降级：报告失败，不要编造
            print(f"===== {area}: FAILED ({exc}) =====", file=sys.stderr)
            continue
        if as_json:
            print(json.dumps(spots, ensure_ascii=False, indent=1))
            continue
        print(f"===== {area} ({len(spots)} 所) =====")
        for spot in spots:
            detail = ""
            if spot["normal_season"]:
                detail += f" | 例年:{spot['normal_season']}"
            if spot["forecast_date"]:
                detail += f" | 予想日:{spot['forecast_date']}"
            print(f"  {spot['name']} -> {spot['status']} ({spot['level']}){detail}")


if __name__ == "__main__":
    main()
