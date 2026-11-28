-- 星夜 · 移植自 星夜动画/star_night_braille.py（blue 主题）
-- Ly >= 1.5.0 LuaJIT 动画：盲文星空 + 平滑银河 + 城市 + 流星
-- 结构严格对照原生成器：sky/bg 预计算、dot 场、亮星层（视差）、楼群/窗/航空灯、流星拖尾

local W, H = ly.width, ly.height
local DW, DH = W * 2, H * 4

local floor, min, max, exp, abs, sqrt = math.floor, math.min, math.max, math.exp, math.abs, math.sqrt
local sin, cos = math.sin, math.cos
local random = math.random

-- ---------- 主题（blue） ----------
local TH = {
    top = { 10, 20, 54 }, mid = { 34, 52, 108 }, hor = { 22, 30, 50 },
    glow = { 70, 34, 30 },
    wall = { 7, 7, 13 }, wall_far = { 13, 13, 22 },
    m_head = { 255, 255, 255 }, m_tail = { 255, 190, 120 },
}
local STAR_COLORS = {
    { 120, 132, 170 }, { 150, 162, 200 }, { 185, 196, 225 },
    { 215, 222, 245 }, { 248, 250, 255 },
}
local BAND_TINT = { 232, 226, 214 }
local WINDOW_COLORS = {
    { 255, 236, 200 }, { 255, 214, 160 }, { 246, 236, 214 }, { 232, 226, 210 },
}
local ROOF = { 62, 70, 100 }
local BEACON = { 255, 70, 50 }
local ANTENNA = { 70, 75, 95 }

-- 盲文点位：DOT_BITS[dx+1][dy+1]
local DOT_BITS = {
    { 0x01, 0x02, 0x04, 0x40 },
    { 0x08, 0x10, 0x20, 0x80 },
}

-- ---------- 噪声 ----------
local function hash(x, y)
    local n = bit.tobit(x * 374761393 + y * 668265263)
    n = bit.bxor(n, bit.rshift(n, 13))
    n = bit.tobit(n * 1274126177)
    n = bit.bxor(n, bit.rshift(n, 16))
    return bit.band(n, 0x7fffffff) / 2147483648
end

local function sm(t) return t * t * (3 - 2 * t) end

local function noise(x, y)
    local xi, yi = floor(x), floor(y)
    local xf, yf = x - xi, y - yi
    local u, v = sm(xf), sm(yf)
    local a, b = hash(xi, yi), hash(xi + 1, yi)
    local c, d = hash(xi, yi + 1), hash(xi + 1, yi + 1)
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v
end

local function mix(a, b, k)
    return {
        floor(a[1] + (b[1] - a[1]) * k),
        floor(a[2] + (b[2] - a[2]) * k),
        floor(a[3] + (b[3] - a[3]) * k),
    }
end

local function clampc(c)
    return { max(0, min(255, c[1])), max(0, min(255, c[2])), max(0, min(255, c[3])) }
end

-- ---------- 天空 ----------
local sky = {}
do
    local top, mid, hor, glow = TH.top, TH.mid, TH.hor, TH.glow
    for y = 0, DH - 1 do
        local t = y / max(1, DH - 1)
        local r, g, b
        if t < 0.6 then
            local k = (t / 0.6) ^ 1.4
            r = top[1] + (mid[1] - top[1]) * k
            g = top[2] + (mid[2] - top[2]) * k
            b = top[3] + (mid[3] - top[3]) * k
        else
            local k = (t - 0.6) / 0.4
            r = mid[1] + (hor[1] - mid[1]) * k
            g = mid[2] + (hor[2] - mid[2]) * k
            b = mid[3] + (hor[3] - mid[3]) * k
        end
        local gl = max(0, (t - 0.62) / 0.38)
        r = r + floor(glow[1] * gl ^ 2.2)
        g = g + floor(glow[2] * gl ^ 2.4)
        b = b + floor(glow[3] * gl ^ 2.6)
        sky[y] = clampc({ floor(r), floor(g), floor(b) })
    end
end

local function band_y(x)
    local xr = x / max(1, DW - 1)
    return DH * (0.50 - 0.42 * (xr ^ 1.5))
end

local function band(x, y)
    local dy = y - band_y(x)
    local b = exp(-(dy * dy) / (2 * (DH * 0.115) ^ 2))
    local big = noise(x * 0.07 + 3.0, y * 0.11 + 9.0)
    local fine = noise(x * 0.42 + 21.0, y * 0.62 + 4.0)
    return b * (0.10 + 0.75 * big) * (0.5 + 0.6 * fine)
end

local function band_smooth(x, y)
    local dy = y - band_y(x)
    local b = exp(-(dy * dy) / (2 * (DH * 0.085) ^ 2))
    local big = noise(x * 0.05 + 3.0, y * 0.08 + 9.0)
    return b * (0.45 + 0.55 * big)
end

-- ---------- 城市 ----------
local buildings = {}
local beacon = nil
do
    local max_h = floor(H * 0.24)
    local nf = max(5, floor(W / 20))
    for _ = 1, nf do
        local bw = random(6, max(10, floor(W / 8)))
        local bh = floor((random() ^ 1.2) * H * 0.11) + 2
        local x0 = random(0, max(0, W - bw - 1))
        buildings[#buildings + 1] = {
            x0 = x0, x1 = min(W, x0 + bw), top = H - bh, far = true, wins = {},
        }
    end
    local tallest = nil
    local nn = max(7, floor(W / 11))
    for _ = 1, nn do
        local bw = random(5, max(8, floor(W / 9)))
        local bh = floor((random() ^ 1.35) * max_h) + 3
        local x0 = random(0, max(0, W - bw - 1))
        local b = { x0 = x0, x1 = min(W, x0 + bw), top = H - bh, far = false, wins = {} }
        buildings[#buildings + 1] = b
        if not tallest or b.top < tallest.top then tallest = b end
    end
    for _, b in ipairs(buildings) do
        local cols = {}
        local x = b.x0 + 1
        while x <= b.x1 - 2 do
            cols[#cols + 1] = x
            x = x + 2
        end
        if #cols == 0 then cols = { b.x0 } end
        local y = b.top + 2
        while y <= H - 2 do
            for _, cx in ipairs(cols) do
                if random() < 0.8 then
                    b.wins[#b.wins + 1] = {
                        x = cx, y = y, c = WINDOW_COLORS[random(1, #WINDOW_COLORS)],
                    }
                end
            end
            y = y + 2
        end
    end
    if tallest then
        local bx = floor((tallest.x0 + tallest.x1) / 2)
        beacon = { x = bx, y = tallest.top, on = false, t = 0, period = 1.7 }
        tallest.antenna = { bx, max(0, tallest.top - 5) }
    end
end

local function in_building(cx, cy)
    for _, b in ipairs(buildings) do
        if cx >= b.x0 and cx < b.x1 and cy >= b.top then return true end
    end
    return false
end

-- ---------- 每格信息预计算 ----------
local cell_bg = {}      -- [cy*W+cx] = {r,g,b}
local cell_wall = {}    -- [key] = true（楼体格子）
local cell_roof = {}    -- [key] = true
local cell_antenna = {} -- [key] = true
local band_cell = {}    -- [key] = band(cx*2, cy*4)

do
    for cy = 0, H - 1 do
        local base = sky[min(DH - 1, cy * 4 + 2)]
        for cx = 0, W - 1 do
            local key = cy * W + cx
            band_cell[key] = band(cx * 2, cy * 4)
            local g = 0.0
            for dy = 0, 3 do
                for dx = 0, 1 do
                    g = g + band_smooth(cx * 2 + dx, cy * 4 + dy)
                end
            end
            g = min(1.0, g / 8 * 1.5)
            local d = floor((hash(cx, cy) - 0.5) * 6)
            local gg = g ^ 1.5
            local r = base[1] + floor(42 * gg) + d
            local g2 = base[2] + floor(30 * gg) + d
            local b2 = base[3] + floor(38 * gg) + d
            cell_bg[key] = clampc({ r, g2, b2 })
        end
    end
end

-- 楼体格子：背景换墙色；楼顶/天线打标
do
    for _, b in ipairs(buildings) do
        local wall = b.far and TH.wall_far or TH.wall
        for cy = b.top, H - 1 do
            for cx = b.x0, b.x1 - 1 do
                local key = cy * W + cx
                cell_wall[key] = true
                cell_bg[key] = wall
                if cy == b.top then cell_roof[key] = true end
            end
        end
        if b.antenna then
            local ax, ay = b.antenna[1], b.antenna[2]
            for cy = ay, b.top - 1 do
                local key = cy * W + ax
                cell_antenna[key] = true
                cell_bg[key] = TH.wall
            end
        end
    end
end

-- ---------- 星点场 ----------
local dots = {}
for y = 0, DH - 1 do
    dots[y] = {}
end

-- 先把楼体范围清空（与 Python 的 _paint_walls 对应）
do
    for _, b in ipairs(buildings) do
        for cy = b.top, H - 1 do
            for cx = b.x0, b.x1 - 1 do
                for dy = 0, 3 do
                    for dx = 0, 1 do
                        dots[cy * 4 + dy][cx * 2 + dx] = nil
                    end
                end
            end
        end
        if b.antenna then
            local ax, ay = b.antenna[1], b.antenna[2]
            for cy = ay, b.top - 1 do
                for dy = 0, 3 do
                    if cy * 4 + dy >= 0 and cy * 4 + dy < DH then
                        for dx = 0, 1 do
                            dots[cy * 4 + dy][ax * 2 + dx] = nil
                        end
                    end
                end
            end
        end
    end
end

-- 预铺：场星 + 银河带，同一个概率场
for y = 0, DH - 1 do
    local t = y / max(1, DH - 4)
    local fall = max(0, 1 - t) ^ 1.2
    local row = dots[y]
    for x = 0, DW - 1 do
        if not in_building(floor(x / 2), floor(y / 4)) then
            local bv = band(x, y)
            local p = 0.006 * fall + 0.30 * max(0, bv - 0.20)
            if random() < p then
                local v = random() ^ 2.0
                if bv > 0.22 then v = v * 0.55 end
                row[x] = v
            end
        end
    end
end

-- ---------- 亮星层（字形 + 缓慢视差） ----------
local bright = {}
local function place_bright()
    for cy = 0, H - 3 do
        local t = cy / max(1, H - 3)
        for cx = 0, W - 1 do
            if not in_building(cx, cy) then
                local p = 0.16 * (1 - t) ^ 1.3 + 0.03 * (1 - band_cell[cy * W + cx])
                if random() < p then
                    local b = random() ^ 2.6
                    local g
                    if b < 0.65 then g = 0xB7
                    elseif b < 0.88 then g = 0x2022
                    else g = 0x2A end
                    local idx = min(5, 1 + floor(b * 4))
                    bright[cy * W + cx] = { g = g, c = STAR_COLORS[idx] }
                end
            end
        end
    end
end
place_bright()

local function drift_bright()
    local nb = {}
    for key, v in pairs(bright) do
        local cx = key % W
        local cy = floor(key / W)
        local nx = (cx + 1) % W
        if not in_building(nx, cy) then
            nb[cy * W + nx] = v
        end
    end
    bright = nb
end

-- ---------- 窗户点亮 ----------
local wins_on = {}
for _, b in ipairs(buildings) do
    for _, w in ipairs(b.wins) do
        if random() < 0.6 then wins_on[w.y * W + w.x] = w.c end
    end
end

-- ---------- 动画状态 ----------
local beacon_t = 0
local shoot = nil
local shoot_timer = 5 + random() * 9
local last = ly.clock()
local bright_t = 0

local function relight(n)
    if #buildings == 0 then return end
    for _ = 1, n do
        local b = buildings[random(1, #buildings)]
        if #b.wins > 0 then
            local w = b.wins[random(1, #b.wins)]
            wins_on[w.y * W + w.x] = w.c
        end
    end
end

local function step_shoot(dt)
    if not shoot then
        shoot_timer = shoot_timer - dt
        if shoot_timer <= 0 then
            local sx = random(0, DW - 1)
            local sy = floor((random() ^ 2) * DH * 0.5)
            local dir = (random(0, 1) == 0) and 1 or -1
            local ang = (0.5 + random() * 0.7) * dir
            shoot = {
                x = sx, y = sy,
                vx = cos(ang) * (30 + random() * 30),
                vy = abs(sin(ang)) * (18 + random() * 22),
                life = 0.8 + random() * 0.8,
                trail = {},
            }
            shoot_timer = 3 + random() * 5
        end
        return
    end
    local s = shoot
    s.life = s.life - dt
    local nx, ny = s.x + s.vx * dt, s.y + s.vy * dt
    if nx >= 0 and nx < DW and ny >= 0 and ny < DH and s.life > 0 then
        s.x, s.y = nx, ny
        local cx, cy = floor(nx / 2), floor(ny / 4)
        local tail = s.trail[#s.trail]
        if not tail or tail.x ~= cx or tail.y ~= cy then
            s.trail[#s.trail + 1] = { x = cx, y = cy }
            while #s.trail > 20 do table.remove(s.trail, 1) end
        end
    else
        shoot = nil
    end
end

local function step(dt)
    relight(max(1, floor(dt * 60)))
    beacon_t = beacon_t + dt
    if beacon_t >= beacon.period then
        beacon_t = beacon_t - beacon.period
        beacon.on = not beacon.on
    end
    step_shoot(dt)
    bright_t = bright_t + dt
    if bright_t >= 3.0 then
        bright_t = bright_t - 3.0
        drift_bright()
    end
end

-- ---------- 绘制 ----------
local function put(x, y, ch, fg, bg)
    ly.putCell(ch,
        fg[1] * 65536 + fg[2] * 256 + fg[3],
        bg[1] * 65536 + bg[2] * 256 + bg[3],
        x, y)
end

function draw()
    local now = ly.clock()
    local dt = (now - last) / 1000000
    last = now
    if dt > 0.2 then dt = 0.2 end
    step(dt)

    -- 流星格
    local met = nil
    if shoot and #shoot.trail > 0 then
        met = {}
        local n = #shoot.trail
        local slash = (shoot.vx > 0) and 0x5C or 0x2F
        for i, cell in ipairs(shoot.trail) do
            local k = (i / n) ^ 1.3
            local col = mix(TH.m_tail, TH.m_head, k)
            if i == n then
                met[cell.y * W + cell.x] = { g = 0x2A, c = TH.m_head }
            else
                met[cell.y * W + cell.x] = { g = slash, c = col }
            end
        end
    end

    for cy = 0, H - 1 do
        local rowkey = cy * W
        for cx = 0, W - 1 do
            local key = rowkey + cx
            local bg = cell_bg[key]

            if cell_wall[key] then
                local ch, fg
                local wc = wins_on[key]
                if wc then
                    ch, fg = 0x25AA, wc
                elseif beacon.on and cx == beacon.x and cy == beacon.y then
                    ch, fg = 0x25CF, BEACON
                elseif cell_roof[key] then
                    ch, fg = 0x2500, ROOF
                elseif cell_antenna[key] then
                    ch, fg = 0x2502, ANTENNA
                else
                    ch, fg = 0x20, bg
                end
                put(cx, cy, ch, fg, bg)
            else
                local m = met and met[key]
                if m then
                    put(cx, cy, m.g, m.c, bg)
                else
                    local star = bright[key]
                    if star then
                        put(cx, cy, star.g, star.c, bg)
                    else
                        local bits = 0
                        local best = 0.0
                        local by = cy * 4
                        local bx = cx * 2
                        for dy = 0, 3 do
                            local row = dots[by + dy]
                            local v = row[bx]
                            if v then
                                bits = bit.bor(bits, DOT_BITS[1][dy + 1])
                                if v > best then best = v end
                            end
                            v = row[bx + 1]
                            if v then
                                bits = bit.bor(bits, DOT_BITS[2][dy + 1])
                                if v > best then best = v end
                            end
                        end
                        if bits == 0 then
                            put(cx, cy, 0x20, bg, bg)
                        else
                            local idx = min(5, floor(best * 5) + 1)
                            local col = STAR_COLORS[idx]
                            local h = hash(cx * 7 + 13, cy * 11 + 5)
                            if h > 0.86 then
                                col = mix(col, { 255, 214, 170 }, 0.45)
                            elseif h < 0.10 then
                                col = mix(col, { 150, 190, 255 }, 0.5)
                            end
                            local bw = min(1.0, band_cell[key] * 1.8)
                            if bw > 0.15 then
                                col = mix(col, BAND_TINT, bw * 0.5)
                            end
                            put(cx, cy, 0x2800 + bits, col, bg)
                        end
                    end
                end
            end
        end
    end
end
