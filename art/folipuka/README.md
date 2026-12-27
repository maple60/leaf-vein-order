# フォリプカちゃんのドット絵

![フォリプカちゃんの6倍プレビュー](preview-6x.png)

[編集用の原稿](folipuka.aseprite)と[透過PNG](folipuka.png)はどちらも **64×64 px**。上の画像は確認用の6倍表示です。
このプロジェクトで画像生成ツールを使って作った[元のイラスト](https://github.com/maple60/leaf-vein-order/blob/8ed0e55589d959fb5980ab5d273cb6f04947440e/src/leaf_vein_order/assets/folipuka.png)を見ながら、笑顔や3枚の葉の形をドット単位で描き直しました。
[ガイドの表示枠](../../src/leaf_vein_order/widgets/assistant.py)は128×128 pxなので、原稿の1ドットが縦横それぞれ2ピクセルになります。

## Asepriteで手直しする

1. `folipuka.aseprite` を開き、タイムラインで編集するレイヤーを選びます。1フレーム、9レイヤー、インデックスカラー18色と透明色です。
2. 例えば「表情」を選び、1 pxの鉛筆で口の右端のすぐ上に1ドット足すと、口角が上がります。「尾の葉脈」を非表示にすると、葉の形だけでシルエットを確認できます。
3. 全レイヤーを表示し、ズームを200%にして笑顔と葉脈を確認します。原稿を保存したら、**File → Export** から `folipuka.png` を100%で書き出します。余白は切り取らず、四隅の透明を維持します。

## アプリに反映する

リポジトリのルートで次を実行すると、保存した原稿から等倍のPNGと6倍のプレビューを書き出し、[ガイド用の画像](../../src/leaf_vein_order/assets/folipuka.png)を等倍のPNGで更新できます。WindowsのPowerShellとAseprite 1.3.18.6で確認しました。

```powershell
$ase = 'C:\Program Files\Aseprite\Aseprite.exe'
$art = 'art/folipuka'
& $ase -b "$art/folipuka.aseprite" --save-as "$art/folipuka.png" --scale 6 --save-as "$art/preview-6x.png" | Out-String
Copy-Item -LiteralPath "$art/folipuka.png" -Destination 'src/leaf_vein_order/assets/folipuka.png'
```

このリポジトリからアプリを起動し直し、「ガイドを表示」をオンにします。ドットがにじまず、体をドラッグすると吹き出しが一緒に動き、透明な余白からは背後のキャンバスを操作できることを確認します。
ガイドの動作テストは `uv run pytest -q tests/test_folipuka.py tests/test_widget_assistant.py` で実行できます。

## 初稿を再現する

[folipuka.lua](folipuka.lua) に初稿の配色とドットの配置を記録しています。各 `draw` の左上座標から、1文字につき1ドット描きます。`.` は透明、`m` は体のミント色です。元画像や外部サービスは不要です。Asepriteで加えた修正はLuaに反映されないため、初稿は別の場所に出力します。

```powershell
$ase = 'C:\Program Files\Aseprite\Aseprite.exe'
$art = 'art/folipuka'
New-Item -ItemType Directory -Force .tmp | Out-Null
& $ase -b --script-param output=.tmp/folipuka-initial.aseprite --script "$art/folipuka.lua" | Out-String
& $ase -b .tmp/folipuka-initial.aseprite --save-as .tmp/folipuka-initial.png --scale 2 --save-as .tmp/folipuka-2x.png | Out-String
Get-FileHash "$art/folipuka.png", .tmp/folipuka-initial.png
```

初稿のままなら同じ環境で2つのハッシュが一致します。`.tmp/folipuka-2x.png` はガイドと同じ128×128 pxです。
