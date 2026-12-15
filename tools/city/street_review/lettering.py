from PIL import Image, ImageDraw, ImageFont


def mask(txt, style):
    file, index = {
        "serif": ("Supplemental/Songti.ttc", 2),
        "sans": ("STHeiti Medium.ttc", 0),
        "en": ("Helvetica.ttc", 1),
    }[style]
    font = ImageFont.truetype("/System/Library/Fonts/" + file, 156, index=index)
    l, t, r, bot = font.getbbox(txt)
    im = Image.new("L", (r - l + 8, bot - t + 8))
    ImageDraw.Draw(im).text((4 - l, 4 - t), txt, 255, font)
    return im.crop(im.getbbox())
