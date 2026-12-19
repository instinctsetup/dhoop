import json, subprocess, textwrap
from PIL import Image, ImageDraw, ImageFont

V = "/downloads/dhoop/docs/video"
W, H = 1280, 800
BG = (8, 13, 24)
FG = (222, 232, 248)
DIM = (140, 160, 190)
ACC = (127, 212, 255)

mono = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 21)
mono_sm = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 18)
bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)


def card(title, blocks, path):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 64], fill=(14, 23, 40))
    for i, colour in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([22 + i * 26, 26, 36 + i * 26, 40], fill=colour)
    d.text((130, 20), title, font=bold, fill=ACC)
    y = 96
    for heading, lines, colour in blocks:
        if heading:
            d.text((48, y), heading, font=bold, fill=colour)
            y += 38
        for line in lines:
            for wrapped in textwrap.wrap(line, width=88) or [""]:
                d.text((48, y), wrapped, font=mono if colour == FG else mono_sm, fill=colour)
                y += 30
        y += 18
    img.save(path)
    return path


def read(path, n=14):
    with open(path) as fh:
        return [line.rstrip() for line in fh.readlines()][:n]


ingest = read(f"{V}/ingest.txt", 12)
ddb = read(f"{V}/ddb.txt", 8)
calib = read(f"{V}/calib.txt", 12)
sam = subprocess.run(
    ["grep", "-nE", "EventBridge|Schedule|DynamoDBCrudPolicy|SNSPublish|HttpApi|WebsiteConfiguration|Handler:", "/downloads/dhoop/template.yaml"],
    capture_output=True, text=True,
).stdout.splitlines()[:10]

card(
    "ingest lambda  ->  dynamodb  ->  sns   (real run, local moto endpoint)",
    [
        ("$ python -m app.bootstrap", ingest, FG),
        ("$ python -c 'scan dhoop-hours'", ddb, FG),
    ],
    f"{V}/still_aws.png",
)

card(
    "sam template, and the bands checked against real archived mornings",
    [
        ("$ grep -nE 'Schedule|Policy|HttpApi|Handler' template.yaml", sam, FG),
        ("$ python -m scripts.calibrate", calib, DIM),
    ],
    f"{V}/still_calib.png",
)
print("stills written")
