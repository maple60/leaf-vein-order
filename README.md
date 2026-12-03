# LeafVeinOrder

napari plugin for leaf vein image workflow development.

## MVP

- Open an image with the standard napari image reader.
- Calibrate pixel size from DPI, µm/px, mm/px, or one manually drawn scale-bar
  line; uncalibrated images remain usable in pixel units.
- Automatically create a rectangle ROI Shapes layer above the image.
- Automatically switch that Shapes layer to rectangle drawing mode.
- Add or update a cropped ROI Image layer only after clicking `Add ROI`.
- Create a smoothed Image layer only after clicking `Apply Gaussian`.
- Review and edit `leaf_mask` after `Apply Otsu`; `Confirm Leaf & Extract Veins`
  measures its area and creates the vein mask inside that region.
- Clean the current mask with explicit morphology settings before manual edits.
- Create an editable order labels layer from the confirmed vein mask
  (1 primary, 2 secondary, 3 tertiary, 4 uncertain).
- Select 1° or 2°, click the endpoints of one vein, preview its course, and
  confirm to paint its width. Repeat for each vein, or undo the last trace.
- Alternatively, trace 1° and 2° veins as manual paths on the whole leaf (segmented-line method of
  Sack & Scoffoni 2013) and export their summed length and VLA. This is
  implemented but hidden from the dock for now.
- Measure per-order skeleton length and VLA using the confirmed specimen area
  in the same ROI, or an explicitly selected external area in mm² or cm².

Saving cropped images, multiple ROIs, polygon ROIs, nD stacks, automatic 3°
classification, and minor-vein (4th order and above) labels are outside the
current MVP. 1° and 2° veins can be traced one at a time from two clicks (see below).

## Development

Install the project, development tools, and the local Qt backend:

```powershell
uv sync
```

`PyQt6` is included in the development dependency group, so local development
does not require a separate `uv pip install PyQt6` step.

Run napari:

```powershell
uv run napari
```

Then open the widget from:

```text
Plugins > Leaf Vein Order > Leaf Vein Order
```

The dock shows seven numbered steps, one open at a time:

1. **Image & scale**: open the leaf scan and apply the scan resolution.
2. **ROI**: draw one rectangle or polygon around the area to analyze and press `Add ROI`. To exclude dirt with a polygon, select the polygon tool on the ROI Shapes layer, click its vertices, and double-click to finish. Leave a little background around the leaf. Polygon exteriors are filled with white before the same Gaussian smoothing used for rectangular ROIs. The white-filled areas are included in the first Otsu threshold calculation; the resulting leaf mask is clipped to the polygon. They are excluded from the confirmed leaf area and the subsequent vein threshold calculation.
3. **Leaf mask**: `Apply Gaussian`, `Apply Otsu`, edit the blade in `leaf_mask`,
   then `Confirm Leaf & Extract Veins`.
4. **Vein mask**: adjust the vein threshold, paint/erase, and optionally
   `Clean Vein Mask`.
5. **Paint vein orders**: `Create Order Labels`, select 1° or 2° in `Trace as`,
   mark two endpoints, preview, then confirm each vein. Use `Paint as` for
   manual corrections and 3° annotation.
6. **Leaf area & VLA**: use the confirmed ROI mask, or select an external area.
7. **Export**: choose the output folder and press `Export Measurements`.

Each step starts with a one-line instruction. Details follow.

Blue borders and a light blue background mark the suggested next action.
Guidance follows successful results, not clicks or progress reaching 100%.
Point entry highlights its instruction instead of a button. While tracing or
exporting, button guidance pauses. Opening `Leaf area & VLA` or `Export` after
labeling recommends Export; a successful export recommends Reset, and further
edits recommend Export again. Cleanup remains optional and other enabled
actions stay available. Resumed analyses return to the annotation guidance.
The mascot's speech follows the same next-action decisions: smoothing, leaf-mask
review, hole filling, vein cleanup, endpoint entry (0/1/2 points), preview,
confirmation, manual painting, and export each have a short message. Failed or
cancelled operations do not advance the guide. Hiding the guide keeps it hidden
while its message continues to follow the current analysis.

With the widget open, use napari's normal image loading workflow. The plugin
creates and activates the ROI drawing layer automatically when an image layer is
added. Before or after creating the ROI, choose a scale calibration method and
click `Apply Scale`. For a visible scale bar, select `Scale bar`, click `Draw
Scale Bar Line`, draw exactly one line along the bar, enter its real length, and
then apply the scale. The normalized mm/px value is stored in layer metadata and
inherited by derived workflow layers; the plugin does not change napari layer
`scale` or `translate` transforms. The status shows µm/px, mm/px, and the
equivalent DPI regardless of the selected input method. Applying a scale also
draws a magenta display bar near the bottom-left of the image (10 mm when it
fits within 40% of the image width, otherwise 5, 2, 1 mm, or 500, 200, 100 µm)
so the calibration can be checked against the ruler by eye. The bar layer is
for display only and is updated, not duplicated, when the scale changes.

For a polygon, the crop uses its bounding rectangle as a canvas and fills the
area outside the polygon with white. `Add ROI` hides the original image and
ROI outline so that the resulting canvas is visible.
The fill value is independent of display contrast and saved as
`processing.roi.white_value` for reproducible resuming. Older polygon exports
without that value use the default white from the original image; saved masks
and order labels are preserved.

Re-running `Add ROI` or `Apply Gaussian` after a leaf or vein mask exists asks
before removing masks and order annotations. Choose No to keep the current
analysis unchanged. Renaming the original image layer keeps linked metadata
in sync and does not break export or resetting that image's analysis.

Draw one rectangle or polygon, then click `Add ROI` in the widget to create the ROI crop
layer. Click `Apply Gaussian` to create `smoothed_image`, then click
`Apply Otsu` to create an editable `leaf_mask`. With background exclusion on,
the first Otsu split proposes the leaf region. Paint or erase to correct its
boundary, remove the petiole and debris, and decide how to handle real holes.
Before confirming, optionally click `Fill holes` to fill enclosed gaps in
`leaf_mask`. The outer boundary and gaps connected to the outside are retained.
Real holes are filled too: use the eraser to recreate those holes before
`Confirm Leaf & Extract Veins`. This button edits the leaf mask only; it does
not confirm the area or extract veins.
The first Otsu uses the whole canvas, including white-filled polygon exteriors,
and keeps the darker class without an additional background-detection veto.
If exclusion is off, the full ROI is proposed and
must still be reviewed; its area is not automatically the whole-leaf area.

Click `Confirm Leaf & Extract Veins` to freeze that region, calculate its area
(px² × mm/px squared), and run a second Otsu inside it. Colored (yellow) pixels
in `vein_mask` are vein. The minority intensity class sets `Invert` automatically;
`Invert` and `Mask threshold` then update that vein mask. The confirmed leaf
mask is hidden to make vein editing easier; select and show it to edit again.
After leaf edits, reconfirm before thresholding or export. Re-extraction asks
before replacing the vein mask and removing its order labels and manual edits.

`Mask threshold` is a brightness value in the smoothed image's original intensity
units, not a normalized 0–255 value. An unsigned 8-bit image stores 2⁸ = 256
levels (0–255), while an unsigned 16-bit image stores 2¹⁶ = 65,536 levels
(0–65,535). Thus a threshold around 30,000 is normal for a 16-bit scan.
Grayscale conversion and Gaussian smoothing can produce decimal values.
Keeping an original 16-bit scan preserves finer intensity differences; converting
an existing 8-bit image to 16-bit does not recover lost information.

The dock separates `3. Leaf mask` (leaf confirmation and vein extraction)
from `4. Vein mask` (vein threshold, cleanup, and manual correction).
Successful leaf confirmation opens the vein-mask stage.

If needed, set the morphology controls and click `Clean Vein Mask`. Correct the mask
manually in paint mode, then click `Create Order Labels` to begin manual
vein-order annotation inside the confirmed mask. Every vein pixel starts as
4 (uncertain, purple). Choose 1°, 2°, 3°, or Uncertain in `Paint as` (each
item shows its label color) and drag over veins; pixels outside the mask are
never painted. Picking a label in napari's own layer controls updates
`Paint as` too.

The leaf-area mask is cyan. `Keep largest leaf component` (on by default)
retains the largest 8-connected region at proposal and confirmation, removing
disconnected particles without filling holes. Turn it off for intentionally
separate leaf pieces. Connected petioles and debris still need hand correction.
`Clean Vein Mask` opens step 5. Use `Edit Vein Mask` there to return to mask painting:
erased pixels lose their order labels, added pixels become Uncertain, and
other order annotations are preserved. `Create Order Labels` returns to them.
Manual vein edits, including brush and fill, are limited to the last confirmed
leaf region. Whole-array edits are clipped to the same region; existing order
labels outside it are cleared while inside annotations are kept. This boundary
also applies on resume. Editing `leaf_mask` does not change the boundary until
you confirm the leaf again. The export validation remains as a final check.
Purple label 4 means Uncertain, not a confirmed fourth-order vein.
**Trace one 1° / 2° vein.** After `Create Order Labels`:

1. Choose `1° primary` in `Trace as`, press `Mark Start & End`, then click the
   base and tip of the primary vein.
2. Press `Preview Selected Vein`. The cyan overlay is only a candidate: no
   order labels have changed yet. Check its course, then `Confirm & Paint`.
3. Choose `2° secondary` and repeat for each secondary, clicking its origin
   at the primary and its tip. After confirmation the points clear and the
   same order stays selected, ready for the next two clicks.
4. `Undo Last Vein` reverses the latest confirmed trace; it refuses to replace
   subsequent edits within that trace or a changed mask. Use `Paint as` for
   manual correction and 3° annotation. Press `Paint / Edit Orders` to leave
   point marking and return to the brush, even when keeping the same paint order.

After two points, the marker layer switches to `Move Camera` so dragging pans
the view. To reposition an endpoint, choose `Select Points` in napari's layer
controls. Red corner brackets and a 12-pixel central cross mark each endpoint,
with dark outlines for contrast. The marker and its square hit area stay
24 screen pixels wide as you zoom: click anywhere inside the square to select
and drag the endpoint. Selected corner brackets have thicker strokes; the
central cross stays slender. A display-only
Shapes layer draws the markers; endpoint coordinates remain in the Points layer.
Extra points from rapid clicks
are discarded, keeping the first pair. `Mark Start & End` clears the pair to
start over; confirmation clears it and enables adding the next pair.

The width-preferring shortest path follows the vein-mask skeleton. Tracing 2°
protects existing 1° labels and blocks long shortcuts along the primary.
Disconnected endpoints are not bridged: repair `vein_mask`, return with
`Create Order Labels`, and preview again. A changed mask, label image, order,
or point pair invalidates confirmation; always preview after such edits.
The first preview builds the skeleton and graph in the background; subsequent
veins reuse them until the mask changes. An unusual detour needs endpoint
adjustment or mask correction before confirmation.

`Smooth trace width (spline)` is on by default. A cubic smoothing spline fits
radius against distance along the selected centreline, with smoothing chosen
by generalized cross validation (GCV). Locally enlarged radii near junctions
are excluded before fitting. The course is unchanged and the painted region
stays inside `vein_mask`; gradual widening or tapering is allowed. A short path
with too few samples keeps its original radius. Numerically unstable fits
fall back to linear interpolation of the retained samples. The method and
fallback status are saved as each trace's `width_smoothing` metadata.
Toggle the checkbox and preview again to compare before confirming. Previously
painted pixels outside a new candidate are kept: undo the previous trace, or
return the affected region to Uncertain, before replacing an existing bulge.

The previous whole-leaf 1°/2°/3° auto-assignment is no longer shown in the UI.
Its calculation functions and legacy export support remain available.
Confirmed clicks, snapped endpoints, order, path length, and mask checksum are
saved in `order_labels.endpoint_traces` and restored by `Load Export / Resume`.
For a single primary, its last confirmed snapped endpoints also guide length
measurement. Current primary measurement assumes one primary vein.
This interaction follows the skeleton-guided live-wire example in
[Bühler et al. (2015), Fig. 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC4677892/#fig3).

In `6. Leaf area & VLA`, confirmation selects `Confirmed leaf mask (current ROI)`.
Vein length and specimen leaf area refer to the same region. Local ROIs give
local densities. External area remains a separate manual input (mm² or cm²);
select it explicitly and match it to the measured region and preparation state.
A pre-preparation area alone does not correct vein-length shrinkage. Without
scale calibration, mask area remains in px² and physical VLA is left blank.
In `7. Export`, click `Export Measurements` to measure the current labels and
write them to the output folder, which defaults to `output/` under the folder
napari was started from (`Change...` picks another one). The files are a
measurements CSV with total length and VLA (mm mm⁻²) for 1°, 2°, 3°, 1°+2°, and
major (1°–3°), the order labels as `.npy`, a QC overlay PNG, and a skeleton
branch table. Combined rows are the sum of the per-order skeleton lengths.
Each export creates its own `timestamp_image-name/` subfolder. Repeated exports
in the same second get a numbered suffix rather than replacing existing files.
Branch diameter is in `mean-diameter-mm`, `median-diameter-mm`, and
`max-diameter-mm` (or `-px` without calibration); these describe graph segments,
not per-order averages. `Next Leaf / Reset Analysis` removes the current image
and its workflow layers from the viewer after confirmation. Export first if
needed; original files and saved results remain on disk.
For 1° only, length follows one path with step cost length / diameter²,
excluding side branches (skeleton spurs). The base/apex recorded by automatic
order assignment are used when available. Otherwise, endpoints are estimated
by two length × diameter² weighted-distance sweeps in the strongest connected
component. This assumes one primary vein; review the white measured centerline
in the QC image, especially for broken masks or leaves with several primaries.
Disconnected marked endpoints stop export rather than summing fragments.
The original labels and branch table remain unpruned for inspection; their
branch-length sum therefore need not equal the measured primary length.
Results are not shown in the dock; a notification confirms the export and warns
about pixels still labelled 4 (uncertain), which are excluded from every order.
Export runs in the background so napari stays usable; a full 3200 dpi leaf
takes about 30 s.

The display scale bar stays above layers added later, `vein_mask` is drawn in
yellow at 50% opacity, and `order_labels` at 60% opacity so the veins beneath
stay visible.

Path tracing for 1° and 2° veins is implemented but hidden from the dock for
now. When it is shown again: on a whole-leaf image, choose
the order, click `Draw Vein Paths`, and trace each vein (click vertices,
double-click to finish). New paths take the selected order; select existing
paths and change the order to relabel them. `Export Measurements` then also
writes `*_path_measurements.csv` (paths per order, length in px and mm, VLA for
1°, 2°, and 1°+2°) and `*_path_vertices.csv` (every traced vertex). Tertiary
veins are not traced here; measure them in sample boxes with order labels.

### Resume saved annotations

To continue an unfinished annotation, use `Load Export / Resume` in step 1 and
select its export folder. For older flat output folders with several exports,
select the matching `*_metadata.yaml` when prompted. Keep the three NPY files
(`*_leaf_mask.npy`, `*_vein_mask.npy`, `*_vein_order_labels.npy`) and metadata
together, and retain the original scan: the export does not contain that image.
If the scan was moved, locate it when prompted. Its recorded checksum and ROI
dimensions are checked before restoring the layers. Masks, annotations, scale,
leaf-area source, and saved base/apex are restored without rerunning Otsu or
automatic assignment. Existing sessions remain separate. Continue painting in
step 4 and export again to a new folder. NPY files alone cannot restore scale,
ROI placement, or the underlying scan; path-only exports are not supported.

### Reproducibility metadata

Each export writes `<timestamp>_<image>_metadata.yaml` next to the results, and
every file from one export shares that prefix. It records the source file path
and SHA-256, calibration, leaf area (confirmed mask pixel count, digest,
ROI scope, and mm²; or manual value and unit), the
parameters actually applied (ROI bounds, Gaussian sigma, Otsu and final
threshold, invert, every Clean Vein Mask run), whether the mask was edited by hand
after the last automatic step, label pixel counts, number of traced paths, the
settings defaults in effect, and software versions. The vein mask itself is
saved as `*_vein_mask.npy` so hand edits are preserved. The confirmed leaf
region is saved as `*_leaf_mask.npy` with the label results. Whole-image path
exports require an explicit external area rather than an ROI mask denominator.

### Reading and maintaining the code

For a Japanese guide to each feature, its inputs/outputs, and the functions to
read, start with [機能別の読み取りガイド](notebooks/workflow_overview.qmd#feature-guide).

Start with `widgets/crop_widget.py` and its `_connect_signals()` method to trace
a button press. The widget constructs the workflows and connects actions;
image calculations live in the package's top-level modules.

| Responsibility | Main files |
|---|---|
| Controls and layout | `widgets/controls.py` |
| ROI, masks, and painting | `widgets/roi.py`, `widgets/mask.py`, `widgets/order_labels.py` |
| Layer ownership and confirmation state | `widgets/layers.py` |
| Mathematical operations, without Qt | `calibration.py`, `threshold.py`, `skeleton.py`, `order.py`, `auto_order.py` |
| Export snapshot and background writing | `widgets/measurement.py` |
| Export validation and viewer restoration | `resume.py`, `widgets/resume.py` |

`WorkflowLayers.register_*()` updates forward and reverse layer mappings
together. A confirmed leaf mask is a separate copy: later edits invalidate it
until reconfirmed. Preserve this distinction when changing layer operations.

For export, the GUI captures arrays, diagnostics, and metadata in one
`LabelsSnapshot`. Background writing uses that snapshot rather than live
layers or the previous measurement. On resume, `SavedAnalysis` is validated
before `ResumeWorkflow` restores layers, controls, and the standard painting
view. This keeps editing, measuring, and restoring responsibilities visible.

Coordinates use `(row, column)`; distances ending in `_px` are in pixels,
parameters ending in `_mm` are in millimetres, and `node_ids` are graph indices.
The `primary_position_index` used by the existing algorithm is a path-array
index, not cumulative physical distance. Names and comments must preserve that
distinction when the algorithm is edited.

GUI tests are grouped by feature in `tests/test_widget_*.py`. The shared viewer
fixture lives in `tests/conftest.py`, and explicit setup steps live in
`tests/widget_helpers.py`. Pure calculation and export-reader tests remain
separate from GUI tests.

### Settings

Default values (calibration method and DPI, display bar length, Gaussian sigma,
invert threshold, cleanup sizes, leaf-area unit, output folder) come from a YAML
file read when the widget opens. The repository ships
`leaf_vein_order.example.yaml` with the recommended values. When napari is
started from the repository folder and `leaf_vein_order.yaml` does not exist,
it is created from the example; edit that copy to customize (it is ignored by
git, so your values never conflict with updates). Copying the example over it
restores the recommended values. When napari is started from another folder,
the per-user `config.yaml` is used instead (its path is shown in the `Settings`
section). `Open Settings File` creates a commented file with the recommended
values if none exists. Keys you leave out,
and invalid values, fall back to the recommended values with a warning.
`Reload` applies edits; `Reset to Defaults` rewrites the recommended file and
keeps the previous one as `*.bak`. The recommended scanner resolution is
1200 dpi, enough to resolve 2nd-order vein width.

Workflow sections open one at a time, and finishing a stage (Apply Scale, Add
ROI) opens the next one, so the dock rarely needs scrolling. After `Create
Order Labels` the painting step stays open.

Run tests:

```powershell
uv run pytest
```
