import sys, subprocess, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from star_night_braille import Scene, step
from PIL import Image, ImageDraw, ImageFont

def main():
    if len(sys.argv) < 8:
        sys.exit('用法: render_video.py 格宽 格高 像素宽 像素高 秒数 fps 输出 [种子]')
    cw, ch = int(sys.argv[1]), int(sys.argv[2])
    px_w, px_h = int(sys.argv[3]), int(sys.argv[4])
    secs = float(sys.argv[5]); fps = int(sys.argv[6]); out = sys.argv[7]
    seed = int(sys.argv[8]) if len(sys.argv) > 8 else 7
    W, H = cw * px_w, ch * px_h
    font = ImageFont.truetype('/usr/share/fonts/maple/MapleMono-NF-CN-Regular.ttf', int(px_h * 0.88))
    s = Scene(cw, ch, seed, 'blue')
    s.wins_on = {}
    for b in s.buildings:
        for (x, y, c) in b['wins']:
            if s.rng.random() < 0.6:
                s.wins_on[(x, y)] = c
    s.prefill()
    s._place_bright()

    ff = subprocess.Popen([
        'ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
        '-s', f'{W}x{H}', '-r', str(fps), '-i', '-',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
        '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    n = int(secs * fps); dt = 1.0 / fps
    img = Image.new('RGB', (W, H)); d = ImageDraw.Draw(img)
    for i in range(n):
        if i: step(s, dt)
        if i % (fps * 3) == 0: s.drift_bright()
        cells = s.render()
        for y, row in enumerate(cells):
            yy = y * px_h
            for x, (g, fg, bg) in enumerate(row):
                xx = x * px_w
                if bg is not None:
                    d.rectangle([xx, yy, xx + px_w, yy + px_h], fill=bg)
                if fg is not None and g != ' ':
                    d.text((xx, yy - px_h * 0.10), g, font=font, fill=fg)
        ff.stdin.write(img.tobytes())
        if i % 30 == 0:
            print(f'{i}/{n}', flush=True)
    ff.stdin.close(); ff.wait()
    print('done', out)

main()
