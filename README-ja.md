# LeafVeinOrder

![GitHub License](https://img.shields.io/github/license/maple60/leaf-vein-order)
![GitHub Release](https://img.shields.io/github/v/release/maple60/leaf-vein-order)
[![Tests](https://github.com/maple60/leaf-vein-order/actions/workflows/tests.yml/badge.svg)](https://github.com/maple60/leaf-vein-order/actions/workflows/tests.yml)
[![Build standalone app (Windows/macOS/Linux)](https://github.com/maple60/leaf-vein-order/actions/workflows/release-standalone.yml/badge.svg)](https://github.com/maple60/leaf-vein-order/actions/workflows/release-standalone.yml)
[![Build and deploy documentation (GitHub Pages)](https://github.com/maple60/leaf-vein-order/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/maple60/leaf-vein-order/actions/workflows/deploy-pages.yml)

[English](README.md) | **日本語**

**ドキュメント:** [日本語](https://maple60.github.io/leaf-vein-order/ja/) | [English](https://maple60.github.io/leaf-vein-order/)

透明化した葉のスキャン画像から、**次数別の葉脈長と VLA (vein length per area)** を測る
[**napari**](https://napari.org/stable/) プラグインです。
スケール校正から出力までのすべての工程を1つのドックウィジェットで行い、
出力には再現や作業の再開に必要なパラメータと手修正の記録が残ります。

![napari で動く Leaf Vein Order。透明化したコナラの葉で、1次脈（橙）と2次脈（青）をそれぞれ2点のクリックで追跡したところ](docs/images/user-guide/ja/06_vein_orders.png)

<sub>標本 T0138（*Quercus serrata*）、国立科学博物館葉脈標本データベース（CC BY 4.0）。
詳しくは [docs/images/sample](docs/images/sample/README.md) を参照してください。</sub>

## 主な機能

- **スケール校正**: DPI、µm/px、mm/px、またはスケールバーに沿って引いた線から校正します。
  表示用のスケールバーで、定規と見比べて確認できます。
- **矩形または多角形の ROI**: 葉の周りの汚れやゴミを解析範囲から外せます。
- **2段階の Otsu によるマスク**: 1回目で葉身の候補を作り、手で直して確定します。
  2回目は確定した葉身の内側で葉脈を抽出します。
- **半自動の次数振り分け**: 1次脈・2次脈の基部と先端をクリックすると、葉脈の骨格に沿った
  経路をプレビューでき、確定すると脈幅で塗られます。3次脈は Scoffoni & Sack のプロトコルに
  従い、大きさ（mm）を固定した正方形の標本矩形の中だけ手で塗ります。修正も手で塗ります。
- **次数別の出力**: 1次、2次、3次、1次+2次、1〜3次それぞれの総延長と VLA (mm mm⁻²) を
  (3次の VLA は標本矩形から、プロトコルの2次脈の補正をして求めます)、
  次数ラベル、マスク、QC 画像、骨格の枝テーブル、処理メタデータ
  (元画像のチェックサム、校正、閾値、手修正、ソフトウェアのバージョン) とともに保存します。
- **主要脈までの距離**: 葉縁と葉肉から、計測した1次・2次脈の中心線までの直線距離を、
  要約統計と葉縁の点ごとの表で出力します。
- **作業の再開**: 途中まで塗った解析を、出力フォルダから再開できます。
- **ステップごとの案内**: 次に押すとよい操作が強調され、案内キャラクターが説明します。

## インストール

| 方法 | 内容 | 向いている人 |
| --- | --- | --- |
| **スタンドアロン版** | Windows、macOS（Apple シリコン）、Linux 用のビルド。Python は不要 | 一般の利用者 |
| **napari プラグイン** | napari の入った既存の Python 環境に追加 | napari の利用者 |
| **ソースから** | `uv.lock` から環境を再現 | 開発者 |

### 1. スタンドアロン版

[Releases ページ](https://github.com/maple60/leaf-vein-order/releases) から使っている OS 用の
アーカイブをダウンロードして展開し、`LeafVeinOrder` (Windows では `LeafVeinOrder.exe`) を実行します。
出力はアプリと同じフォルダの `output/` に保存されます。そこに書き込めない場合は
`Documents/LeafVeinOrder/output/` に保存されます。

> [!WARNING]
> macOS では、初回起動時にアプリがブロックされることがあります。その場合はターミナルで次を実行し、
> もう一度開いてください。パスはダウンロードしたアプリの場所に置き換えてください。
>
> ```bash
> /usr/bin/xattr -dr com.apple.quarantine ~/path/to/LeafVeinOrder
> ```

### 2. napari プラグイン

Python 3.12 以上が必要です。

```bash
pip install "napari[pyqt6]"
pip install "leaf-vein-order @ git+https://github.com/maple60/leaf-vein-order.git"
```

`leaf-vein-order` で起動するか、`napari` を起動して
`Plugins > Leaf Vein Order > Leaf Vein Order` から開きます。

### 3. ソースから

[uv](https://docs.astral.sh/uv/) を使います。

```bash
git clone https://github.com/maple60/leaf-vein-order.git
cd leaf-vein-order
uv sync
uv run leaf-vein-order
```

## 使い方

透明化した葉のスキャン画像を開き (File > Open またはドラッグ&ドロップ)、
ドックに並んだ7つのステップを順に進めます。

1. **Image & scale**: スキャン解像度を入力 (またはスケールバーに沿って線を引く) し、適用します。
2. **ROI**: 葉を矩形か多角形で1つ囲み、`Add ROI` を押します。
3. **Leaf mask**: `Apply Gaussian`、`Apply Otsu` のあと葉身を直し、`Confirm Leaf & Extract Veins` を押します。
4. **Vein mask**: 閾値を調整し、塗り・消しで直します。必要なら `Clean Vein Mask` を使います。
5. **Paint vein orders**: `Create Order Labels` のあと、1次脈・2次脈を2点のクリックで1本ずつ追跡し、3次脈を塗ります。
6. **Leaf area & VLA**: 確定した葉身のマスクを使うか、外部で測った葉面積を入力します。
7. **Export**: 出力先を選び、`Export Measurements` を押します。

ガイドのメッセージは英語で始まります。日本語にするには、`Settings` セクションの一番上にある
**Guide language** で **日本語** を選びます。選んだ言語は設定ファイルに保存されます。

2次脈の脈幅を解像するため、1200 dpi 以上でのスキャンを推奨します。
詳しくはドキュメントを参照してください。

- [使い方](https://maple60.github.io/leaf-vein-order/ja/user-guide.html): 各手順、出力、再開、設定の詳細
- [スキャン手順](https://maple60.github.io/leaf-vein-order/ja/scanning-protocol.html) と [葉脈の見分け方](https://maple60.github.io/leaf-vein-order/ja/venation-guide.html)
- [アルゴリズム](https://maple60.github.io/leaf-vein-order/ja/methods/vein-tracing.html): 葉脈 mask と2点指定による追跡
- [コードの読み方](https://maple60.github.io/leaf-vein-order/ja/development/code-walkthrough.html): 各手順と、その裏で動く関数の流れ

## 引用

LeafVeinOrder を研究に使った場合は、使ったリリースのソフトウェアを引用してください。
引用情報は [`CITATION.cff`](CITATION.cff) にあり、GitHub の "Cite this repository" ボタンから
整形済みの形式で取得できます。

## 謝辞

このツールは [napari](https://napari.org/stable/)、[scikit-image](https://scikit-image.org/)、
[skan](https://skeleton-analysis.org/)、[NumPy](https://numpy.org/)、[pandas](https://pandas.pydata.org/) の上に作られています。

2点クリックによる葉脈の追跡は Bühler et al. (2015) に示された骨格に沿った live-wire の方法に、
非表示のパス追跡モードは Sack & Scoffoni (2013) の segmented line による方法に従っています。

## ライセンス

BSD 3-Clause License で配布しています。詳しくは [LICENSE](LICENSE) を参照してください。

## 参考文献

- Bühler, J., L. Rishmawi, D. Pflugfelder, G. Huber, H. Scharr, M. Hülskamp, M. Koornneef, U. Schurr, and S. Jahnke. 2015. “phenoVein—A Tool for Leaf Vein Segmentation and Analysis.” *Plant Physiology* 169 (4): 2359–2370. https://doi.org/10.1104/pp.15.00974
- Otsu, N. 1979. “A Threshold Selection Method from Gray-Level Histograms.” *IEEE Transactions on Systems, Man, and Cybernetics* 9 (1): 62–66. https://doi.org/10.1109/TSMC.1979.4310076
- Sack, L., and C. Scoffoni. 2013. “Leaf Venation: Structure, Function, Development, Evolution, Ecology and Applications in the Past, Present and Future.” *New Phytologist* 198 (4): 983–1000. https://doi.org/10.1111/nph.12253
