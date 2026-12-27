-- フォリプカちゃんの初稿を Aseprite で描く。実行例は README.md を参照。
-- draw の座標は左上が (0, 0)。1 文字が 1 ドットで、"." は透明。
local sprite = Sprite(64, 64, ColorMode.INDEXED)
local colors = {
  -- 1–3    輪郭と顔
  { "#", 0x0c3b33 },
  { "x", 0x0a2d30 },
  { "d", 0x1c665a },
  -- 4–9    背中、胸びれ、光
  { "s", 0x389b83 },
  { "t", 0x53b897 },
  { "m", 0x70cda9 },
  { "l", 0x93e2b6 },
  { "h", 0xc6f5c4 },
  { "w", 0xf4ffe8 },
  -- 10–12  おなか
  { "B", 0x85d7a0 },
  { "C", 0xb9edb5 },
  { "W", 0xe1fbd3 },
  -- 13–18  葉と葉脈
  { "f", 0x226342 },
  { "g", 0x418c3a },
  { "a", 0x61ae32 },
  { "b", 0x94ce3e },
  { "c", 0xcbef6a },
  { "v", 0xe8fc88 },
}

local palette = Palette(#colors + 1)
palette:setColor(0, Color{ r=0, g=0, b=0, a=0 })
local index = {}
for i, swatch in ipairs(colors) do
  local rgb = swatch[2]
  index[swatch[1]] = i
  palette:setColor(i, Color{ r=rgb >> 16, g=(rgb >> 8) & 255, b=rgb & 255 })
end
sprite:setPalette(palette)
sprite.transparentColor = 0

local blank = sprite.layers[1]
local function draw(name, x, y, pixels)
  local layer = sprite:newLayer()
  layer.name = name
  local image = Image(sprite.spec)
  for line in pixels:gmatch("%S+") do
    for i = 1, #line do
      local mark = line:sub(i, i)
      if mark ~= "." then
        local color = assert(index[mark], "Unknown color in " .. name .. " (" .. mark .. ")")
        image:drawPixel(x + i - 1, y, color)
      end
    end
    y = y + 1
  end
  -- 移動ツールで各パーツを扱いやすいように、セルの透明な余白を除く。
  local bounds = image:shrinkBounds()
  sprite:newCel(layer, 1, Image(image, bounds), Point(bounds.x, bounds.y))
end

-- 奥から手前の順に重ねる。
draw("奥の胸びれ", 5, 33, [[
....###
...#ttt##
..#ttttss#
.#ttttsss#
.#tttssss#
#tttssss#
#ttssss#
#tssss#
#ssss#
#ss##
.##
]])

draw("背びれの葉", 21, 6, [[
........###
.....###ccc#
...##ccbbvb#
..#bbbaavab#
.#bbacavaag#
.#baacvaag#
#baaavcccg#
#aaavaaaag#
#aavaaaag#
.#gaaaag#
..##ggg#
....###
]])

draw("からだ", 1, 12, [[
.............#######
..........###lllllll###
........##llhhhhllllllt##
.......#llhhlllllmmmmmtts##
......#lllllmmmmmmmmmmmmtts#
.....#llmmmmmmmmmmmmmmmmmmtt#
.....#lmmmmmmmmmmmmmmmmmmmmtt#
....#lmmmmmmmmmmmmmmmmmmmmmmtt#
....#lmmmmmmmmmmmmmmmmmmmmmmmtt#
...#lmmmmmmmmmmmmmmmmmmmmmmmmtt#
...#lmmmmmmmmmmmmmmmmmmmmmmmmmtt#
...#lmmmmmmmmmmmmmmmmmmmmmmmmmtt#
...#lmmmmmmmmmmmmmmmmmmmmmmmmmmtt#
.##lllmmmmmmmmmmmmmmmmmmmmmmmmmtt#
#lhllmmmmmmmmmmmmmmmmmmmmmmmmmmtt#
#llmmmmmmmmmmmmmmmmmmmmmmmmmmmmmtt#
#lmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmtt#
.#mmmmmmmmmmmmmmmmmmmmmmmmmmmmmmtt#
..##mmmmmmmmmmmmmmmmmmmmmmmmmmmmtt#
....##mmmmmmmmmmmmmmmmmmmmmmmmmmmtt#
......##mmmmmmmmmmmmmmmmmmmmmmmmmtt#
........##mmmmmmmmmmmmmmmmmmmmmmmtt#
..........#mmmmmmmmmmmmmmmmmmmmmmtt#
...........#mmmmmmmmmmmmmmmmmmmmmtt#
............#mmmmmmmmmmmmmmmmmmmmmtt#........##
............#mmmmmmmmmmmmmmmmmmmmmtt#.......#mm#
.............#mmmmmmmmmmmmmmmmmmmmtt#.......#mm#
.............#mmmmmmmmmmmmmmmmmmmmmtt#.....#sml#
..............#mmmmmmmmmmmmmmmmmmmmmtt#...#sml#
..............#mmmmmmmmmmmmmmmmmmmmmmtt###smml#
...............#mmmmmmmmmsssttttmmmmmmmmmttmll#
...............#mmmmmmmmmssssstttttmmmmmmttml#
................#mmmmmmmmsssssssstttttttttml#
.................#mmmmmmmssssssssssssttttml#
..................#mmmmmmmsssssssssssssttl#
...................#mmmmmmssssssssssssssl#
....................#mmmmmmmsssssssssssl#
.....................##mmmmmmmmmmmmmmm##
.......................##mmmmmmmmmmm##
.........................##mmmmmmm##
...........................#######
]])

draw("おなか", 2, 28, [[
WWWWW
.WWWWWWWWWWW
...WWWWWWWWWWW
.....WWWWWWWWWWW
.......CCWWWWWWWW
.........CCWWWWWWW
..........BCCWWWWWW
...........BCCWWWWWW
............BCCWWWWW
............BCCWWWWWW
.............BCCWWWWW
.............BCCWWWWWW.......................W
..............BCCWWWWW......................W
..............BCCWWWWWW.....................W
...............BCCWWWWWW...................WC
...............BCCWWWWWWW.................WC
................BCCWWWWWWW..............WWC
.................BCCWWWWWWW...........WWWC
..................BCCWWWWWWWWW....WWWWWWC
...................BCCWWWWWWWWWWWWWWWWCC
....................BBCCWWWWWWWWWWWWCCB
......................BCCCWWWWWWWWCCC
........................BCCCCWWWCCC
..........................BBCCCCB
]])

draw("尾びれの葉", 36, 19, [[
##
#c##....................###
#ccb###..............###cc#
#cbbbbb##.........###ccbbb#
#bbbaabbb#......##ccbbbbb#
#bbaaaaaab#....#ccbbbbbaa#
.#baaaaaaab#..#cbbbaaaaaa#
.#baaaaaaaa#.#cbbbaaaaaag#
.#aaaaaaaaag#bbbbaaaaaaag#
..#aaaaaaagf#bbbaaaaaaaag#
..#gaaaaaagf#bbaaaaaaaag#
...#gaaaaagf#baaaaaaaagg#
....#ggaaaggbaaaaaaaagg#
.....##gaaggbaaaaaaagg#
.......#ggggbaaaaaagg#
........#gggaaaaagg##
.........#gbaaggg##
.........#gaag###
.........#tgg#
.........#sl#
]])

draw("尾の葉脈", 38, 22, [[
v
.v.c................v
..vc.............c.v
...v.............cv
.cccv.c..........v
.....vc......c..v...c
......v......c.vcccc
...ccccv.....cv
........v....v...c
.....cccv...vcccc
.........v.v
.........vv
.........vcccc
.........v
.........v
.........v
]])

draw("手前の胸びれ", 20, 32, [[
...ttt
#....ts
#mmmmmts
#mmmmmmm#
.#lmmmmmm#
.#lmmmmmmt#
..#mmmmmmmt#
..#tmmmmmmt#
...#tmmmmtt#
....#ttmmtt#
.....##tts#
.......###
]])

draw("光とほっぺ", 11, 14, [[
....hww
.ww
ww
.
.
.
..............ww
...............hwh
................hh
.
..................wh
..................hh
...................h
.
........hww.........h
.........hh..........h
.
.
......................h
]])

draw("表情", 6, 18, [[
...xx
..x
...........xx
..xx.........x
.xwx
.xxx......xx
.xdx.....xxwx
..x......xxxx
.........xddx
..........xx
x....xx
.xxxx
]])

sprite:deleteLayer(blank)
if app.params.output then
  sprite:saveAs(app.params.output)
else
  app.refresh()
end
