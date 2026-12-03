"""Polygon exclusion through segmentation, editing, and export/resume."""

import numpy as np
import pytest

from leaf_vein_order.crop import roi_mask, white_outside_roi
from leaf_vein_order.threshold import estimate_leaf_mask, smooth_image, otsu_threshold


VERTICES = np.array([[0, 0], [0, 14], [6, 20], [20, 20], [20, 0]], dtype=float)
BOUNDS = dict(row_start=0, row_stop=20, col_start=0, col_stop=20,
              shape_type="polygon", vertices=VERTICES.tolist())


@pytest.mark.parametrize("dtype, channels, white", [
    (np.uint8, None, 255), (np.uint16, 3, 65535),
    (np.float32, 3, 1), (np.uint8, 4, 255),
])
def test_polygon_canvas_preserves_inside_and_whitens_outside(dtype, channels, white):
    shape = (20, 20) if channels is None else (20, 20, channels)
    image = np.zeros(shape, dtype=dtype)
    region = roi_mask(BOUNDS, shape[:2])
    result = white_outside_roi(image, region)
    assert result.dtype == image.dtype and result.shape == image.shape
    assert np.all(result[~region] == white)
    np.testing.assert_array_equal(result[region], image[region])
    assert not image.any()


@pytest.mark.parametrize("sigma", [0, 1, 3])
def test_outside_dirt_cannot_change_smoothed_pixels_or_leaf_threshold(sigma):
    region = roi_mask(BOUNDS, (20, 20))
    clean = np.full((20, 20), 255.0)
    clean[4:17, 4:14] = 140
    clean[4:17, 8] = 40
    dirty = clean.copy()
    dirty[~region] = -10000
    first = smooth_image(white_outside_roi(clean, region, white=255), sigma)
    second = smooth_image(white_outside_roi(dirty, region, white=255), sigma)
    np.testing.assert_array_equal(first, second)
    threshold, leaf = estimate_leaf_mask(first)
    dirty_threshold, dirty_leaf = estimate_leaf_mask(second)
    assert threshold == dirty_threshold
    assert leaf is not None and leaf.any()
    np.testing.assert_array_equal(leaf, dirty_leaf)
    assert not leaf[~region].any()


def test_polygon_masks_clip_edits_and_survive_export_resume(widget_flow, tmp_path, monkeypatch):
    from skimage.io import imsave

    flow = widget_flow
    image = np.full((20, 20), 255, dtype=np.uint8)
    image[4:17, 4:14] = 140
    image[4:17, 8] = 40
    region = roi_mask(BOUNDS, image.shape)
    image[~region] = 0
    flow.image_layer.data = image
    flow.image_layer.contrast_limits = (0, 180)
    flow.roi_layer.add_polygons(VERTICES)
    flow.app.processEvents()
    flow.widget.add_roi()
    crop = flow.viewer.layers["leaf ROI"]
    assert crop.visible and not flow.image_layer.visible and not flow.roi_layer.visible
    assert np.all(crop.data[~region] == 255)
    np.testing.assert_array_equal(crop.data[region], image[region])
    assert flow.widget._layers.processing(crop)["roi"]["shape_type"] == "polygon"
    assert flow.widget._layers.processing(crop)["roi"]["white_value"] == 255
    # Smoothing uses the prepared canvas without rasterizing the polygon again.
    with monkeypatch.context() as patch:
        def unexpected_mask(*args, **kwargs):
            raise AssertionError("Smoothing must not rebuild the polygon mask.")
        patch.setattr("leaf_vein_order.widgets.mask.roi_mask", unexpected_mask)
        flow.widget.apply_gaussian_filter()
    np.testing.assert_allclose(
        flow.widget._layers.crop_to_smoothed[id(crop)].data,
        smooth_image(crop.data, 1),
    )
    flow.widget._controls.exclude_background_checkbox.setChecked(True)
    flow.widget.use_otsu_threshold()
    intensity = flow.widget._layers.crop_to_smoothed[id(crop)]
    leaf = flow.widget._layers.crop_to_leaf[id(crop)]
    threshold = otsu_threshold(intensity.data)
    expected = (intensity.data <= threshold) & region
    np.testing.assert_array_equal(leaf.data > 0, expected)
    assert flow.widget._layers.processing(leaf)["leaf_background_threshold"] == threshold
    flow.widget._controls.exclude_background_checkbox.setChecked(False)
    flow.widget.use_otsu_threshold()
    leaf = flow.widget._layers.crop_to_leaf[id(crop)]
    np.testing.assert_array_equal(leaf.data > 0, region)
    # Hand painting outside the polygon cannot expand the confirmed region.
    leaf.data = np.ones(image.shape, dtype=np.uint8)
    flow.widget.confirm_leaf()
    np.testing.assert_array_equal(flow.widget._layers.confirmed_leaf_mask(crop), region)
    mask = flow.widget._layers.crop_to_mask[id(crop)]
    assert not mask.data[~region].any()
    flow.widget.create_order_labels()
    flow.widget.leaf_area_source_combo.setCurrentIndex(
        flow.widget.leaf_area_source_combo.findData("leaf_mask")
    )
    flow.widget.calibration_method_combo.setCurrentIndex(
        flow.widget.calibration_method_combo.findData("mm_per_pixel")
    )
    flow.widget.calibration_value_input.setText("0.1")
    flow.widget.apply_scale()
    exported = flow.widget.export_measurements(tmp_path / "exports")
    assert exported is not None
    source = tmp_path / "source.tif"
    imsave(source, image, check_contrast=False)
    restored = flow.widget.load_export(exported.metadata_yaml, source_path=source)
    flow.app.processEvents()
    assert restored is not None
    layers = flow.widget._layers
    new_mask = layers.order_labels_to_mask[id(restored)]
    new_crop = layers.mask_to_crop[id(new_mask)]
    assert np.all(new_crop.data[~region] == 255)
    np.testing.assert_array_equal(layers.confirmed_leaf_mask(new_crop), region)
    new_roi = next(layer for layer in flow.viewer.layers
                   if layers.roi_to_crop.get(id(layer)) is new_crop)
    assert layers.single_shape_type(new_roi) == "polygon"
    np.testing.assert_array_equal(new_roi.data[0], VERTICES)
    np.testing.assert_allclose(layers.crop_to_smoothed[id(new_crop)].data,
                               layers.crop_to_smoothed[id(crop)].data)

    # Saved fill values are honored, including exports made with another value.
    import yaml
    metadata = yaml.safe_load(exported.metadata_yaml.read_text(encoding="utf-8"))
    metadata["order_labels"]["processing"]["roi"]["white_value"] = 220
    exported.metadata_yaml.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    restored = flow.widget.load_export(exported.metadata_yaml, source_path=source)
    assert restored is not None
    saved_crop = layers.mask_to_crop[id(layers.order_labels_to_mask[id(restored)])]
    assert np.all(saved_crop.data[~region] == 220)
    assert layers.processing(saved_crop)["roi"]["white_value"] == 220


def test_changing_display_contrast_does_not_change_polygon_pixels(widget_flow):
    flow = widget_flow
    flow.image_layer.data = np.full((20, 20), 140, dtype=np.uint8)
    flow.roi_layer.add_polygons(VERTICES)
    flow.image_layer.contrast_limits = (0, 180)
    flow.widget.add_roi()
    crop = flow.widget._layers.active_crop_layer()
    before = crop.data.copy()
    flow.image_layer.contrast_limits = (0, 90)
    flow.widget._layers.activate(flow.roi_layer)
    flow.widget.add_roi()
    np.testing.assert_array_equal(crop.data, before)
