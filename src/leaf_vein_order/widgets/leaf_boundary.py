"""Keep editable vein masks inside the last confirmed leaf region."""

import numpy as np


class LeafBoundary:
    """描画前に葉身外への書き込みを除き、一括代入にも同じ境界を適用する。

    編集中のleaf_maskではなく、確定時の独立した配列を使う。
    葉身の再確定・葉脈の再抽出は行わず、内側のマスクと次数ラベルを保つ。
    """

    def __init__(self, layers):
        self.layers = layers
        self.installed = {}
        self.clipping = set()
        layers.viewer.layers.events.removed.connect(self._removed)

    def _leaf(self, mask):
        crop = self.layers.mask_to_crop.get(id(mask))
        leaf = self.layers.leaf_masks.get(id(crop))
        if leaf is None or leaf.shape != np.shape(mask.data):
            return None
        return leaf

    def install(self, mask):
        """同じマスクへの接続は1回だけ。既存のはみ出しも範囲外だけ除去する。"""
        if id(mask) not in self.installed:
            original = mask.data_setitem

            def bounded_write(indices, value, refresh=True):
                if np.asarray(value).ndim == 0 and value == 0:
                    return original(indices, value, refresh)
                leaf = self._leaf(mask)
                if leaf is None:
                    return None  # 確定範囲がなければ非ゼロの描画は許可しない。
                inside = np.asarray(leaf[indices], dtype=bool)
                values = np.asarray(value)
                keep = inside | (values == 0)  # 葉身外でも消去はできる。
                if not np.any(keep):
                    return None
                coords = tuple(np.atleast_1d(axis) for axis in indices)
                if not np.all(keep):
                    coords = tuple(axis[keep] for axis in coords)
                    if values.ndim:
                        values = values[keep]
                return original(coords, values, refresh)

            def clip_event(event):
                self.clip(mask)

            self.installed[id(mask)] = (mask, original, clip_event)
            mask.data_setitem = bounded_write
            mask.events.data.connect(clip_event)
            mask.events.labels_update.connect(clip_event)
        self.clip(mask)

    def clip(self, mask):
        """範囲外を0にする。data代入に伴うイベントの再入を抑止する。"""
        if id(mask) in self.clipping:
            return
        leaf = self._leaf(mask)
        if leaf is None:
            return
        data = np.asarray(mask.data)
        outside = (data > 0) & ~leaf
        count = int(outside.sum())
        if not count:
            return
        clipped = data.copy()
        clipped[outside] = 0
        self.clipping.add(id(mask))
        try:
            mask.data = clipped
        finally:
            self.clipping.discard(id(mask))
        # 既存の次数同期処理が、消えた葉脈に対応するラベルだけを除く。
        record = self.layers.processing(mask)
        record["outside_leaf_pixels_removed"] = record.get("outside_leaf_pixels_removed", 0) + count
        self.layers.record_processing(mask, record)

    def _removed(self, event):
        entry = self.installed.pop(id(event.value), None)
        if entry is not None:
            mask, original, callback = entry
            mask.data_setitem = original
            mask.events.data.disconnect(callback)
            mask.events.labels_update.disconnect(callback)
        self.clipping.discard(id(event.value))
