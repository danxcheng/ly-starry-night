#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""星夜·盲文星空版 —— 天空用盲文点阵（每格 2×4 点），城市用字符。

为什么：120×40 的终端一共只有 4800 个格子，若一格一颗星，星场怎么排都像点阵。
盲文一个字节能装 8 个点，天空的有效分辨率变成 240×160，星星可以又小又密，
银河带也能画出颗粒感；城市部分仍然用字符（墙、窗、楼顶线）保持锐利。
"""
import argparse
import json
import math
import os
import random
import shutil
import sys
import time

DOT_BITS = [[0x01, 0x02, 0x04, 0x40], [0x08, 0x10, 0x20, 0x80]]

THEMES = {
    # 取样自 APOD 中文站的四张地表夜景，整体压暗以留出星空对比
    'blue': dict(top=(10, 20, 54), mid=(34, 52, 108), hor=(22, 30, 50),
                 glow=(70, 34, 30), band=(88, 84, 120), win=(255, 236, 200),
                 wall=(7, 7, 13), wall_far=(13, 13, 22),
                 m_head=(255, 255, 255), m_tail=(255, 190, 120)),
    'desert': dict(top=(26, 15, 13), mid=(62, 46, 34), hor=(20, 12, 10),
                   glow=(78, 38, 16), band=(96, 74, 56), win=(255, 210, 150),
                   wall=(14, 9, 7), wall_far=(26, 18, 14),
                   m_head=(255, 232, 196), m_tail=(204, 120, 70)),
    'mono': dict(top=(10, 10, 10), mid=(70, 70, 70), hor=(30, 30, 30),
                 glow=(56, 56, 56), band=(140, 140, 140), win=(240, 240, 235),
                 wall=(8, 8, 8), wall_far=(20, 20, 20),
                 m_head=(255, 255, 255), m_tail=(160, 160, 160)),
    'comet': dict(top=(24, 30, 44), mid=(58, 57, 70), hor=(14, 16, 28),
                  glow=(48, 44, 54), band=(104, 100, 118), win=(240, 232, 210),
                  wall=(8, 8, 12), wall_far=(18, 18, 26),
                  m_head=(246, 242, 255), m_tail=(130, 142, 196)),
}

STAR_COLORS = [(120, 132, 170), (150, 162, 200), (185, 196, 225),
               (215, 222, 245), (248, 250, 255)]
BAND_TINT = (232, 226, 214)   # 银河核心偏暖
WINDOW_COLORS = [(255, 236, 200), (255, 214, 160), (246, 236, 214), (232, 226, 210)]
WIN_BY_THEME = {
    'blue': WINDOW_COLORS,
    'desert': [(255, 214, 150), (255, 190, 120), (240, 210, 170), (220, 180, 130)],
    'mono': [(240, 240, 235), (220, 220, 215), (255, 255, 250), (200, 200, 195)],
    'comet': [(240, 232, 210), (230, 220, 200), (250, 244, 232), (210, 200, 185)],
}
ROOF = (62, 70, 100)
WALL = (6, 6, 12)
WALL_FAR = (13, 13, 22)
BEACON = (255, 70, 50)
ANTENNA = (70, 75, 95)


class Scene:
    def __init__(self, w, h, seed=0, theme='blue'):
        self.w, self.h = w, h
        self.theme = theme
        self.dw, self.dh = w * 2, h * 4          # 点阵尺寸
        self.rng = random.Random(seed)
        self.sky = self._sky_rows()
        self.dots = [[None] * self.dw for _ in range(self.dh)]   # (t) 或 None
        self.bright = {}   # (cx, cy) -> (glyph, color)
        self.meteor = {}   # (cx, cy) -> (glyph, color)
        self.buildings = []
        self.beacon = None
        self.shoot = None
        self.shoot_timer = self.rng.uniform(5, 14)
        self.bg = [[(0, 0, 0)] * w for _ in range(h)]
        self._make_buildings()
        self._build_bg()
        self._paint_walls()

    # ---------- 天空 ----------
    def _sky_rows(self):
        th = THEMES[self.theme]
        top, mid, hor = th['top'], th['mid'], th['hor']
        gr, gg, gb = th['glow']
        rows = []
        for y in range(self.dh):
            t = y / max(1, self.dh - 1)
            if t < 0.6:
                k = (t / 0.6) ** 1.4
                r = int(top[0] + (mid[0] - top[0]) * k)
                g = int(top[1] + (mid[1] - top[1]) * k)
                b = int(top[2] + (mid[2] - top[2]) * k)
            else:
                k = (t - 0.6) / 0.4
                r = int(mid[0] + (hor[0] - mid[0]) * k)
                g = int(mid[1] + (hor[1] - mid[1]) * k)
                b = int(mid[2] + (hor[2] - mid[2]) * k)
            glow = max(0.0, (t - 0.62) / 0.38)
            r += int(gr * glow ** 2.2)
            g += int(gg * glow ** 2.4)
            b += int(gb * glow ** 2.6)
            rows.append((max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))))
        return rows

    def _hash(self, x, y):
        n = (x * 374761393 + y * 668265263) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0

    def _noise(self, x, y):
        xi, yi = int(math.floor(x)), int(math.floor(y))
        xf, yf = x - xi, y - yi

        def s(t):
            return t * t * (3 - 2 * t)

        u, v = s(xf), s(yf)
        a, b = self._hash(xi, yi), self._hash(xi + 1, yi)
        c, d = self._hash(xi, yi + 1), self._hash(xi + 1, yi + 1)
        return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v

    def _band_y(self, x):
        xr = x / max(1, self.dw - 1)
        return self.dh * (0.50 - 0.42 * (xr ** 1.5))

    def _band(self, x, y):
        dy = y - self._band_y(x)
        b = math.exp(-(dy * dy) / (2 * (self.dh * 0.115) ** 2))
        # 两层噪声：大团的明暗 + 细颗粒
        big = self._noise(x * 0.07 + 3.0, y * 0.11 + 9.0)
        fine = self._noise(x * 0.42 + 21.0, y * 0.62 + 4.0)
        return b * (0.10 + 0.75 * big) * (0.5 + 0.6 * fine)

    BAYER8 = [
        [0, 32, 8, 40, 2, 34, 10, 42], [48, 16, 56, 24, 50, 18, 58, 26],
        [12, 44, 4, 36, 14, 46, 6, 38], [60, 28, 52, 20, 62, 30, 54, 22],
        [3, 35, 11, 43, 1, 33, 9, 41], [51, 19, 59, 27, 49, 17, 57, 25],
        [15, 47, 7, 39, 13, 45, 5, 37], [63, 31, 55, 23, 61, 29, 53, 21],
    ]

    def _band_smooth(self, x, y):
        dy = y - self._band_y(x)
        b = math.exp(-(dy * dy) / (2 * (self.dh * 0.085) ** 2))
        big = self._noise(x * 0.05 + 3.0, y * 0.08 + 9.0)
        return b * (0.45 + 0.55 * big)

    def _dot_density(self, x, y):
        t = y / max(1, self.dh - 4)
        field = max(0.0, 1.0 - t) ** 2.2 * 0.10
        return min(0.95, field + 0.42 * self._band(x, y))

    def _build_bg(self):
        for cy in range(self.h):
            for cx in range(self.w):
                base = self.sky[min(self.dh - 1, cy * 4 + 2)]
                g = 0.0
                for dy in range(4):
                    for dx in range(2):
                        x = cx * 2 + dx
                        y = cy * 4 + dy
                        g += self._band_smooth(x, y)
                g /= 8
                g = min(1.0, g * 1.5)
                # 银河只留一层很淡的底色，颗粒交给星点
                d = int((self._hash(cx, cy) - 0.5) * 6)
                self.bg[cy][cx] = (
                    max(0, min(255, base[0] + int(42 * g ** 1.5) + d)),
                    max(0, min(255, base[1] + int(30 * g ** 1.5) + d)),
                    max(0, min(255, base[2] + int(38 * g ** 1.5) + d)))

    def _star_dot(self, x, y):
        t = self.rng.random() ** 2.1
        self.dots[y][x] = t

    def prefill(self, n=0):
        rng = self.rng
        for y in range(self.dh):
            t = y / max(1, self.dh - 4)
            for x in range(self.dw):
                if self.in_building(x // 2, y // 4):
                    continue
                # 银河带：有序抖动（Bayer），把平滑的密度场抖成颗粒，
                # 不会像随机撒点那样忽疏忽密
                # 银河带 + 场星：同一个概率场，只是带内更密
                p = 0.006 * max(0.0, 1.0 - t) ** 1.2 + 0.30 * max(0.0, self._band(x, y) - 0.20)
                if rng.random() < p:
                    warm = self._band(x, y) > 0.22
                    self.dots[y][x] = rng.random() ** 2.0 * (0.55 if warm else 1.0)

    def add_stars(self, n):
        rng = self.rng
        for _ in range(n):
            for _try in range(40):
                x, y = rng.randrange(self.dw), rng.randrange(self.dh)
                if self.in_building(x // 2, y // 4):
                    continue
                if rng.random() < max(0.05, self._band(x, y) * 0.9):
                    self._star_dot(x, y)
                    break

    def rain(self, n):
        rng = self.rng
        for _ in range(n):
            x, y = rng.randrange(self.dw), rng.randrange(self.dh)
            self.dots[y][x] = None

    # ---------- 城市 ----------
    def _make_buildings(self):
        rng = self.rng
        w, h = self.w, self.h
        max_h = int(h * 0.24)
        tallest = None
        for _ in range(max(5, w // 20)):
            bw = rng.randint(6, max(10, w // 8))
            bh = int((rng.random() ** 1.2) * h * 0.11) + 2
            x0 = rng.randint(0, max(0, w - bw - 1))
            self.buildings.append(dict(x0=x0, x1=min(w, x0 + bw), top=h - bh,
                                       far=True, wins=[]))
        for _ in range(max(7, w // 11)):
            bw = rng.randint(5, max(8, w // 9))
            bh = int((rng.random() ** 1.35) * max_h) + 3
            x0 = rng.randint(0, max(0, w - bw - 1))
            b = dict(x0=x0, x1=min(w, x0 + bw), top=h - bh, far=False, wins=[])
            self.buildings.append(b)
            if tallest is None or b['top'] < tallest['top']:
                tallest = b
        for b in self.buildings:
            cols = list(range(b['x0'] + 1, b['x1'] - 1, 2)) or [b['x0']]
            for y in range(b['top'] + 2, h - 1, 2):
                for x in cols:
                    if rng.random() < 0.8:
                        b['wins'].append((x, y, rng.choice(WINDOW_COLORS)))
        if tallest:
            bx = (tallest['x0'] + tallest['x1']) // 2
            self.beacon = dict(x=bx, y=tallest['top'], on=False, t=0.0, period=1.7)
            tallest['antenna'] = (bx, max(0, tallest['top'] - 5))
        for b in self.buildings:
            b.setdefault('antenna', None)

    def in_building(self, cx, cy):
        for b in self.buildings:
            if b['x0'] <= cx < b['x1'] and cy >= b['top']:
                return True
        return False

    def _paint_walls(self):
        for b in self.buildings:
            for cy in range(b['top'], self.h):
                for cx in range(b['x0'], b['x1']):
                    for dy in range(4):
                        for dx in range(2):
                            self.dots[cy * 4 + dy][cx * 2 + dx] = None
            if b.get('antenna'):
                ax, ay = b['antenna']
                for cy in range(ay, b['top']):
                    for dy in range(4):
                        if 0 <= cy * 4 + dy < self.dh:
                            for dx in range(2):
                                self.dots[cy * 4 + dy][ax * 2 + dx] = None

    # ---------- 效果 ----------
    def relight(self, n):
        rng = self.rng
        for _ in range(n):
            b = self.buildings[rng.randrange(len(self.buildings))]
            if b['wins']:
                x, y, c = b['wins'][rng.randrange(len(b['wins']))]
                self.cells_cache = None
                self.wins_on[(x, y)] = c

    def step_beacon(self, dt):
        f = self.beacon
        f['t'] += dt
        if f['t'] >= f['period']:
            f['t'] -= f['period']
            f['on'] = not f['on']

    def step_shoot(self, dt):
        rng = self.rng
        s = self.shoot
        if s is None:
            self.shoot_timer -= dt
            if self.shoot_timer <= 0:
                x = rng.randrange(self.dw)
                y = int((rng.random() ** 2) * self.dh * 0.5)
                ang = rng.uniform(0.5, 1.2) * rng.choice([-1, 1])
                self.shoot = dict(x=x, y=y,
                                  vx=math.cos(ang) * rng.uniform(30, 60),
                                  vy=abs(math.sin(ang)) * rng.uniform(18, 40),
                                  life=rng.uniform(0.8, 1.6), trail=[])
                self.shoot_timer = rng.uniform(3, 8)
            return
        s['life'] -= dt
        nx, ny = s['x'] + s['vx'] * dt, s['y'] + s['vy'] * dt
        if 0 <= nx < self.dw and 0 <= ny < self.dh and s['life'] > 0:
            s['trail'].append((int(ny), int(nx)))
            s['x'], s['y'] = nx, ny
            cyx = (int(nx) // 2, int(ny) // 4)
            if not s['trail'] or s['trail'][-1] != cyx:
                s['trail'].append(cyx)
            while len(s['trail']) > 20:
                s['trail'].pop(0)
            th = THEMES[self.theme]
            hd, tl = th['m_head'], th['m_tail']
            self.meteor = {}
            n = len(s['trail'])
            for i, (mx, my) in enumerate(s['trail']):
                k = (i + 1) / n
                col = tuple(int(tl[j] + (hd[j] - tl[j]) * (k ** 1.3)) for j in range(3))
                slash = '\\' if s['vx'] > 0 else '/'
                if i == n - 1:
                    self.meteor[(mx, my)] = ('*', hd)
                else:
                    self.meteor[(mx, my)] = (slash, col)
        else:
            self.meteor = {}
            self.shoot = None

    def render(self):
        out = []
        for cy in range(self.h):
            row = []
            for cx in range(self.w):
                if self.in_building(cx, cy):
                    row.append(self._wall_cell(cx, cy))
                else:
                    row.append(self._sky_cell(cx, cy))
            out.append(row)
        return out

    def _wall_cell(self, cx, cy):
        th = THEMES[self.theme]
        wall = th['wall']
        for b in self.buildings:
            if b['x0'] <= cx < b['x1'] and cy >= b['top']:
                wall = th['wall_far'] if b.get('far') else th['wall']
        if self.wins_on.get((cx, cy)):
            return ('\u25aa', self.wins_on[(cx, cy)], wall)
        if self.beacon and (cx, cy) == (self.beacon['x'], self.beacon['y']) and self.beacon['on']:
            return ('\u25cf', BEACON, wall)
        for b in self.buildings:
            if b['x0'] <= cx < b['x1'] and cy == b['top']:
                return ('\u2500', ROOF, wall)
            if b.get('antenna') and b['antenna'][0] == cx and b['antenna'][1] <= cy < b['top']:
                return ('\u2502', ANTENNA, wall)
        return (' ', None, wall)

    def _place_bright(self):
        rng = self.rng
        for cy in range(self.h - 2):
            for cx in range(self.w):
                if self.in_building(cx, cy):
                    continue
                t = cy / max(1, self.h - 3)
                p = 0.16 * (1 - t) ** 1.3 + 0.03 * (1 - self._band(cx * 2, cy * 4))
                if rng.random() >= p:
                    continue
                b = rng.random() ** 2.6
                glyph = '·' if b < 0.58 else ('∙' if b < 0.78 else ('•' if b < 0.93 else '*'))
                col = STAR_COLORS[min(len(STAR_COLORS) - 1, int(1 + b * 4))]
                self.bright[(cx, cy)] = (glyph, col)

    def drift_bright(self, dx=1):
        """亮星层缓慢横移：相对静止的银河带就有了视差。"""
        nb = {}
        for (cx, cy), v in self.bright.items():
            nx = (cx + dx) % self.w
            if self.in_building(nx, cy):
                continue
            nb[(nx, cy)] = v
        self.bright = nb

    def _sky_cell(self, cx, cy):
        if (cx, cy) in self.meteor:
            g, c = self.meteor[(cx, cy)]
            return (g, c, self.bg[cy][cx])
        # 1) 流星：永远压在最上层，穿过银河也看得见
        mv = 0.0
        for dy in range(4):
            for dx in range(2):
                v = self.dots[cy * 4 + dy][cx * 2 + dx]
                if v is not None and v < 0:
                    mv = max(mv, -v)
        if mv > 0:
            if mv > 0.92:
                return ('*', (255, 240, 225), self.bg[cy][cx])
            return ('\u2022', (255, int(90 + 120 * mv), int(70 + 60 * mv)),
                    self.bg[cy][cx])
        # 2) 亮星字形（会缓慢漂移，产生视差）
        if (cx, cy) in self.bright:
            g, c = self.bright[(cx, cy)]
            return (g, c, self.bg[cy][cx])
        # 3) 银河主带：用连续度高的阴影字符，不要点
        b = self._band_smooth(cx * 2, cy * 4)
        bits = 0
        bright = 0.0
        n = 0
        for dy in range(4):
            for dx in range(2):
                v = self.dots[cy * 4 + dy][cx * 2 + dx]
                if v is None:
                    continue
                bits |= DOT_BITS[dx][dy]
                if v < 0:
                    bright = max(bright, -v)
                else:
                    bright = max(bright, v)
                n += 1
        if bits == 0:
            return (' ', None, self.bg[cy][cx])
        if bright < 0:
            return ('*', (255, 235, 210), self.bg[cy][cx])
        else:
            idx = min(len(STAR_COLORS) - 1, int(bright * len(STAR_COLORS)))
            color = STAR_COLORS[idx]
            # 少量偏暖 / 偏蓝的恒星色
            h = self._hash(cx * 7 + 13, cy * 11 + 5)
            if h > 0.86:
                color = tuple(min(255, int(c * 0.55 + w * 0.45))
                              for c, w in zip(color, (255, 214, 170)))
            elif h < 0.10:
                color = tuple(min(255, int(c * 0.5 + b * 0.5))
                              for c, b in zip(color, (150, 190, 255)))
            # 银河核心偏暖
            bw = min(1.0, self._band(cx * 2, cy * 4) * 1.8)
            if bw > 0.15:
                color = tuple(int(color[i] * (1 - bw * 0.5) + BAND_TINT[i] * bw * 0.5)
                              for i in range(3))
        return (chr(0x2800 + bits), color, self.bg[cy][cx])


def sgr(fg, bg):
    parts = []
    if fg is not None:
        parts.append('38;2;%d;%d;%d' % fg)
    if bg is not None:
        parts.append('48;2;%d;%d;%d' % bg)
    return '\x1b[0;' + ';'.join(parts) + 'm' if parts else '\x1b[0m'


class Terminal:
    def __init__(self, scene):
        self.s = scene
        self.prev = None

    def full(self):
        cells = self.s.render()
        out = ['\x1b[?25l\x1b[2J']
        for y, row in enumerate(cells):
            x = 0
            while x < len(row):
                a = sgr(row[x][1], row[x][2])
                run = [row[x][0]]
                x += 1
                while x < len(row) and sgr(row[x][1], row[x][2]) == a:
                    run.append(row[x][0])
                    x += 1
                out.append('\x1b[%d;%dH%s%s' % (y + 1, x - len(run) + 1, a, ''.join(run)))
        self.prev = cells
        return ''.join(out)

    def rows(self, first, last):
        """只重画 [first, last] 行，用来擦掉 getty/login 这类外部写入。"""
        cells = self.s.render()
        out = []
        for y in range(first, min(last, len(cells) - 1) + 1):
            row = cells[y]
            x = 0
            while x < len(row):
                a = sgr(row[x][1], row[x][2])
                run = [row[x][0]]
                x += 1
                while x < len(row) and sgr(row[x][1], row[x][2]) == a:
                    run.append(row[x][0])
                    x += 1
                out.append('\x1b[%d;%dH%s%s' % (y + 1, x - len(run) + 1, a, ''.join(run)))
        self.prev = cells
        return ''.join(out)

    def diff(self):
        cells = self.s.render()
        out = []
        for y, row in enumerate(cells):
            prev = self.prev[y]
            attr, run, run_x = None, [], 0
            for x, c in enumerate(row):
                if c == prev[x]:
                    if run:
                        out.append('\x1b[%d;%dH%s%s' % (y + 1, run_x + 1, attr, ''.join(run)))
                        run = []
                    continue
                want = sgr(c[1], c[2])
                if run and want != attr:
                    out.append('\x1b[%d;%dH%s%s' % (y + 1, run_x + 1, attr, ''.join(run)))
                    run = []
                if not run:
                    run_x, attr = x, want
                run.append(c[0])
            if run:
                out.append('\x1b[%d;%dH%s%s' % (y + 1, run_x + 1, attr, ''.join(run)))
        self.prev = cells
        return ''.join(out)


def step(s, dt):
    scale = max(0.5, s.w / 120)
    s.relight(max(1, int(4 * scale)))
    s.step_beacon(dt)
    s.step_shoot(dt)


def write_cast(frames, w, h, path):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps({'version': 2, 'width': w, 'height': h, 'timestamp': 0,
                            'env': {'TERM': 'xterm-256color'}}, ensure_ascii=False) + '\n')
        for t, d in frames:
            f.write(json.dumps([t, 'o', d], ensure_ascii=False) + '\n')


def render_png(cells, path, font_path, cell_w=16, cell_h=30):
    from PIL import Image, ImageDraw, ImageFont
    h, w = len(cells), len(cells[0])
    img = Image.new('RGB', (w * cell_w, h * cell_h), (0, 0, 0))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_path, int(cell_h * 0.88))
    for y, row in enumerate(cells):
        for x, (ch, fg, bg) in enumerate(row):
            if bg is not None:
                d.rectangle([x * cell_w, y * cell_h, (x + 1) * cell_w, (y + 1) * cell_h], fill=bg)
            if fg is not None and ch != ' ':
                d.text((x * cell_w, y * cell_h - cell_h * 0.10), ch, font=font, fill=fg)
    img.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--width', type=int, default=120)
    ap.add_argument('--height', type=int, default=40)
    ap.add_argument('--duration', type=float, default=60.0)
    ap.add_argument('--fps', type=int, default=15)
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--theme', choices=list(THEMES), default='blue')
    ap.add_argument('--cast')
    ap.add_argument('--png')
    ap.add_argument('--gif')
    ap.add_argument('--gif-seconds', type=float, default=8.0)
    ap.add_argument('--play', action='store_true')
    ap.add_argument('--font', default='/usr/share/fonts/maple/MapleMono-NF-CN-Regular.ttf')
    ap.add_argument('--cell-w', type=int, default=16)
    ap.add_argument('--cell-h', type=int, default=30)
    args = ap.parse_args()

    s = Scene(args.width, args.height, args.seed, args.theme)
    s.prefill()
    s._place_bright()
    s.wins_on = {}
    for b in s.buildings:
        for (x, y, c) in b['wins']:
            if s.rng.random() < 0.6:
                s.wins_on[(x, y)] = c

    if args.play:
        play(args, s)
        return
    t = Terminal(s)
    frames = [(0.0, t.full())]
    dt = 1.0 / args.fps
    n = int(args.duration * args.fps)
    for i in range(1, n):
        step(s, dt)
        # login 超时会周期性重印提示，每 3 秒把最下面两行重画一次
        if i % (args.fps * 3) == 0:
            s.drift_bright()
        if i in (args.fps * 2, args.fps * 5):
            frames.append((round(i * dt, 4), t.full()))
        else:
            frames.append((round(i * dt, 4), t.diff()))
    if args.cast:
        write_cast(frames, args.width, args.height, args.cast)
        print('%s: %d 帧, %.1f KiB' % (args.cast, len(frames), os.path.getsize(args.cast) / 1024))
    if args.png:
        render_png(s.render(), args.png, args.font, args.cell_w, args.cell_h)
        print(args.png)
    if args.gif:
        make_gif(args)


def make_gif(args):
    from PIL import Image, ImageDraw, ImageFont
    s = Scene(args.width, args.height, args.seed, args.theme)
    s.wins_on = {}
    for b in s.buildings:
        for (x, y, c) in b['wins']:
            if s.rng.random() < 0.6:
                s.wins_on[(x, y)] = c
    s.prefill()
    fps, cw, ch = 10, 8, 15
    dt = 1 / fps
    font = ImageFont.truetype(args.font, int(ch * 0.88))
    imgs = []
    for _ in range(int(args.gif_seconds * fps)):
        step(s, dt)
        cells = s.render()
        img = Image.new('RGB', (args.width * cw, args.height * ch), (0, 0, 0))
        d = ImageDraw.Draw(img)
        for y, row in enumerate(cells):
            for x, (g, fg, bg) in enumerate(row):
                if bg is not None:
                    d.rectangle([x * cw, y * ch, (x + 1) * cw, (y + 1) * ch], fill=bg)
                if fg is not None and g != ' ':
                    d.text((x * cw, y * ch - ch * 0.10), g, font=font, fill=fg)
        imgs.append(img)
    imgs[0].save(args.gif, save_all=True, append_images=imgs[1:],
                 duration=int(1000 / fps), loop=0, optimize=True)
    print(args.gif)


def play(args, s):
    import shutil as sh
    cols, lines = sh.get_terminal_size((120, 40))
    s2 = Scene(cols, lines - 1, args.seed, args.theme)
    s2.wins_on = {k: v for k, v in s.wins_on.items()}
    s2.prefill()
    t = Terminal(s2)
    dt = 1.0 / args.fps
    out = sys.stdout
    try:
        out.write('\x1b[?1049h\x1b[2J\x1b[?25l')
        out.write(t.full())
        out.flush()
        nxt = time.monotonic() + dt
        while True:
            step(s2, dt)
            out.write(t.diff())
            out.flush()
            now = time.monotonic()
            if nxt > now:
                time.sleep(nxt - now)
            nxt += dt
    except KeyboardInterrupt:
        pass
    finally:
        out.write('\x1b[0m\x1b[?25h\x1b[?1049l')
        out.flush()


if __name__ == '__main__':
    main()
