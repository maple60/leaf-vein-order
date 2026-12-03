import numpy as np


def setup_leaf(flow):
    vein = np.zeros((80, 120), bool)
    vein[38:43, 8:110] = True
    vein[12:43, 48:51] = True
    leaf = np.zeros_like(vein)
    leaf[3:75, 3:115] = True
    image = np.where(leaf, 0.55, 0.95)
    image[vein] = 0.15
    flow.image_layer.data = image
    flow.roi_layer.add_rectangles(np.array([[[0, 0], [0, 119], [79, 119], [79, 0]]], float))
    flow.widget.add_roi()
    flow.widget.gaussian_sigma_spinbox.setValue(0)
    flow.widget.apply_gaussian_filter()
    flow.widget.use_otsu_threshold()
    flow.widget.confirm_leaf()
    mask = flow.widget._layers.active_mask_layer()
    mask.data = vein[:79, :119].astype(np.uint8)
    flow.widget.create_order_labels()
    order = flow.widget._layers.active_order_labels_layer()
    return order, mask, image


def preview(flow, points, order=1, background=False):
    widget = flow.widget
    widget.trace_order_combo.setCurrentIndex(widget.trace_order_combo.findData(order))
    seeds = widget._endpoint_trace_workflow.mark()
    seeds.add(np.asarray(points, float))
    flow.app.processEvents()
    return widget.preview_selected_vein(background=background)


def test_extra_points_keep_first_pair_without_recursive_updates(widget_flow):
    from napari.layers.base import ActionType

    flow = widget_flow
    order, _, _ = setup_leaf(flow)
    before = order.data.copy()
    workflow = flow.widget._endpoint_trace_workflow
    seeds = workflow.mark()
    first_pair = np.array([[40, 12], [40, 105]], float)
    seeds.add(first_pair)
    # Emulate rapid clicks before the queued mode change can run, followed by
    # the pre-change event from dragging a point (the reported recursion).
    seeds.add([20, 49])
    seeds.add([25, 49])
    seeds.events.data(
        value=seeds.data, action=ActionType.CHANGING,
        data_indices=(1,), vertex_indices=((),),
    )
    flow.app.processEvents()
    np.testing.assert_array_equal(seeds.data, first_pair)
    assert seeds.mode == "pan_zoom"
    assert flow.viewer.layers.selection.active is seeds
    flow.viewer.camera.zoom = 4.0
    np.testing.assert_allclose(seeds.size * flow.viewer.camera.zoom, 24.0)
    crosshair = workflow.crosshair
    assert crosshair.visible and not crosshair.editable
    np.testing.assert_allclose(
        np.linalg.norm(crosshair.data[18][1] - crosshair.data[18][0]) * flow.viewer.camera.zoom, 12.0
    )
    assert crosshair.edge_width[18] * flow.viewer.camera.zoom == 1.5
    np.testing.assert_allclose(np.mean(crosshair.data[18], axis=0), first_pair[0])
    assert all(index < 2 for index in seeds.selected_data)
    np.testing.assert_array_equal(order.data, before)
    assert flow.widget.preview_selected_vein() is not None
    # Moving either point still invalidates an existing preview, and the two
    # edited coordinates are preserved rather than silently replaced.
    moved = first_pair.copy()
    moved[1] = [40, 100]
    seeds.data = moved
    flow.app.processEvents()
    assert not flow.widget.confirm_trace_button.isEnabled()
    np.testing.assert_array_equal(seeds.data, moved)


def test_reticle_interior_is_selectable_at_each_zoom_and_selection_is_emphasized(widget_flow):
    flow = widget_flow
    setup_leaf(flow)
    workflow = flow.widget._endpoint_trace_workflow
    seeds = workflow.mark()
    seeds.add([[40, 12], [40, 105]])
    flow.app.processEvents()
    seeds.mode = "select"
    assert str(seeds.symbol[0]) == "square"
    assert np.all(seeds.face_color[:, 3] == 0)
    for zoom in (0.5, 4.0, 12.0):
        flow.viewer.camera.zoom = zoom
        # The empty interior, away from any visible stroke, can be grabbed.
        assert seeds.get_value(seeds.data[0] + np.array([9, 9]) / zoom) == 0
        assert seeds.get_value(seeds.data[0] + np.array([13, 0]) / zoom) is None
        screen_points = (np.asarray(workflow.crosshair.data[:20]) - seeds.data[0]) * zoom
        np.testing.assert_allclose(np.ptp(screen_points, axis=(0, 1)), [24, 24])
    seeds.selected_data = {0}
    assert workflow.crosshair.edge_width[10] * zoom == 3.0
    assert workflow.crosshair.edge_width[30] * zoom == 1.5
    assert workflow.crosshair.edge_width[18] * zoom == 1.5
    np.testing.assert_allclose(workflow.crosshair.edge_color[18], [1, 48 / 255, 48 / 255, 1])
    seeds.selected_data = {1}
    assert workflow.crosshair.edge_width[10] * zoom == 1.5
    assert workflow.crosshair.edge_width[30] * zoom == 3.0
    assert workflow.crosshair.edge_width[38] * zoom == 1.5


def test_queued_point_updates_ignore_removed_layers(widget_flow):
    flow = widget_flow
    setup_leaf(flow)
    workflow = flow.widget._endpoint_trace_workflow
    seeds = workflow.mark()
    seeds.add([[40, 12], [40, 105], [20, 49]])
    flow.viewer.layers.remove(seeds)
    flow.app.processEvents()
    assert workflow.crosshair is None
    replacement = workflow.mark()
    assert replacement is not seeds
    assert len(replacement.data) == 0
    assert replacement.mode == "add"


def test_two_point_preview_confirm_repeat_and_undo(widget_flow):
    flow = widget_flow
    order, mask, _ = setup_leaf(flow)
    widget = flow.widget
    widget._controls.open_section("orders")
    assert not widget.mark_seeds_button.isVisibleTo(widget)
    assert not widget.auto_orders_button.isVisibleTo(widget)
    assert widget.mark_trace_button.isVisibleTo(widget)
    before = order.data.copy()
    result = preview(flow, [[40, 12], [40, 105]])
    assert result is not None
    np.testing.assert_array_equal(order.data, before)
    assert widget.confirm_trace_button.isEnabled()
    assert not widget._endpoint_trace_workflow.preview.editable
    widget.confirm_trace_button.click()
    assert order.data[40, 70] == 1
    assert order.data[15, 49] == 4
    assert len(widget._endpoint_trace_workflow.seeds.data) == 0
    assert widget._endpoint_trace_workflow.seeds.mode == "add"
    before_secondary = order.data.copy()
    graph = widget._endpoint_trace_workflow.tracer.graph
    assert preview(flow, [[40, 49], [14, 49]], 2) is not None
    widget.confirm_trace_button.click()
    assert order.data[15, 49] == 2
    np.testing.assert_array_equal(order.data[before_secondary == 1], 1)
    assert widget.trace_order_combo.currentData() == 2
    assert widget._endpoint_trace_workflow.tracer.graph is graph
    assert not np.any((order.data > 0) & (mask.data == 0))
    widget.undo_trace_button.click()
    np.testing.assert_array_equal(order.data, before_secondary)
    assert len(widget._layers.processing(order)["endpoint_traces"]) == 1
    widget._controls.manual_paint_button.click()
    assert flow.viewer.layers.selection.active is order
    assert order.mode == "paint"
    assert not widget._endpoint_trace_workflow.seeds.visible
    assert not widget._endpoint_trace_workflow.crosshair.visible


def test_stale_preview_never_overwrites_mask_or_label_edits(widget_flow):
    flow = widget_flow
    order, mask, _ = setup_leaf(flow)
    preview(flow, [[40, 12], [40, 105]])
    mask.data = mask.data.copy()
    mask.data[40, 50] = 0
    before = order.data.copy()
    assert flow.widget._endpoint_trace_workflow.confirm() == 0
    np.testing.assert_array_equal(order.data, before)

    preview(flow, [[40, 12], [40, 105]])
    flow.widget.confirm_trace_button.click()
    order.data_setitem((np.array([40]), np.array([70])), 3)
    before = order.data.copy()
    flow.widget.undo_trace_button.click()
    np.testing.assert_array_equal(order.data, before)
    preview(flow, [[40, 12], [40, 105]])
    order.data_setitem((np.array([40]), np.array([70])), 2)
    before = order.data.copy()
    assert flow.widget._endpoint_trace_workflow.confirm() == 0
    np.testing.assert_array_equal(order.data, before)


def test_endpoint_metadata_survives_export_and_resume(widget_flow, tmp_path):
    from skimage.io import imsave
    import yaml

    flow = widget_flow
    order, _, image = setup_leaf(flow)
    preview(flow, [[40, 12], [40, 105]])
    flow.widget.confirm_trace_button.click()
    preview(flow, [[40, 49], [14, 49]], 2)
    flow.widget.confirm_trace_button.click()
    # Export with a calibrated area and source image so resume validates it.
    flow.widget.calibration_method_combo.setCurrentIndex(
        flow.widget.calibration_method_combo.findData("mm_per_pixel")
    )
    flow.widget.calibration_value_input.setText("0.02")
    flow.widget.apply_scale()
    exported = flow.widget.export_measurements(tmp_path / "exports")
    assert exported is not None
    record = yaml.safe_load(exported.metadata_yaml.read_text(encoding="utf-8"))
    traces = record["order_labels"]["endpoint_traces"]
    assert [entry["order"] for entry in traces] == [1, 2]
    assert traces[0]["snapped_start_rc"] == [40, 12]
    assert all(entry["width_smoothing"]["enabled"] for entry in traces)
    source = tmp_path / "original.tif"
    imsave(source, image, check_contrast=False)
    restored = flow.widget.load_export(exported.metadata_yaml.parent, source_path=source)
    flow.app.processEvents()
    assert restored is not None
    np.testing.assert_array_equal(restored.data, order.data)
    assert flow.widget._layers.processing(restored)["endpoint_traces"] == traces
    seeds = flow.widget._endpoint_trace_workflow.mark()
    assert seeds.metadata["trace_order_id"] == id(restored)


def test_spline_toggle_invalidates_preview_and_records_raw_width(widget_flow, tmp_path):
    from skimage.io import imsave

    flow = widget_flow
    order, _, image = setup_leaf(flow)
    before = order.data.copy()
    result = preview(flow, [[40, 12], [40, 105]])
    assert result.width_smoothing["enabled"]
    assert flow.widget.confirm_trace_button.isEnabled()
    flow.widget._controls.smooth_trace_checkbox.setChecked(False)
    assert not flow.widget.confirm_trace_button.isEnabled()
    assert not flow.widget._endpoint_trace_workflow.preview.visible
    np.testing.assert_array_equal(order.data, before)
    result = flow.widget.preview_selected_vein()
    assert result.width_smoothing == {"enabled": False, "status": "disabled"}
    flow.widget.confirm_trace_button.click()
    record = flow.widget._layers.processing(order)["endpoint_traces"][-1]
    assert not record["width_smoothing"]["enabled"]
    exported = flow.widget.export_measurements(tmp_path / "exports")
    assert exported is not None
    source = tmp_path / "original.tif"
    imsave(source, image, check_contrast=False)
    flow.widget._controls.smooth_trace_checkbox.setChecked(True)
    assert flow.widget.load_export(exported.metadata_yaml.parent, source_path=source) is not None
    assert not flow.widget._controls.smooth_trace_checkbox.isChecked()


def test_background_preview_and_reset_cleanup(widget_flow, monkeypatch):
    from qtpy.QtTest import QTest
    from qtpy.QtWidgets import QMessageBox

    flow = widget_flow
    order, _, _ = setup_leaf(flow)
    before = order.data.copy()
    worker = preview(flow, [[40, 12], [40, 105]], background=True)
    assert worker is not None
    for _ in range(200):
        flow.app.processEvents()
        if flow.widget._auto_order_worker is None:
            break
        QTest.qWait(50)
    assert flow.widget._auto_order_worker is None
    assert flow.widget.confirm_trace_button.isEnabled()
    np.testing.assert_array_equal(order.data, before)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    flow.widget.reset_analysis()
    flow.app.processEvents()
    assert len(flow.viewer.layers) == 0
    assert flow.widget._endpoint_trace_workflow.pending is None
    assert flow.widget._endpoint_trace_workflow.tracer.graph is None


def test_background_input_error_is_reported_without_unhandled_exception(widget_flow, monkeypatch):
    import sys
    from qtpy.QtTest import QTest

    flow = widget_flow
    order, _, _ = setup_leaf(flow)
    before = order.data.copy()
    warnings, unhandled = [], []
    monkeypatch.setattr(type(flow.widget._controls), "warn", lambda self, message: warnings.append(message))
    monkeypatch.setattr(sys, "excepthook", lambda *args: unhandled.append(args))
    worker = preview(flow, [[40, 12], [0, 10]], background=True)
    assert worker is not None
    for _ in range(200):
        flow.app.processEvents()
        if flow.widget._auto_order_worker is None:
            break
        QTest.qWait(50)
    assert flow.widget._auto_order_worker is None
    assert not unhandled
    assert len(warnings) == 1
    assert "End point is too far" in warnings[0]
    assert "End point is too far" in flow.widget._controls.trace_status_label.text()
    assert flow.widget.preview_trace_button.isEnabled()
    assert not flow.widget.confirm_trace_button.isEnabled()
    np.testing.assert_array_equal(order.data, before)
