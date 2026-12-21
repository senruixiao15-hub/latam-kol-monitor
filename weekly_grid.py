from pathlib import Path


def weekly_grid(rows, path):
    from PIL import Image, ImageDraw, ImageFont

    brands = sorted({row["brand"] for row in rows},
                    key=lambda brand: -sum(row["brand"] == brand for row in rows))
    if not brands:
        return

    def counts(posts):
        creators = [row for row in posts if row["kol"]]
        official = [row for row in posts if not row["kol"]]
        stories = sum("/stories/" in row["url"] or row["form"].lower() in ("story", "stories", "ig story")
                      for row in creators if "instagram.com/" in row["url"])
        reels = sum("/reel/" in row["url"] or row["form"].lower() in ("reel", "ig reel")
                    for row in creators if "instagram.com/" in row["url"])
        return [len({row["account"] for row in creators}), len(creators), stories, reels,
                len(official), sum("instagram.com/" in row["url"] for row in official),
                sum("facebook.com/" in row["url"] for row in official)]

    labels = ["合作达人", "达人帖", "IG Story", "IG Reel", "官号发布", "Instagram", "Facebook"]
    columns = [counts([row for row in rows if row["brand"] == brand]) for brand in brands]
    columns.append(counts(rows))
    headers = ["已收录", *[name.replace(" ", "\n", 1) for name in brands], "合计"]
    widths = [290] + [224] * len(brands) + [152]
    heights = [134] + [102] * len(labels)
    image = Image.new("RGB", (sum(widths), sum(heights)), "#dce4ed")
    draw = ImageDraw.Draw(image)
    mac = Path("/System/Library/Fonts/Hiragino Sans GB.ttc")
    chinese = mac if mac.exists() else Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")
    latin = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")
    top = 0
    for index, height in enumerate(heights):
        left = 0
        cells = headers if index == 0 else [labels[index-1], *[str(col[index-1] or "—") for col in columns]]
        fill = "#152b45" if not index else "#eaf1f9" if index in (1, 2, 5) else "white"
        for column, (value, width) in enumerate(zip(cells, widths)):
            draw.rectangle((left+2, top+2, left+width-2, top+height-2), fill=fill)
            face = latin if value.isascii() and latin.exists() else chinese
            size = 41 if not index or not column else 48
            while True:
                font = ImageFont.truetype(str(face), size, index=int(face == mac))
                x0, y0, x1, y1 = draw.multiline_textbbox((0, 0), value, font=font, align="center")
                if x1-x0 <= width-18 and y1-y0 <= height-14:
                    break
                size -= 1
            draw.multiline_text((left+(width-x1-x0)/2, top+(height-y1-y0)/2), value,
                                font=font, align="center", fill="white" if not index else "#152b45")
            left += width
        top += height
    image.save(path)
