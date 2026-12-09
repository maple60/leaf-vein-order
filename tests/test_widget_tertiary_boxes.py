"""Widget integration tests: 3° sample boxes."""

import csv

import numpy as np
import pytest
import yaml

from widget_helpers import SOURCE_IMAGE, _advance_to_mask


def _calibrate(flow, mm_per_pixel="0.1"):
    combo = flow.widget.calibration_method_combo
    combo.setCurrentIndex(combo.findData("mm_per_pixel"))
    flow.widget.calibration_value_input.setText(mm_per_pixel)
    flow.widget.apply_scale()


def _order_labels(flow, labels):
    _, _, mask = _advance_to_mask(flow)
    mask.data = np.ones((2, 3), dtype=np.uint8)
    flow.widget.create_order_labels()
    order = flow.viewer.layers[flow.module.ORDER_LABELS_LAYER_NAME]
    order.data = np.asarray(labels, dtype=np.uint8)
    flow.app.processEvents()
    return order


def _outline_sides(outlines):
    """Inner side lengths: the band is drawn outside the box."""
    from leaf_vein_order.widgets.tertiary_boxes import box_edge_width

    edge = box_edge_width((2, 3))
    return [(np.ptp(np.asarray(rect), axis=0) - edge).tolist() for rect in outlines.data]


def test_boxes_need_a_scale(widget_flow):
    flow = widget_flow
    _order_labels(flow, [[1, 1, 1], [2, 2, 2]])
    assert flow.widget.place_tertiary_boxes() is None
    assert flow.widget._tertiary_box_workflow.centres_layer(
        flow.viewer.layers[flow.module.ORDER_LABELS_LAYER_NAME]
    ) is None


def test_boxes_keep_the_chosen_count_and_follow_the_size(widget_flow):
    flow = widget_flow
    _calibrate(flow)
    order = _order_labels(flow, [[1, 1, 1], [2, 2, 2]])
    workflow = flow.widget._tertiary_box_workflow

    centres = flow.widget.place_tertiary_boxes()
    assert flow.viewer.layers.selection.active is centres
    assert centres.mode == "add"
    assert centres.opacity == workflow.outlines_layer(order).opacity == 0.7
    assert flow.widget.box_count_spinbox.value() == 3
    flow.app.processEvents()
    from leaf_vein_order.widgets.assistant import NEXT_TIPS as tips

    assert flow.widget.folipuka_assistant.message.text() == tips["en"]["box_place"]
    for point in ([0, 0], [1, 1], [1, 2], [0, 2]):
        centres.add(np.array(point, dtype=float))
        flow.app.processEvents()
    flow.app.processEvents()

    # 4つ目のクリックは捨て、数は右のペインの値を守る。
    np.testing.assert_array_equal(centres.data, [[0, 0], [1, 1], [1, 2]])
    # 置き終えたら、ガイドは矩形の中を塗る案内に変わる。
    from leaf_vein_order.widgets.assistant import NEXT_TIPS

    assert flow.widget.folipuka_assistant.message.text() == NEXT_TIPS["en"]["box_paint"]
    outlines = workflow.outlines_layer(order)
    # 10 mm / 0.1 mm/px = 100 px
    assert _outline_sides(outlines) == [[100.0, 100.0]] * 3
    assert "3 / 3" in flow.widget._controls.box_status_label.text()

    flow.widget.box_size_combo.setCurrentIndex(flow.widget.box_size_combo.findData(5.0))
    flow.widget.box_count_spinbox.setValue(2)
    flow.app.processEvents()
    assert len(centres.data) == 2
    assert _outline_sides(outlines) == [[50.0, 50.0]] * 2
    assert workflow.record(order) == {
        "size_mm": 5.0, "count": 2, "centres_rc": [[0.0, 0.0], [1.0, 1.0]],
    }


def test_boxes_replace_tertiary_vla_in_export_and_are_restored(widget_flow, tmp_path):
    from skimage.io import imsave

    flow = widget_flow
    _calibrate(flow)
    order = _order_labels(flow, [[2, 2, 2], [3, 3, 3]])
    centres = flow.widget.place_tertiary_boxes()
    centres.data = np.array([[0.0, 1.0]])
    flow.app.processEvents()
    flow.widget.leaf_area_input.setText("0.06")

    result = flow.widget.export_measurements(tmp_path / "exports")

    with result.labels.measurements_csv.open(encoding="utf-8") as file:
        rows = {row["label_name"]: row for row in csv.DictReader(file)}
    with result.tertiary_boxes_csv.open(encoding="utf-8") as file:
        boxes = list(csv.DictReader(file))
    assert len(boxes) == 1
    assert rows["tertiary"]["vla_source"] == "tertiary_boxes (n=1)"
    assert rows["tertiary"]["length_mm"] == ""
    assert float(rows["tertiary"]["vla_mm_per_mm2"]) == pytest.approx(
        float(boxes[0]["vla3_corrected_mm_per_mm2"])
    )
    assert rows["secondary"]["vla_source"] == "roi"
    meta = yaml.safe_load(result.metadata_yaml.read_text(encoding="utf-8"))
    assert meta["tertiary_boxes"]["centres_rc"] == [[0.0, 1.0]]
    assert meta["tertiary_boxes"]["size_mm"] == 10.0
    assert result.tertiary_boxes_csv.name in meta["files"]
    # Only 1 of 3 boxes is placed.
    assert any("Only 1 of 3" in text for _, text in result.messages)

    # 別の大きさと数に変えてから再開すると、保存した値に戻る。
    flow.widget.box_size_combo.setCurrentIndex(flow.widget.box_size_combo.findData(5.0))
    flow.widget.box_count_spinbox.setValue(2)
    source = tmp_path / "original.tif"
    imsave(source, SOURCE_IMAGE.astype(np.uint8), check_contrast=False)
    restored = flow.widget.load_export(result.metadata_yaml.parent, source_path=source)
    flow.app.processEvents()
    assert restored is not None and restored is not order
    restored_centres = flow.widget._tertiary_box_workflow.centres_layer(restored)
    np.testing.assert_array_equal(restored_centres.data, [[0.0, 1.0]])
    assert flow.widget.box_size_combo.currentData() == 10.0
    assert flow.widget.box_count_spinbox.value() == 3
