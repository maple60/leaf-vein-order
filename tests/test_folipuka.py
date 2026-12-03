"""Standalone guide tests, independent of the image-analysis workflow."""

import importlib.util

import pytest

if not any(importlib.util.find_spec(name) for name in ("PyQt5", "PyQt6", "PySide2", "PySide6")):
    pytest.skip("No Qt backend is installed.", allow_module_level=True)

from qtpy.QtCore import QPoint, Qt
from qtpy.QtTest import QTest
from qtpy.QtWidgets import QApplication, QWidget

from leaf_vein_order.widgets.assistant import FolipukaAssistant, STAGE_TIPS


@pytest.fixture
def guide_window():
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(900, 700)
    guide = FolipukaAssistant(host)
    guide.dismissed.connect(guide.hide)
    host.show()
    guide.show_on(host)
    app.processEvents()
    try:
        yield app, host, guide
    finally:
        host.close()
        host.deleteLater()
        app.processEvents()


def test_drag_resize_and_transparent_space(guide_window):
    app, host, guide = guide_window
    assert guide.isVisible()
    assert not guide.mascot.pixmap().isNull()
    start = guide.pos()
    point = QPoint(60, 60)
    QTest.mousePress(guide.mascot, Qt.MouseButton.LeftButton, pos=point)
    QTest.mouseMove(guide.mascot, point - QPoint(120, 80))
    QTest.mouseRelease(guide.mascot, Qt.MouseButton.LeftButton, pos=point)
    assert guide.pos() != start
    host.resize(600, 500)
    app.processEvents()
    assert host.rect().contains(guide.geometry())
    assert not guide.mask().contains(QPoint(5, guide.height() - 5))


def test_stage_dismiss_and_reparent(guide_window):
    app, host, guide = guide_window
    guide.set_stage("orders")
    assert guide.message.text() == STAGE_TIPS["en"]["orders"]
    guide.set_language("ja")
    guide.set_stage("orders")
    assert guide.message.text() == STAGE_TIPS["ja"]["orders"]
    assert guide.close_button.toolTip() == "ガイドを非表示"
    guide.dismissed.emit()
    assert not guide.isVisible()
    other = QWidget()
    other.resize(900, 700)
    try:
        other.show()
        guide.show_on(other)
        app.processEvents()
        assert guide.isVisible()
        assert guide.parentWidget() is other
        guide.show_on(host)
    finally:
        other.close()
        other.deleteLater()


@pytest.mark.parametrize("font_size", [9, 14])
def test_wrapped_tips_fit_after_stage_changes(guide_window, font_size):
    app, host, guide = guide_window
    host.resize(1000, 1000)
    font = guide.message.font()
    font.setPointSize(font_size)
    guide.message.setFont(font)
    for stage in ("image", "orders", "roi", "mask", "orders"):
        guide.set_stage(stage)
        app.processEvents()
        assert guide.message.height() >= guide.message.heightForWidth(guide.message.width())
        body_bottom = guide.bubble.height() - guide.bubble.TAIL_HEIGHT
        assert guide.message_area.geometry().bottom() < body_bottom
        assert host.rect().contains(guide.geometry())


@pytest.mark.parametrize("language", ["en", "ja"])
def test_long_tips_scroll_inside_a_short_window(guide_window, language):
    app, host, guide = guide_window
    host.resize(700, 420)
    font = guide.message.font()
    font.setPointSize(14)
    guide.message.setFont(font)
    guide.set_language(language)
    guide.set_stage("image")
    app.processEvents()
    short_height = guide.height()
    for stage in STAGE_TIPS[language]:
        guide.set_stage(stage)
        app.processEvents()
        assert host.rect().contains(guide.geometry())
        assert guide.message.height() >= guide.message.heightForWidth(guide.message.width())
    guide.set_stage("orders")
    app.processEvents()
    assert guide.message_area.verticalScrollBar().maximum() > 0
    # A short tip after a long one shrinks the bubble back.
    guide.set_stage("image")
    app.processEvents()
    assert guide.height() == short_height
    assert guide.message_area.verticalScrollBar().maximum() == 0


def test_guide_refits_when_the_window_grows(guide_window):
    app, host, guide = guide_window
    host.resize(700, 420)
    guide.set_stage("orders")
    app.processEvents()
    assert guide.message_area.verticalScrollBar().maximum() > 0
    host.resize(900, 1400)
    app.processEvents()
    assert guide.message_area.verticalScrollBar().maximum() == 0
    assert host.rect().contains(guide.geometry())
