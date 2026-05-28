from PySide6.QtCore import Qt, Signal, QPointF, QRectF
from PySide6.QtGui import (QBrush, QPen, QColor, QCursor, QPainter,
                           QPixmap, QImage, QPolygonF)
from PySide6.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem,
    QGraphicsEllipseItem, QGraphicsPolygonItem, QGraphicsItem,
    QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QSplitter, QLabel,
    QSizePolicy
)
import numpy as np
import cv2


class CornerHandle(QGraphicsEllipseItem):
    """Draggable handle representing a corner of the cropping boundary."""

    def __init__(self, index: int, parent_canvas):
        self.radius = 12
        super().__init__(-self.radius, -self.radius, self.radius * 2, self.radius * 2)

        self.index = index
        self.canvas = parent_canvas

        self.setBrush(QBrush(QColor(99, 102, 241, 200)))
        self.setPen(QPen(QColor(255, 255, 255), 2))

        self.setFlags(
            QGraphicsItem.ItemIsMovable |
            QGraphicsItem.ItemSendsGeometryChanges |
            QGraphicsItem.ItemIgnoresTransformations
        )
        self.setCursor(QCursor(Qt.SizeAllCursor))
        self.setAcceptHoverEvents(True)

    def hoverEnterEvent(self, event):
        self.setBrush(QBrush(QColor(79, 70, 229, 255)))
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.setBrush(QBrush(QColor(99, 102, 241, 200)))
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        self._corners_before_drag = self.canvas.get_corners()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        corners_after_drag = self.canvas.get_corners()
        if not np.allclose(self._corners_before_drag, corners_after_drag):
            self.canvas.corners_drag_finished.emit(self._corners_before_drag)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.scene():
            new_pos = value
            rect = self.canvas.get_image_rect()
            if rect:
                x = max(rect.left(), min(new_pos.x(), rect.right()))
                y = max(rect.top(), min(new_pos.y(), rect.bottom()))
                new_pos = QPointF(x, y)
                self.canvas.on_handle_moved(self.index, new_pos)
                return new_pos
        return super().itemChange(change, value)


def _cv_to_pixmap(cv_image: np.ndarray) -> QPixmap:
    """Converts a BGR numpy array to a QPixmap."""
    rgb = cv2.cvtColor(cv_image, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    q_img = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(q_img)


class PageView(QGraphicsView):
    """Single-panel image view used inside the split-view container."""

    def __init__(self, label_text: str, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setBackgroundBrush(QBrush(QColor(18, 18, 20)))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAlignment(Qt.AlignCenter)
        self._pixmap_item = None

        # Floating label
        self._label = QLabel(label_text, self)
        self._label.setStyleSheet(
            "background: rgba(0,0,0,160); color: #818cf8; "
            "font-size: 11px; font-weight: bold; padding: 3px 8px; "
            "border-radius: 4px;"
        )
        self._label.adjustSize()
        self._label.move(8, 8)

    def set_pixmap(self, pixmap: QPixmap):
        self._scene.clear()
        self._pixmap_item = QGraphicsPixmapItem(pixmap)
        self._scene.addItem(self._pixmap_item)
        self._scene.setSceneRect(QRectF(pixmap.rect()))
        self.fitInView(self._pixmap_item, Qt.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._pixmap_item:
            self.fitInView(self._pixmap_item, Qt.KeepAspectRatio)

    def showEvent(self, event):
        super().showEvent(event)
        if self._pixmap_item:
            self.fitInView(self._pixmap_item, Qt.KeepAspectRatio)

    def wheelEvent(self, event):
        zoom_in_factor = 1.15
        zoom_out_factor = 0.85
        old_pos = self.mapToScene(event.position().toPoint())
        if event.angleDelta().y() > 0:
            zoom_factor = zoom_in_factor
        else:
            zoom_factor = zoom_out_factor
        current_scale = self.transform().m11()
        new_scale = current_scale * zoom_factor
        if 0.15 < new_scale < 15.0:
            self.scale(zoom_factor, zoom_factor)
            new_pos = self.mapToScene(event.position().toPoint())
            delta = new_pos - old_pos
            self.translate(delta.x(), delta.y())

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._pan_start = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if hasattr(self, "_pan_start") and self._pan_start is not None:
            delta = event.position().toPoint() - self._pan_start
            self._pan_start = event.position().toPoint()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._pan_start = None
            self.unsetCursor()
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class DocumentCanvas(QWidget):
    """
    Main canvas widget containing:
      - Single-view mode: interactive editor with draggable corner handles
      - Split-view mode: Before (original) on left, After (processed) on right
    """
    corners_changed = Signal(np.ndarray)
    corners_drag_finished = Signal(np.ndarray)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        # State
        self._cv_image = None
        self._corners = np.zeros((4, 2), dtype=np.float32)
        self._enhance_mode = "bw"
        self._split_active = False

        # Layout
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

        # Splitter holds both panels
        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._layout.addWidget(self._splitter)

        # ---- Before panel (always visible) = interactive editor ----
        self._before_container = QWidget()
        self._before_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        before_layout = QVBoxLayout(self._before_container)
        before_layout.setContentsMargins(0, 0, 0, 0)
        before_layout.setSpacing(0)

        self._editor = _EditorView(self)
        self._editor.corners_changed.connect(self.corners_changed)
        self._editor.corners_drag_finished.connect(self.corners_drag_finished)
        before_layout.addWidget(self._editor)
        self._splitter.addWidget(self._before_container)

        # ---- After panel (only in split mode) ----
        self._after_panel = PageView("AFTER  —  Processed Preview")
        self._after_panel.setVisible(False)
        self._splitter.addWidget(self._after_panel)

    # ---- Public API ----

    def set_image(self, cv_image: np.ndarray, corners: np.ndarray):
        """Load a page into the canvas."""
        self._cv_image = cv_image
        self._corners = corners.copy()
        self._editor.set_image(cv_image, corners)
        if self._split_active:
            self._refresh_after_panel()

    def set_enhance_mode(self, mode: str):
        """Update the enhancement mode used by the preview panel."""
        self._enhance_mode = mode
        if self._split_active and self._cv_image is not None:
            self._refresh_after_panel()

    def toggle_split_view(self, active: bool):
        """Show or hide the before/after split view."""
        self._split_active = active
        self._after_panel.setVisible(active)
        if active and self._cv_image is not None:
            self._refresh_after_panel()

    def set_splitter_orientation(self, orientation):
        """Update the orientation of the before/after split view."""
        self._splitter.setOrientation(orientation)

    def get_corners(self) -> np.ndarray:
        return self._editor.get_corners()

    # ---- Internal ----

    def _refresh_after_panel(self):
        """Renders the processed preview into the After panel."""
        try:
            from src.core.deskewer import deskew_page, enhance_image
            corners = self._editor.get_corners()
            warped = deskew_page(self._cv_image, corners)
            enhanced = enhance_image(warped, self._enhance_mode)
            pixmap = _cv_to_pixmap(enhanced)
            self._after_panel.set_pixmap(pixmap)
        except Exception as e:
            print("Preview refresh failed:", e)

    def on_corners_updated(self, corners: np.ndarray):
        """Called when the editor handles are moved to refresh preview."""
        self._corners = corners.copy()
        if self._split_active:
            self._refresh_after_panel()


class _EditorView(QGraphicsView):
    """
    Internal interactive page editor with draggable corner handles.
    """
    corners_changed = Signal(np.ndarray)
    corners_drag_finished = Signal(np.ndarray)

    def __init__(self, canvas: DocumentCanvas, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._canvas = canvas
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)

        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setBackgroundBrush(QBrush(QColor(18, 18, 20)))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAlignment(Qt.AlignCenter)

        self._pixmap_item = None
        self._polygon_item = None
        self._handles = []
        self._corner_pts = np.zeros((4, 2), dtype=np.float32)
        self._updating = False

        # "BEFORE" floating label
        self._label = QLabel("BEFORE  —  Adjust Handles", self)
        self._label.setStyleSheet(
            "background: rgba(0,0,0,160); color: #818cf8; "
            "font-size: 11px; font-weight: bold; padding: 3px 8px; "
            "border-radius: 4px;"
        )
        self._label.adjustSize()
        self._label.move(8, 8)

    def get_image_rect(self) -> QRectF:
        if self._pixmap_item:
            return self._pixmap_item.pixmap().rect()
        return None

    def set_image(self, cv_image: np.ndarray, corners: np.ndarray):
        pixmap = _cv_to_pixmap(cv_image)
        h_px, w_px = cv_image.shape[:2]

        self._scene.clear()
        self._handles = []
        self._polygon_item = None

        self._pixmap_item = QGraphicsPixmapItem(pixmap)
        self._scene.addItem(self._pixmap_item)
        self._scene.setSceneRect(QRectF(0, 0, w_px, h_px))

        self._polygon_item = QGraphicsPolygonItem()
        self._polygon_item.setPen(QPen(QColor(99, 102, 241), 3, Qt.SolidLine))
        self._polygon_item.setBrush(QBrush(QColor(99, 102, 241, 40)))
        self._scene.addItem(self._polygon_item)

        self._corner_pts = corners.copy()
        self._updating = True
        for i in range(4):
            handle = CornerHandle(i, self)
            handle.setPos(QPointF(corners[i][0], corners[i][1]))
            self._scene.addItem(handle)
            self._handles.append(handle)
        self._updating = False

        self._update_polygon()
        self.fitInView(self._pixmap_item, Qt.KeepAspectRatio)

    def on_handle_moved(self, index: int, new_pos: QPointF):
        if self._updating:
            return
        self._corner_pts[index] = [new_pos.x(), new_pos.y()]
        self._update_polygon()
        self.corners_changed.emit(self._corner_pts)
        self._canvas.on_corners_updated(self._corner_pts)

    def _update_polygon(self):
        if not self._polygon_item or len(self._handles) < 4:
            return
        poly = QPolygonF()
        for h in self._handles:
            poly.append(h.pos())
        self._polygon_item.setPolygon(poly)

    def get_corners(self) -> np.ndarray:
        return self._corner_pts.copy()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._pixmap_item:
            self.fitInView(self._pixmap_item, Qt.KeepAspectRatio)

    def showEvent(self, event):
        super().showEvent(event)
        if self._pixmap_item:
            self.fitInView(self._pixmap_item, Qt.KeepAspectRatio)

    def wheelEvent(self, event):
        zoom_in_factor = 1.15
        zoom_out_factor = 0.85
        old_pos = self.mapToScene(event.position().toPoint())
        if event.angleDelta().y() > 0:
            zoom_factor = zoom_in_factor
        else:
            zoom_factor = zoom_out_factor
        current_scale = self.transform().m11()
        new_scale = current_scale * zoom_factor
        if 0.15 < new_scale < 15.0:
            self.scale(zoom_factor, zoom_factor)
            new_pos = self.mapToScene(event.position().toPoint())
            delta = new_pos - old_pos
            self.translate(delta.x(), delta.y())

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._pan_start = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if hasattr(self, "_pan_start") and self._pan_start is not None:
            delta = event.position().toPoint() - self._pan_start
            self._pan_start = event.position().toPoint()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._pan_start = None
            self.unsetCursor()
            event.accept()
        else:
            super().mouseReleaseEvent(event)
