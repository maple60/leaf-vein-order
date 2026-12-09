"""A small draggable guide, independent of image layers and analysis state."""

from pathlib import Path

from qtpy.QtCore import QEvent, QPoint, QRectF, Qt, Signal
from qtpy.QtGui import QColor, QPainter, QPainterPath, QPixmap, QRegion
from qtpy.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


_STAGE_TIPS_JA = {
    "image": (
        "画像を開き、DPIやスケールバーで\n"
        "縮尺を設定してください。"
    ),
    "roi": (
        "解析範囲を矩形または多角形で囲み、\n"
        "Add ROIを押してください。"
    ),
    "mask": (
        "Apply Gaussianでノイズを減らし、\n"
        "Apply Otsuで葉のマスクを作成してください。\n"
        "内部の抜けはFill holesで埋め、本当の穴は消し直せます。\n"
        "その後、葉身のみを残し、Confirm Leaf & Extract Veinsで\n"
        "葉脈の抽出に進んでください。"
    ),
    "vein_mask": (
        "抽出された葉脈マスクをご確認ください。\n"
        "必要に応じて閾値やClean Vein Maskで整え、\n"
        "塗る・消す操作で修正してください。"
    ),
    "orders": (
        "1°・2°はTrace asで次数を選び、\n"
        "Mark Start & Endで基部と先端を指定してください。\n"
        "Previewで経路を確認し、Confirm & Paintで確定します。\n"
        "1°・2°がすべて終わったら、Place 3° Boxesで矩形を置き、\n"
        "3°は矩形の中だけをPaint asで塗ります。\n"
        "細かい手順は、見出しやボタンにマウスを乗せると表示されます。\n\n"
        "【ショートカット：標準設定】\n"
        "・V：選択レイヤの表示／非表示\n"
        "・Shift+V：選択レイヤ以外の表示を反転（もう一度押すと戻る）\n"
        "・右クリック：多角形の作図中に頂点を1つ戻す\n"
        "・Ctrl+Z：確定済みの塗り操作を元に戻す\n\n"
        "投げ縄（多角形）で塗る際は、Vで\n"
        "表示を切り替えると元画像を確認しやすくなります。"
    ),
    "leaf_area": (
        "VLAに使う葉面積をご確認ください。\n"
        "外部の値を使う場合は、測定範囲を合わせてください。"
    ),
    "export": (
        "出力先をご確認のうえ、\n"
        "Export Measurementsで結果を保存してください。"
    ),
    "settings": (
        "設定ファイルを開いたり、\n"
        "既定値に戻したりできます。"
    ),
}


_NEXT_TIPS_JA = {
    "resume_button": "新しい画像はFile > Openで開いてください。\n保存した作業はLoad Export / Resumeで再開できます。",
    "apply_scale_button": "まず画像の縮尺を設定しましょう。\nDPIなどの値を入力し、Apply Scaleを押してください。",
    "draw_roi": "解析範囲を矩形または多角形で1つ囲んでください。\n葉の周囲に少し余白を残し、汚れを避けましょう。",
    "add_roi_button": "解析範囲を囲めましたね。\nAdd ROIを押して、切り出した画像を作りましょう。",
    "apply_gaussian_button": "次はApply Gaussianを押して、\nノイズを減らした画像を作ってください。",
    "otsu_button": "平滑化した画像を確認してください。\n紙の背景を含む場合は背景のチェックをオンにし、\nApply Otsuで葉のマスクを作りましょう。",
    "confirm_leaf_button": "水色が葉脈と葉肉を含む葉身全体を覆っているか確認してください。\n内部の抜けはFill holesで埋められます。\n修正できたらConfirm Leaf & Extract Veinsを押しましょう。",
    "leaf_holes": "虫食いなど、本当の穴まで埋まっていないか確認してください。\n必要な穴は消しゴムで戻してから、\nConfirm Leaf & Extract Veinsで確定しましょう。",
    "clean_mask_button": "葉脈の抽出結果を確認しましょう。\n必要ならMask thresholdやClean Vein Maskで整え、\nよければCreate Order Labelsへ進んでください。",
    "create_order_labels_button": "葉脈マスクを確認できたら、\nCreate Order Labelsを押して次数を塗り分けましょう。",
    "mark_trace_button": "1°・2°はTrace asで次数を選び、\nMark Start & Endで1本ずつ指定しましょう。\n終わったらPlace 3° Boxesで3°の矩形を置きます。",
    "box_place": "3°の矩形の中心をクリックしてください。\n下・中・上の3分の1に1つずつ、主脈の脇で、\n2°を2本以上またぐ位置に置きます。",
    "box_paint": "矩形を置けました。中心の点はドラッグで動かせます。\nPaint asで3° tertiaryを選び、\n矩形の中の3°を塗ってください。",
    "trace_start": "指定する葉脈の基部をクリックしてください（0 / 2）。\n次に同じ葉脈の先端を指定します。",
    "trace_end": "基部を指定できました（1 / 2）。\n次は同じ葉脈の先端をクリックしてください。",
    "preview_trace_button": "2点を指定できました。Preview Selected Veinで経路を確認しましょう。\n位置を直すときはSelect Pointsで赤い照準をドラッグできます。",
    "confirm_trace_button": "水色の候補が目的の葉脈に沿っているか確認してください。\nよければConfirm & Paintで次数ラベルに反映します。",
    "manual_paint_button": "Paint asで次数を選んで塗ってください。\nVで表示切替、Ctrl+Zで塗り操作を戻せます。\n終わったら葉面積と出力先を確認しましょう。",
    "export_button": "VLAに使う葉面積と出力先を確認し、\nExport Measurementsで結果を保存してください。",
    "next_leaf_button": "現在の作業は保存できています。\n続けて編集するか、Next Leaf / Reset Analysisで次の葉へ進めます。",
    "working": "処理中です。完了するまで少しお待ちください。\n完了後に次の操作をご案内します。",
}


_STAGE_TIPS_EN = {
    "image": (
        "Open an image and set its scale\n"
        "from the DPI or a scale bar."
    ),
    "roi": (
        "Draw a rectangle or polygon around\n"
        "the area to analyze, then press Add ROI."
    ),
    "mask": (
        "Press Apply Gaussian to reduce noise,\n"
        "then Apply Otsu to create the leaf mask.\n"
        "Fill holes fills gaps inside; erase real holes again.\n"
        "Keep only the leaf blade, then press\n"
        "Confirm Leaf & Extract Veins to extract the veins."
    ),
    "vein_mask": (
        "Check the extracted vein mask.\n"
        "Adjust the threshold or use Clean Vein Mask if needed,\n"
        "and paint or erase to correct it."
    ),
    "orders": (
        "For 1° and 2°, choose the order in Trace as,\n"
        "then mark the base and tip with Mark Start & End.\n"
        "Check the path with Preview, then press Confirm & Paint.\n"
        "After all 1° and 2° veins, place boxes with Place 3° Boxes\n"
        "and paint 3° with Paint as only inside them.\n"
        "Hover over a heading or button for detailed steps.\n\n"
        "[Shortcuts: default settings]\n"
        "- V: show or hide the selected layer\n"
        "- Shift+V: flip all other layers (press again to undo)\n"
        "- Right-click: undo the last vertex while drawing a polygon\n"
        "- Ctrl+Z: undo a finished paint operation\n\n"
        "When painting with the lasso (polygon), press V\n"
        "to toggle the layer and check the original image."
    ),
    "leaf_area": (
        "Check the leaf area used for VLA.\n"
        "For an external value, match its measured region."
    ),
    "export": (
        "Check the output folder, then press\n"
        "Export Measurements to save the results."
    ),
    "settings": (
        "Open the settings file here,\n"
        "or restore the recommended values."
    ),
}


_NEXT_TIPS_EN = {
    "resume_button": "Open a new image with File > Open.\nResume saved work with Load Export / Resume.",
    "apply_scale_button": "First, set the image scale.\nEnter the DPI or another value and press Apply Scale.",
    "draw_roi": "Draw one rectangle or polygon around the area to analyze.\nLeave a little margin around the leaf and avoid dirt.",
    "add_roi_button": "The area is outlined.\nPress Add ROI to make the cropped image.",
    "apply_gaussian_button": "Next, press Apply Gaussian\nto make a noise-reduced image.",
    "otsu_button": "Check the smoothed image.\nIf it includes paper background, turn on the background option,\nthen press Apply Otsu to make the leaf mask.",
    "confirm_leaf_button": "Check that the cyan covers the whole blade, veins and lamina.\nFill holes fills gaps inside.\nWhen it is right, press Confirm Leaf & Extract Veins.",
    "leaf_holes": "Check that real holes, such as insect damage, were not filled.\nErase the holes you need back,\nthen press Confirm Leaf & Extract Veins.",
    "clean_mask_button": "Check the extracted veins.\nTidy them with Mask threshold or Clean Vein Mask if needed,\nthen go on to Create Order Labels.",
    "create_order_labels_button": "When the vein mask looks right,\npress Create Order Labels to paint the orders.",
    "mark_trace_button": "For 1° and 2°, choose the order in Trace as\nand mark one vein at a time with Mark Start & End.\nThen place the 3° boxes with Place 3° Boxes.",
    "box_place": "Click the centre of a 3° box.\nPut one in each third (bottom, middle, top),\nbeside the midrib, spanning two or more 2° veins.",
    "box_paint": "The boxes are placed; drag a centre to move it.\nChoose 3° tertiary in Paint as\nand paint the 3° veins inside the boxes.",
    "trace_start": "Click the base of the vein to trace (0 / 2).\nThen click the tip of the same vein.",
    "trace_end": "The base is marked (1 / 2).\nNow click the tip of the same vein.",
    "preview_trace_button": "Both points are marked. Check the path with Preview Selected Vein.\nTo move a point, drag its red marker with Select Points.",
    "confirm_trace_button": "Check that the cyan candidate follows the vein.\nIf it does, Confirm & Paint writes it to the order labels.",
    "manual_paint_button": "Choose the order in Paint as and paint.\nV toggles the layer; Ctrl+Z undoes painting.\nWhen done, check the leaf area and output folder.",
    "export_button": "Check the leaf area for VLA and the output folder,\nthen save the results with Export Measurements.",
    "next_leaf_button": "Your work is saved.\nKeep editing, or go to the next leaf with Next Leaf / Reset Analysis.",
    "working": "Working on it. Please wait until it finishes.\nThe next step will be shown afterwards.",
}


# Navigation chooses a message from the actual layers, using the same decision
# as the highlighted next button. The guide owns no analysis-stage flags.
STAGE_TIPS = {"en": _STAGE_TIPS_EN, "ja": _STAGE_TIPS_JA}
NEXT_TIPS = {"en": _NEXT_TIPS_EN, "ja": _NEXT_TIPS_JA}
SHOW_GUIDE_TEXT = {"en": "Show Guide", "ja": "ガイドを表示"}
HIDE_GUIDE_TEXT = {"en": "Hide guide", "ja": "ガイドを非表示"}


class SpeechBubble(QFrame):
    """Paint the message box and its tail as one continuous outline."""

    TAIL_HEIGHT = 20

    def outline(self):
        bottom = self.height() - self.TAIL_HEIGHT - 0.5
        body = QPainterPath()
        body.addRoundedRect(QRectF(0.5, 0.5, self.width() - 1, bottom - 0.5), 10, 10)
        tail = QPainterPath()
        tail.moveTo(self.width() - 88, bottom - 1)
        tail.lineTo(self.width() - 56, bottom - 1)
        tail.lineTo(self.width() - 92, self.height() - 0.5)
        tail.closeSubpath()
        return body.united(tail)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor("#a8a58b"))
        painter.setBrush(QColor("#fffde4"))
        painter.drawPath(self.outline())


class FolipukaAssistant(QWidget):
    """Overlay the current window; only the mascot handles drag events."""

    dismissed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("folipuka_assistant")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._host = parent
        self._drag_offset = None
        self._positioned = False
        self.language = "en"

        self.bubble = SpeechBubble(self)
        self.bubble.setObjectName("folipuka_bubble")
        self.bubble.setStyleSheet(
            "QFrame#folipuka_bubble {background: transparent; border: none;}"
            "QFrame#folipuka_bubble QLabel {color: #252525; background: transparent;}"
            "QFrame#folipuka_bubble QToolButton {color: #555; background: transparent;"
            "border: none;}"
            "QFrame#folipuka_bubble QScrollArea {background: transparent; border: none;}"
        )
        bubble_layout = QHBoxLayout(self.bubble)
        bubble_layout.setContentsMargins(10, 8, 10, 8 + SpeechBubble.TAIL_HEIGHT)
        self.close_button = QToolButton()
        self.close_button.setText("×")
        self.close_button.setFixedSize(16, 16)
        self.close_button.setToolTip(HIDE_GUIDE_TEXT[self.language])
        self.close_button.clicked.connect(self.dismissed.emit)
        self.message = QLabel(STAGE_TIPS[self.language]["image"])
        self.message.setWordWrap(True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        # Long messages scroll inside the bubble so the guide fits a small window.
        self.message_area = QScrollArea()
        self.message_area.setFrameShape(QFrame.Shape.NoFrame)
        self.message_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.message_area.setWidget(self.message)
        self.message.setAutoFillBackground(False)
        self.message_area.viewport().setAutoFillBackground(False)
        bubble_layout.addWidget(self.message_area, 1)
        bubble_layout.addWidget(self.close_button, alignment=Qt.AlignmentFlag.AlignTop)

        self.mascot = QLabel(self)
        self.mascot.setObjectName("folipuka_mascot")
        pixmap = QPixmap(str(Path(__file__).parents[1] / "assets" / "folipuka.png"))
        self.mascot.setPixmap(pixmap.scaled(
            128, 128,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        ))
        self.mascot.setFixedSize(128, 128)
        self.mascot.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.mascot.setCursor(Qt.CursorShape.OpenHandCursor)
        self.mascot.setToolTip("ドラッグで移動 / Drag to move")
        self.mascot.installEventFilter(self)
        self.bubble.installEventFilter(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.bubble)
        layout.addWidget(self.mascot, alignment=Qt.AlignmentFlag.AlignRight)
        self.setFixedWidth(260)
        self.hide()

    def show_on(self, host):
        """Follow the dock into its current window, including floating docks."""
        if host is not self._host:
            self._host.removeEventFilter(self)
            self.setParent(host)
            self._host = host
            self._positioned = False
        host.installEventFilter(self)
        self._fit_text()
        if not self._positioned:
            self.move(host.width() - self.width() - 20,
                      host.height() - self.height() - 30)
            self._positioned = True
        self._clamp_position()
        self.show()
        self.raise_()

    def set_language(self, language):
        """Switch the message language; the caller re-chooses the message."""
        if language not in STAGE_TIPS:
            raise ValueError(f"Unsupported guide language: {language}")
        self.language = language
        self.close_button.setToolTip(HIDE_GUIDE_TEXT[language])

    def set_stage(self, stage, expanded=True):
        if expanded:
            self.set_message(STAGE_TIPS[self.language][stage], force=True)

    def set_message(self, message, *, force=False):
        """Update only changed text, preserving visibility and the dragged position."""
        if not force and self.message.text() == message:
            return
        self.message.setText(message)
        self.message_area.verticalScrollBar().setValue(0)
        self._fit_text()
        self._clamp_position()

    def _fit_text(self):
        """Size the bubble to the wrapped text, scrolling it if the window is too short."""
        self.ensurePolished()
        layout = self.bubble.layout()
        margins = layout.contentsMargins()
        text_width = (
            self.width() - margins.left() - margins.right()
            - self.close_button.width() - layout.spacing()
        )
        available = max(
            self.parentWidget().height() - self.mascot.height()
            - margins.top() - margins.bottom(),
            3 * self.message.fontMetrics().lineSpacing(),
        )
        text_height = self._text_height(text_width)
        scrolling = text_height > available
        scrollbar_width = 0
        if scrolling:
            # The scroll bar plus a small gap so the text does not touch it.
            scrollbar_width = self.message_area.verticalScrollBar().sizeHint().width() + 4
            text_width -= scrollbar_width
            text_height = self._text_height(text_width)
        self.message_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOn if scrolling
            else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.message.setFixedSize(text_width, text_height)
        self.message_area.setFixedSize(text_width + scrollbar_width, min(text_height, available))
        layout.invalidate()
        self.bubble.setFixedHeight(layout.sizeHint().height())
        self.setFixedHeight(self.bubble.height() + self.mascot.height())
        self.layout().activate()
        layout.activate()
        self._update_mask()

    def _text_height(self, width):
        # A label measures no smaller than its minimum size, so release the
        # previous fixed size first; otherwise the bubble never shrinks.
        self.message.setMinimumSize(0, 0)
        self.message.setMaximumSize(16777215, 16777215)
        return self.message.heightForWidth(width)

    def _clamp_position(self):
        host = self.parentWidget()
        self.move(
            max(0, min(self.x(), host.width() - self.width())),
            max(0, min(self.y(), host.height() - self.height())),
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_mask()

    def _update_mask(self):
        # Blank space around the dolphin must not intercept leaf editing.
        region = QRegion(self.bubble.outline().toFillPolygon().toPolygon())
        region.translate(self.bubble.pos())
        pixmap = self.mascot.pixmap()
        if pixmap is not None and not pixmap.isNull():
            region |= QRegion(pixmap.mask()).translated(self.mascot.pos())
        self.setMask(region)

    def eventFilter(self, watched, event):
        # Qt may deliver final events while Python attributes are being cleared.
        if (watched is getattr(self, "bubble", None)
                or watched is getattr(self, "mascot", None)):
            if event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
                self._update_mask()
        if watched is getattr(self, "_host", None) and event.type() == QEvent.Type.Resize:
            self._fit_text()
            self._clamp_position()
        if watched is getattr(self, "mascot", None):
            if (event.type() == QEvent.Type.MouseButtonPress
                    and event.button() == Qt.MouseButton.LeftButton):
                self._drag_offset = event.globalPos() - self.mapToGlobal(QPoint())
                self.mascot.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.raise_()
                return True
            if event.type() == QEvent.Type.MouseMove and self._drag_offset is not None:
                target = event.globalPos() - self._drag_offset
                self.move(self.parentWidget().mapFromGlobal(target))
                self._clamp_position()
                return True
            if (event.type() == QEvent.Type.MouseButtonRelease
                    and event.button() == Qt.MouseButton.LeftButton):
                self._drag_offset = None
                self.mascot.setCursor(Qt.CursorShape.OpenHandCursor)
                return True
        return super().eventFilter(watched, event)
