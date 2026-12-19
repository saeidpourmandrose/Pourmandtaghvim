#!/usr/bin/env python3
"""Auto Pourmand daily calendar sticker, based on the exact approved gold artwork."""
import argparse, datetime as dt, math, os, subprocess, sys, tempfile
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = Path(__file__).resolve().parent
BASE = HERE / "approved_base.png"
PERSIAN_FONT = HERE / "persian.ttf"
LATIN_FONT = HERE / "latin.ttf"
NUMERAL_FONT = HERE / "numerals.ttf"
SKIP_FILE = HERE / "skip_dates.txt"
SIZE = 512
FPS = 20
FRAMES = 60                 # 3 seconds, seamless loop
HIJRI_OFFSET = 0

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
WEEKDAY_FA = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]
SHAMSI_MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
                 "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
HIJRI_MONTHS = ["محرم", "صفر", "ربیع‌الاول", "ربیع‌الثانی", "جمادی‌الاول", "جمادی‌الثانی",
                "رجب", "شعبان", "رمضان", "شوال", "ذی‌القعده", "ذی‌الحجه"]
GREG_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

def fa(value):
    return str(value).translate(FA_DIGITS)

def gregorian_to_jalali(gy, gm, gd):
    gdm = [0,31,59,90,120,151,181,212,243,273,304,334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365*gy + (gy2+3)//4 - (gy2+99)//100 + (gy2+399)//400 + gd + gdm[gm-1]
    jy = -1595 + 33*(days//12053); days %= 12053
    jy += 4*(days//1461); days %= 1461
    if days > 365:
        jy += (days-1)//365; days = (days-1)%365
    if days < 186:
        return jy, 1+days//31, 1+days%31
    return jy, 7+(days-186)//30, 1+(days-186)%30

def gregorian_to_hijri(d):
    d = d + dt.timedelta(days=HIJRI_OFFSET)
    try:
        from hijri_converter import Gregorian
        h = Gregorian(d.year, d.month, d.day).to_hijri()
        return h.year, h.month, h.day
    except Exception:
        jd = d.toordinal() + 1721424.5
        z = int(jd - 1948439.5 + 0.5)
        cyc, rem = divmod(z, 10631); y = cyc*30
        for i in range(1,31):
            ylen = 355 if ((11*i+14)%30)<11 else 354
            if rem < ylen:
                y += i; break
            rem -= ylen
        else:
            y += 30
        m = 1
        while m < 12:
            mlen = 30 if m % 2 else 29
            if rem < mlen: break
            rem -= mlen; m += 1
        return y,m,rem+1

def date_info(d):
    jy,jm,jd = gregorian_to_jalali(d.year,d.month,d.day)
    hy,hm,hd = gregorian_to_hijri(d)
    return {
        "weekday": WEEKDAY_FA[d.weekday()],
        "day": fa(jd), "month": SHAMSI_MONTHS[jm-1], "year": fa(jy),
        "greg": f"{d.day:02d} {GREG_MONTHS[d.month-1]} {d.year}",
        "hijri": f"{fa(hd)} {HIJRI_MONTHS[hm-1]} {fa(hy)}",
    }

def rounded_plate(img, box, radius, top, bottom, outline, width):
    x1,y1,x2,y2 = box
    w,h = x2-x1,y2-y1
    grad = Image.new("RGBA",(w,h))
    px = grad.load()
    for y in range(h):
        t = y/max(1,h-1)
        c = tuple(int(top[k]*(1-t)+bottom[k]*t) for k in range(4))
        for x in range(w): px[x,y] = c
    mask = Image.new("L",(w,h),0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,w-1,h-1),radius=radius,fill=255)
    img.alpha_composite(Image.composite(grad,Image.new("RGBA",(w,h),(0,0,0,0)),mask),(x1,y1))
    dr = ImageDraw.Draw(img)
    dr.rounded_rectangle(box,radius=radius,outline=outline,width=width)
    dr.rounded_rectangle((x1+8,y1+8,x2-8,y2-8),radius=max(4,radius-8),
                         outline=(255,231,174,90),width=1)

def draw_emboss(img,text,center,size,kind="gold",latin=False,maxw=None,numeral=False):
    fpath = LATIN_FONT if latin else (NUMERAL_FONT if numeral else PERSIAN_FONT)
    direction = "ltr" if latin else "rtl"
    language = "en" if latin else "fa"
    f = ImageFont.truetype(str(fpath),size,layout_engine=ImageFont.Layout.RAQM)
    if maxw:
        while f.getlength(text,direction=direction,language=language)>maxw and size>18:
            size -= 2
            f = ImageFont.truetype(str(fpath),size,layout_engine=ImageFont.Layout.RAQM)
    mask = Image.new("L",img.size,0)
    ImageDraw.Draw(mask).text(center,text,font=f,fill=255,anchor="mm",
                              direction=direction,language=language)
    # soft cast shadow and dark 3D extrusion
    shadow = Image.new("RGBA",img.size,(0,0,0,0))
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(1.2))
    shadow.paste((0,0,0,105),(0,2),shadow_mask)
    img.alpha_composite(shadow)
    for off in range(3,0,-1):
        shifted = Image.new("L",img.size,0); shifted.paste(mask,(0,off))
        layer = Image.new("RGBA",img.size,(0,0,0,0))
        layer.paste((75,43,12,185),(0,0),shifted)
        img.alpha_composite(layer)
    if kind == "gold":
        stops=[(0,(255,246,202)),(.25,(255,215,119)),(.55,(222,157,48)),
               (.78,(255,224,145)),(1,(145,88,22))]
    elif kind == "silver":
        stops=[(0,(255,255,255)),(.35,(220,229,242)),(.65,(143,159,181)),(1,(248,246,236))]
    else:
        stops=[(0,(18,24,35)),(1,(4,9,20))]
    bbox = mask.getbbox()
    if not bbox: return
    grad = Image.new("RGBA",img.size,(0,0,0,0)); gp=grad.load()
    for y in range(bbox[1],bbox[3]):
        t=(y-bbox[1])/max(1,bbox[3]-bbox[1])
        for j in range(len(stops)-1):
            p0,c0=stops[j]; p1,c1=stops[j+1]
            if p0<=t<=p1:
                u=(t-p0)/(p1-p0)
                col=tuple(int(c0[k]*(1-u)+c1[k]*u) for k in range(3))+(255,)
                for x in range(bbox[0],bbox[2]): gp[x,y]=col
                break
    img.alpha_composite(Image.composite(grad,Image.new("RGBA",img.size,(0,0,0,0)),mask))
    # restrained top-edge glint
    hi=Image.new("RGBA",img.size,(0,0,0,0))
    ImageDraw.Draw(hi).text((center[0],center[1]-1),text,font=f,fill=(255,255,255,28),
                            anchor="mm",direction=direction,language=language)
    img.alpha_composite(hi)

def daily_artwork(d):
    if not BASE.exists():
        raise FileNotFoundError(f"Approved artwork missing: {BASE}")
    img = Image.open(BASE).convert("RGBA")
    # These are inset date plates only. The approved logo, cars, flag, calendar,
    # original gold outer ring, ornaments and overall composition remain untouched.
    rounded_plate(img,(445,382,860,475),34,(248,249,251,255),(151,164,181,255),
                  (255,229,178,255),3)
    rounded_plate(img,(285,455,970,790),40,(12,32,63,255),(3,12,29,255),
                  (219,164,69,255),4)
    rounded_plate(img,(88,798,560,884),35,(12,29,55,255),(3,12,29,255),
                  (226,174,86,255),3)
    rounded_plate(img,(650,798,1190,884),35,(12,29,55,255),(3,12,29,255),
                  (226,174,86,255),3)
    # Recreate the gold crescent and star that belong to the approved lunar-date panel.
    md = ImageDraw.Draw(img)
    md.ellipse((690,810,754,874),fill=(255,210,111,255),outline=(255,237,180,255),width=2)
    md.ellipse((710,800,765,861),fill=(7,20,43,255))
    md.polygon([(762,811),(767,823),(780,824),(770,833),(773,846),(762,838),(751,846),(754,833),(744,824),(757,823)],
               fill=(255,218,132,255))
    info = date_info(d)
    # Same embossed metallic treatment as the approved gold lettering sample.
    draw_emboss(img,info["weekday"],(652,430),49,"dark",maxw=330)
    draw_emboss(img,info["day"],(755,630),195,"gold",maxw=270,numeral=True)
    draw_emboss(img,info["month"],(440,580),78,"silver",maxw=220)
    draw_emboss(img,info["year"],(440,690),70,"silver",maxw=220)
    draw_emboss(img,info["greg"],(325,840),43,"gold",latin=True,maxw=410)
    draw_emboss(img,info["hijri"],(1000,840),42,"silver",maxw=300)
    return img.resize((SIZE,SIZE),Image.Resampling.LANCZOS)

def animate_frame(static_img, frame_index):
    frame = static_img.copy().convert("RGBA")
    angle = 2*math.pi*frame_index/FRAMES - math.pi/2
    # Moving arc follows the already-existing gold ring, without moving the artwork.
    glow = Image.new("RGBA",(SIZE,SIZE),(0,0,0,0))
    gd = ImageDraw.Draw(glow)
    box=(5,5,507,507)
    start=math.degrees(angle)
    gd.arc(box,start=start,end=start+66,fill=(255,185,61,225),width=9)
    frame=Image.alpha_composite(frame,glow.filter(ImageFilter.GaussianBlur(7)))
    sharp=Image.new("RGBA",(SIZE,SIZE),(0,0,0,0))
    sd=ImageDraw.Draw(sharp)
    cx=256+246*math.cos(angle+0.12); cy=256+246*math.sin(angle+0.12)
    sd.ellipse((cx-9,cy-9,cx+9,cy+9),fill=(255,194,81,95))
    sd.ellipse((cx-4,cy-4,cx+4,cy+4),fill=(255,250,222,255),outline=(255,215,128,255),width=1)
    sd.line((cx-13,cy,cx+13,cy),fill=(255,237,182,190),width=2)
    sd.line((cx,cy-13,cx,cy+13),fill=(255,237,182,190),width=2)
    frame=Image.alpha_composite(frame,sharp.filter(ImageFilter.GaussianBlur(1)))
    return frame

def is_skipped(d):
    if not SKIP_FILE.exists(): return False
    return d.isoformat() in [x.split("#")[0].strip() for x in SKIP_FILE.read_text(encoding="utf-8").splitlines()]

def encode_webm(frames_dir,output):
    cmd=["ffmpeg","-y","-loglevel","error","-framerate",str(FPS),"-i",str(frames_dir/"frame_%03d.png"),
         "-an","-c:v","libvpx-vp9","-pix_fmt","yuva420p","-b:v","0","-crf","38",
         "-deadline","good","-cpu-used","4","-auto-alt-ref","0","-metadata:s:v:0","alpha_mode=1",
         "-t",str(FRAMES/FPS),str(output)]
    subprocess.run(cmd,check=True)
    if output.stat().st_size>256*1024:
        cmd[cmd.index("-crf")+1]="43"
        subprocess.run(cmd,check=True)
    if output.stat().st_size>256*1024:
        raise RuntimeError(f"WEBM exceeds 256 KB: {output.stat().st_size//1024} KB")
    return output.stat().st_size

def send_sticker(path,token,channel):
    import requests
    url=f"https://api.telegram.org/bot{token}/sendSticker"
    with open(path,"rb") as f:
        r=requests.post(url,data={"chat_id":channel},
                        files={"sticker":(path.name,f,"video/webm")},timeout=90)
    if not r.ok: sys.exit(f"Telegram error {r.status_code}: {r.text}")
    print("Sent OK")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--date",help="YYYY-MM-DD (default: today in Tehran)")
    ap.add_argument("--dry-run",action="store_true",help="build without sending")
    ap.add_argument("--static",action="store_true",help="build static PNG/WEBP preview only")
    args=ap.parse_args()
    today=dt.date.fromisoformat(args.date) if args.date else dt.datetime.now(ZoneInfo("Asia/Tehran")).date()
    if not args.dry_run and not args.static and os.environ.get("FORCE")!="1" and is_skipped(today):
        print(f"{today} is in skip_dates.txt, nothing sent."); return
    static=daily_artwork(today)
    outdir=HERE/"out"; outdir.mkdir(exist_ok=True)
    static.save(outdir/f"sticker_{today.isoformat()}.png")
    static.save(outdir/f"sticker_{today.isoformat()}.webp","WEBP",lossless=True,quality=100)
    if args.static:
        print("Saved static previews."); return
    with tempfile.TemporaryDirectory() as td:
        fd=Path(td)
        for i in range(FRAMES):
            animate_frame(static,i).save(fd/f"frame_{i:03d}.png")
        output=outdir/f"sticker_{today.isoformat()}.webm"
        size=encode_webm(fd,output)
    print(f"Saved {output} ({size//1024} KB), {FRAMES} frames, {FRAMES/FPS:.1f}s")
    if args.dry_run: return
    token=os.environ.get("BOT_TOKEN")
    if not token: sys.exit("BOT_TOKEN is not set")
    send_sticker(output,token,os.environ.get("CHANNEL","@autopourmand"))

if __name__=="__main__":
    main()
