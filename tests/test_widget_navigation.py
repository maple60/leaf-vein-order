import numpy as np

from widget_helpers import ROI_RECTANGLE
from leaf_vein_order.widgets.controls import NAVIGATION_BUTTONS


def recommended(flow):
    flow.app.processEvents()
    flow.app.processEvents()
    return {
        name for name in NAVIGATION_BUTTONS
        if getattr(flow.widget._controls, name).property("nextAction")
    }


def test_new_leaf_navigation_through_export_and_reset(widget_flow, monkeypatch, tmp_path):
    from qtpy.QtWidgets import QMessageBox

    flow = widget_flow
    widget = flow.widget
    assert recommended(flow) == {"apply_scale_button"}
    widget.apply_scale()
    assert recommended(flow) == set()  # Draw a rectangle before recommending Add ROI.
    flow.roi_layer.add_rectangles(ROI_RECTANGLE.copy())
    assert recommended(flow) == {"add_roi_button"}
    widget.add_roi()
    assert recommended(flow) == {"apply_gaussian_button"}
    widget.apply_gaussian_filter()
    assert recommended(flow) == {"otsu_button"}
    widget.use_otsu_threshold()
    assert recommended(flow) == {"confirm_leaf_button"}
    flow.viewer.layers[flow.module.LEAF_MASK_LAYER_NAME].data = np.ones((2, 3), np.uint8)
    widget.confirm_leaf()
    assert recommended(flow) == {"clean_mask_button"}
    for control in (widget.min_object_size_spinbox, widget.max_hole_size_spinbox,
                    widget.closing_radius_spinbox, widget.opening_radius_spinbox):
        control.setValue(0)
    widget.clean_mask()
    assert recommended(flow) == {"create_order_labels_button"}
    widget.create_order_labels()
    assert recommended(flow) == {"mark_trace_button", "manual_paint_button"}
    widget._controls.open_section("leaf_area")
    assert recommended(flow) == {"export_button"}
    widget._controls.open_section("export")
    assert widget.export_measurements(tmp_path / "exports") is not None
    assert recommended(flow) == {"next_leaf_button"}
    order = widget._layers.active_order_labels_layer()
    # Even a direct edit must switch the recommendation back to Export.
    updated = order.data.copy()
    updated[updated > 0] = 2
    order.data = updated
    assert recommended(flow) == {"export_button"}
    assert widget.export_measurements(tmp_path / "exports") is not None
    assert recommended(flow) == {"next_leaf_button"}
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    widget.reset_analysis()
    assert recommended(flow) == {"resume_button"}


def test_trace_navigation_uses_valid_result_not_progress(widget_flow):
    from test_widget_endpoint_trace import setup_leaf

    flow = widget_flow
    order, mask, _ = setup_leaf(flow)
    widget = flow.widget
    assert recommended(flow) == {"mark_trace_button", "manual_paint_button"}
    seeds = widget._endpoint_trace_workflow.mark()
    seeds.add([40, 12])
    assert recommended(flow) == set()
    assert widget._controls.trace_status_label.property("nextAction")
    seeds.add([40, 105])
    assert recommended(flow) == {"preview_trace_button"}
    widget._controls.show_progress(1.0, "Finished computing")
    assert recommended(flow) == {"preview_trace_button"}
    assert widget.preview_selected_vein() is not None
    assert recommended(flow) == {"confirm_trace_button"}
    widget._controls.smooth_trace_checkbox.setChecked(False)
    assert recommended(flow) == {"preview_trace_button"}
    assert widget.preview_selected_vein() is not None
    assert recommended(flow) == {"confirm_trace_button"}
    mask.data = mask.data.copy()
    assert recommended(flow) == {"preview_trace_button"}
    assert widget.preview_selected_vein() is not None
    widget.confirm_trace_button.click()
    assert recommended(flow) == set()
    assert widget._controls.trace_status_label.property("nextAction")
    assert len(seeds.data) == 0


def test_failed_operations_do_not_advance_navigation(widget_flow, monkeypatch):
    flow = widget_flow
    widget = flow.widget
    monkeypatch.setattr(type(widget._controls), "warn", lambda *_: None)
    widget.calibration_value_input.setText("0")
    widget.apply_scale()
    assert recommended(flow) == {"apply_scale_button"}
    assert not widget._navigation.calibrated
    widget.calibration_value_input.setText("2400")
    widget.apply_scale()
    flow.roi_layer.add_rectangles(ROI_RECTANGLE.copy())
    widget.add_roi()
    widget.use_otsu_threshold()  # Gaussian has not produced the required input yet.
    assert recommended(flow) == {"apply_gaussian_button"}


def test_export_success_does_not_hide_edits_made_during_export(widget_flow):
    from test_widget_endpoint_trace import setup_leaf

    flow = widget_flow
    order, _, _ = setup_leaf(flow)
    widget = flow.widget
    recommended(flow)
    widget._controls.open_section("export")
    widget._navigation.export_started()
    order.data = order.data.copy()
    widget._navigation.export_succeeded()
    assert recommended(flow) == {"export_button"}


def test_reprocessing_and_resume_recommend_export_or_editing(widget_flow, tmp_path, monkeypatch):
    from qtpy.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    from skimage.io import imsave
    from test_widget_endpoint_trace import setup_leaf

    flow = widget_flow
    order, _, image = setup_leaf(flow)
    widget = flow.widget
    recommended(flow)
    widget._controls.open_section("export")
    saved = widget.export_measurements(tmp_path / "exports")
    assert saved is not None
    assert recommended(flow) == {"next_leaf_button"}
    widget.apply_gaussian_filter()
    assert recommended(flow) == {"otsu_button"}
    widget.use_otsu_threshold()
    widget.confirm_leaf()
    widget.create_order_labels()
    widget._controls.open_section("export")
    assert recommended(flow) == {"export_button"}
    source = tmp_path / "original.tif"
    imsave(source, image, check_contrast=False)
    restored = widget.load_export(saved.metadata_yaml.parent, source_path=source)
    assert restored is not None
    assert recommended(flow) == {"mark_trace_button", "manual_paint_button"}


def test_guidance_is_suspended_while_trace_runs(widget_flow):
    from test_widget_endpoint_trace import setup_leaf

    flow = widget_flow
    setup_leaf(flow)
    widget = flow.widget
    recommended(flow)
    widget._auto_order_worker = object()
    try:
        widget._navigation.refresh()
        assert recommended(flow) == set()
    finally:
        widget._auto_order_worker = None
    widget._navigation.schedule()
    assert recommended(flow) == {"mark_trace_button", "manual_paint_button"}
