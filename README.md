# LeafVeinOrder

![GitHub License](https://img.shields.io/github/license/maple60/leaf-vein-order)
![GitHub Release](https://img.shields.io/github/v/release/maple60/leaf-vein-order)
[![Tests](https://github.com/maple60/leaf-vein-order/actions/workflows/tests.yml/badge.svg)](https://github.com/maple60/leaf-vein-order/actions/workflows/tests.yml)
[![Build standalone app (Windows/macOS/Linux)](https://github.com/maple60/leaf-vein-order/actions/workflows/release-standalone.yml/badge.svg)](https://github.com/maple60/leaf-vein-order/actions/workflows/release-standalone.yml)
[![Build and deploy documentation (GitHub Pages)](https://github.com/maple60/leaf-vein-order/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/maple60/leaf-vein-order/actions/workflows/deploy-pages.yml)

**English** | [日本語](README-ja.md)

**Documentation:** [English](https://maple60.github.io/leaf-vein-order/) | [日本語](https://maple60.github.io/leaf-vein-order/ja/)

A [**napari**](https://napari.org/stable/) plugin for measuring **vein length and
vein length per area (VLA) by vein order** from scans of cleared leaves.
Every step, from scale calibration to export, runs in one dock widget, and every
export records the parameters and edits needed to reproduce or resume it.

![Leaf Vein Order in napari: the 1° vein (orange) and 2° veins (blue) of a cleared Quercus serrata leaf, each traced from two clicks](docs/images/user-guide/en/06_vein_orders.png)

<sub>Specimen T0138 (*Quercus serrata*) from the Cleared Leaf Database of the
National Museum of Nature and Science, Japan (CC BY 4.0); see
[docs/images/sample](docs/images/sample/README.md).</sub>

## Key Features

- **Scale calibration** from DPI, µm/px, mm/px, or a line drawn along a scale bar,
  with a display scale bar to check the result against the ruler.
- **Rectangle or polygon ROI**, so dirt and debris around the leaf can be left out.
- **Two-step Otsu masks**: the first split proposes the leaf blade, which you edit
  and confirm; the second, inside the confirmed blade, extracts the veins.
- **Semi-automatic vein orders**: click the base and tip of a 1° or 2° vein, preview
  the width-preferring path along the vein skeleton, and confirm to paint it.
  3° veins are painted by hand inside fixed-size square sample boxes (mm),
  following the Scoffoni & Sack protocol, and corrections anywhere.
- **Per-order export**: total length and VLA (mm mm⁻²) for 1°, 2°, 3°, 1°+2°, and
  1°–3° (3° VLA from the sample boxes, with the protocol's 2° correction), with order labels, masks, a QC image, a skeleton branch table, and
  processing metadata (source checksum, calibration, thresholds, edits, versions).
- **Distance to major veins**: straight-line distance from the leaf margin and
  from the lamina to the measured 1° and 2° centrelines, as summary
  statistics and a per-point margin table.
- **Resume** an unfinished annotation from its export folder.
- **Step-by-step guidance**: the suggested next action is highlighted, and a guide
  character explains it.

## Installation

| Method | Description | Recommended for |
| --- | --- | --- |
| **Standalone app** | Ready-to-use builds for Windows, macOS (Apple silicon), and Linux. No Python required. | General users |
| **napari plugin** | Install into an existing Python environment with napari. | napari users |
| **From source** | Reproducible environment from `uv.lock`. | Developers |

### 1. Standalone app

Download the archive for your platform from the
[Releases page](https://github.com/maple60/leaf-vein-order/releases), extract it,
and run `LeafVeinOrder` (`LeafVeinOrder.exe` on Windows).
Exports are written to `output/` next to the app, or to
`Documents/LeafVeinOrder/output/` when that folder is not writable.

> [!WARNING]
> On macOS, the app may be blocked the first time it is opened. If so, run the
> following in Terminal and open it again, replacing the path with the downloaded app:
>
> ```bash
> /usr/bin/xattr -dr com.apple.quarantine ~/path/to/LeafVeinOrder
> ```

### 2. napari plugin

Python 3.12 or later is required.

```bash
pip install "napari[pyqt6]"
pip install "leaf-vein-order @ git+https://github.com/maple60/leaf-vein-order.git"
```

Start the app with `leaf-vein-order`, or start `napari` and open
`Plugins > Leaf Vein Order > Leaf Vein Order`.

### 3. From source

With [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/maple60/leaf-vein-order.git
cd leaf-vein-order
uv sync
uv run leaf-vein-order
```

## Usage

Open a scan of a cleared leaf (File > Open, or drag and drop), then follow the
seven numbered steps in the dock:

1. **Image & scale**: enter the scan resolution (or draw along a scale bar) and apply it.
2. **ROI**: draw one rectangle or polygon around the leaf and press `Add ROI`.
3. **Leaf mask**: `Apply Gaussian`, `Apply Otsu`, correct the blade, then `Confirm Leaf & Extract Veins`.
4. **Vein mask**: adjust the threshold, paint or erase, and optionally `Clean Vein Mask`.
5. **Paint vein orders**: `Create Order Labels`, trace each 1° and 2° vein from two clicks, and paint 3° veins.
6. **Leaf area & VLA**: use the confirmed leaf mask, or enter an external leaf area.
7. **Export**: choose the output folder and press `Export Measurements`.

The guide messages start in English. To switch them to Japanese, choose **日本語**
in **Guide language** at the top of the `Settings` section; the choice is saved
in the settings file.

A scan at 1200 dpi or more is recommended so that 2° vein width is resolved.
See the documentation for details:

- [User guide](https://maple60.github.io/leaf-vein-order/user-guide.html): every step, outputs, resuming, and settings
- [Scanning protocol](https://maple60.github.io/leaf-vein-order/scanning-protocol.html) and [telling veins apart](https://maple60.github.io/leaf-vein-order/venation-guide.html)
- [Algorithms](https://maple60.github.io/leaf-vein-order/methods/vein-tracing.html): the vein mask and the two-click tracing
- [Code walkthrough](https://maple60.github.io/leaf-vein-order/development/code-walkthrough.html): each step and the functions behind it

## Citation

If you use LeafVeinOrder in your work, please cite the software release you used.
Citation metadata is in [`CITATION.cff`](CITATION.cff); GitHub's
"Cite this repository" button formats it for you.

## Acknowledgements

This tool is built on [napari](https://napari.org/stable/),
[scikit-image](https://scikit-image.org/), [skan](https://skeleton-analysis.org/),
[NumPy](https://numpy.org/), and [pandas](https://pandas.pydata.org/).

The two-click vein tracing follows the skeleton-guided live-wire approach shown in
Bühler et al. (2015), and the hidden path-tracing mode follows the segmented-line
method of Sack & Scoffoni (2013).

## License

Distributed under the BSD 3-Clause License. See [LICENSE](LICENSE) for more information.

## References

- Bühler, J., L. Rishmawi, D. Pflugfelder, G. Huber, H. Scharr, M. Hülskamp, M. Koornneef, U. Schurr, and S. Jahnke. 2015. “phenoVein—A Tool for Leaf Vein Segmentation and Analysis.” *Plant Physiology* 169 (4): 2359–2370. https://doi.org/10.1104/pp.15.00974
- Otsu, N. 1979. “A Threshold Selection Method from Gray-Level Histograms.” *IEEE Transactions on Systems, Man, and Cybernetics* 9 (1): 62–66. https://doi.org/10.1109/TSMC.1979.4310076
- Sack, L., and C. Scoffoni. 2013. “Leaf Venation: Structure, Function, Development, Evolution, Ecology and Applications in the Past, Present and Future.” *New Phytologist* 198 (4): 983–1000. https://doi.org/10.1111/nph.12253
