import os
import numpy as np
import cv2
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton,
    QListWidget, QListWidgetItem, QFileDialog, QLabel, QComboBox,
    QMessageBox, QFrame, QSplitter, QProgressBar, QCheckBox, QApplication,
    QDialog, QTabWidget, QFormLayout, QDoubleSpinBox, QSlider, QLineEdit,
    QDialogButtonBox, QSpinBox
)
from PySide6.QtGui import QIcon, QColor, QKeySequence, QShortcut, QPixmap, QPainter, QBrush, QPen, QImage

from src.gui.canvas import DocumentCanvas
from src.gui.styles import DARK_THEME_QSS
from src.core.pdf_processor import (
    get_page_count, extract_pdf_page_as_image, compile_images_to_pdf, get_pdf_info_html
)
from src.core.detector import detect_document_corners_with_confidence
from src.core.deskewer import deskew_page, enhance_image
from src.core.workers import AutocropWorker, ExportWorker, ThumbnailWorker, BatchExportWorker


# ---- Confidence badge colour helper ----
def confidence_label(conf: float) -> str:
    if conf >= 0.75:
        return "🟢"
    elif conf >= 0.4:
        return "🟡"
    else:
        return "🔴"


class MainWindow(QMainWindow):
    """
    Main Application Window.
    Features: QThread background processing, before/after split-view,
    batch folder import, confidence badges, lossless PNG export.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Antigravity PDF Cropper & Deskewer")
        self.resize(1400, 850)
        self.setAcceptDrops(True)

        # Load persisted settings or use defaults
        from PySide6.QtCore import QSettings
        self.settings = QSettings("Antigravity", "PDFCropper")
        self.default_filter = self.settings.value("default_filter", "bw")
        self.default_dpi = self.settings.value("default_dpi", "Auto")
        self.export_suffix = self.settings.value("export_suffix", "_cropped")
        self.jpeg_quality = int(self.settings.value("jpeg_quality", 92))
        self.lossless_default = self.settings.value("lossless", "false") == "true" or self.settings.value("lossless", False) is True
        self.skip_blank_default = self.settings.value("skip_blank", "false") == "true" or self.settings.value("skip_blank", False) is True
        self.std_dev_threshold = float(self.settings.value("std_dev_threshold", 10.0))
        self.edge_density_threshold = float(self.settings.value("edge_density_threshold", 0.0005))
        self.split_orientation = self.settings.value("split_orientation", "horizontal")

        # Apply saved theme (Phase 4.4)
        theme = self.settings.value("theme", "dark")
        self.apply_theme(theme)

        # App State
        self.pdf_paths = []          # List of all imported PDF paths (multi-file support)
        self.pdf_path = None         # Currently active PDF path
        self.total_pages = 0
        self.current_page_idx = -1
        self.page_order = []         # Visual page sequence map (Phase 4.2)
        self.pdf_metadata = {}       # PDF path -> metadata dict (Phase 4.3)
        self.pdf_doc = None          # Cached fitz.Document handle (Phase 5.2)

        from PySide6.QtCore import QMutex
        self.cache_mutex = QMutex()  # Thread sync mutex (Phase 2.3)

        self.page_image_cache = {}   # (pdf_path, page_idx) -> (cv_image, zoom)
        self.page_corners_cache = {} # (pdf_path, page_idx) -> np.ndarray (4,2)
        self.page_confidence = {}    # (pdf_path, page_idx) -> float
        self.page_history = {}       # (pdf_path, page_idx) -> {"undo": [], "redo": []}
        self.page_thumbnail_cache = {} # (pdf_path, page_idx) -> QImage (Task 6)

        # Background workers (kept as refs to prevent GC)
        self._autocrop_worker = None
        self._export_worker = None

        self.init_ui()

    # =========================================================================
    # UI Construction
    # =========================================================================

    def init_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal, self)
        main_layout.addWidget(splitter)

        # ---- SIDEBAR ----
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(290)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(16, 20, 16, 20)
        sidebar_layout.setSpacing(10)

        # Title
        title_label = QLabel("Antigravity Cropper")
        title_label.setObjectName("titleLabel")
        subtitle = QLabel("Offline Document Deskewer")
        subtitle.setStyleSheet("color:#818cf8;font-size:11px;font-weight:bold;")
        sidebar_layout.addWidget(title_label)
        sidebar_layout.addWidget(subtitle)
        sidebar_layout.addSpacing(8)

        # ---- Tabs Widget ----
        self.tabs = QTabWidget()
        sidebar_layout.addWidget(self.tabs)

        # --- TAB 1: Pages ---
        tab_pages = QWidget()
        tab_pages_layout = QVBoxLayout(tab_pages)
        tab_pages_layout.setContentsMargins(0, 4, 0, 4)
        tab_pages_layout.setSpacing(8)

        # --- Import buttons ---
        import_section = QLabel("Import")
        import_section.setObjectName("sectionHeader")
        tab_pages_layout.addWidget(import_section)

        import_layout = QHBoxLayout()
        import_layout.setSpacing(6)
        
        import_pdf_btn = QPushButton("File")
        import_pdf_btn.setObjectName("primaryBtn")
        import_pdf_btn.clicked.connect(self.on_import_pdf)
        import_layout.addWidget(import_pdf_btn)

        import_folder_btn = QPushButton("Folder")
        import_folder_btn.clicked.connect(self.on_import_folder)
        import_layout.addWidget(import_folder_btn)
        tab_pages_layout.addLayout(import_layout)

        # --- PDF Queue list ---
        queue_header = QLabel("PDF Queue")
        queue_header.setObjectName("sectionHeader")
        tab_pages_layout.addWidget(queue_header)

        self.pdf_list = QListWidget()
        self.pdf_list.setFixedHeight(110)
        self.pdf_list.currentRowChanged.connect(self.on_pdf_selected_from_queue)
        tab_pages_layout.addWidget(self.pdf_list)

        # --- Page list ---
        pages_header = QLabel("Document Pages")
        pages_header.setObjectName("sectionHeader")
        tab_pages_layout.addWidget(pages_header)

        self.page_list = QListWidget()
        self.page_list.setViewMode(QListWidget.IconMode)
        self.page_list.setResizeMode(QListWidget.Adjust)
        
        # Enable Internal drag-and-drop reordering (Phase 4.2)
        from PySide6.QtWidgets import QAbstractItemView
        self.page_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.page_list.setMovement(QListWidget.Snap)
        self.page_list.model().rowsMoved.connect(self.on_page_reordered)
        
        self.page_list.setGridSize(QSize(110, 150))
        self.page_list.setIconSize(QSize(90, 110))
        self.page_list.setSpacing(6)
        self.page_list.currentRowChanged.connect(self.on_page_selected)
        self.page_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.page_list.customContextMenuRequested.connect(self.show_page_list_context_menu)
        tab_pages_layout.addWidget(self.page_list)

        # --- Auto-crop ---
        self.autocrop_all_btn = QPushButton("Auto-crop All Pages")
        self.autocrop_all_btn.clicked.connect(self.on_autocrop_all)
        self.autocrop_all_btn.setEnabled(False)
        tab_pages_layout.addWidget(self.autocrop_all_btn)

        self.tabs.addTab(tab_pages, "📁 Pages")

        # --- TAB 2: Settings ---
        tab_settings = QWidget()
        tab_settings_layout = QVBoxLayout(tab_settings)
        tab_settings_layout.setContentsMargins(0, 4, 0, 4)
        tab_settings_layout.setSpacing(8)

        # --- Enhancement settings ---
        params_header = QLabel("Enhancement Settings")
        params_header.setObjectName("sectionHeader")
        tab_settings_layout.addWidget(params_header)

        filter_label = QLabel("Scan Enhancement Mode:")
        filter_label.setStyleSheet("color:#9ca3af;font-size:12px;")
        tab_settings_layout.addWidget(filter_label)

        self.filter_combo = QComboBox()
        self.filter_combo.addItem("Clean B&W Scan", "bw")
        self.filter_combo.addItem("Enhanced Grayscale", "grayscale")
        self.filter_combo.addItem("Color (Deskew Only)", "color")
        self.filter_combo.setCurrentIndex(self.filter_combo.findData(self.default_filter))
        self.filter_combo.currentIndexChanged.connect(self.on_filter_changed)
        tab_settings_layout.addWidget(self.filter_combo)

        # Output DPI Selection
        dpi_label = QLabel("Output Rendering DPI:")
        dpi_label.setStyleSheet("color:#9ca3af;font-size:12px;margin-top:5px;")
        tab_settings_layout.addWidget(dpi_label)

        self.dpi_combo = QComboBox()
        self.dpi_combo.addItem("Auto (Original)", "Auto")
        self.dpi_combo.addItem("150 DPI (Fast/Web)", 150.0)
        self.dpi_combo.addItem("200 DPI (Standard)", 200.0)
        self.dpi_combo.addItem("300 DPI (High)", 300.0)
        self.dpi_combo.addItem("600 DPI (Archival)", 600.0)
        
        dpi_val = self.default_dpi
        if dpi_val != "Auto":
            try:
                dpi_val = float(dpi_val)
            except:
                pass
        self.dpi_combo.setCurrentIndex(self.dpi_combo.findData(dpi_val))
        self.dpi_combo.currentIndexChanged.connect(self.on_dpi_changed)
        tab_settings_layout.addWidget(self.dpi_combo)

        # Split View Orientation Selection
        split_orientation_label = QLabel("Split View Layout:")
        split_orientation_label.setStyleSheet("color:#9ca3af;font-size:12px;margin-top:5px;")
        tab_settings_layout.addWidget(split_orientation_label)

        self.split_orientation_combo = QComboBox()
        self.split_orientation_combo.addItem("Side-by-Side (Horizontal)", "horizontal")
        self.split_orientation_combo.addItem("Top-and-Bottom (Vertical)", "vertical")
        self.split_orientation_combo.setCurrentIndex(
            self.split_orientation_combo.findData(self.split_orientation)
        )
        self.split_orientation_combo.currentIndexChanged.connect(self.on_split_orientation_changed)
        tab_settings_layout.addWidget(self.split_orientation_combo)

        tab_settings_layout.addSpacing(10)

        # Lossless checkbox
        self.lossless_check = QCheckBox("Lossless PNG Export (larger file)")
        self.lossless_check.setStyleSheet("color:#d1d5db;font-size:12px;")
        self.lossless_check.setChecked(self.lossless_default)
        tab_settings_layout.addWidget(self.lossless_check)

        # Skip blank pages checkbox
        self.skip_blank_check = QCheckBox("Skip blank pages on export")
        self.skip_blank_check.setStyleSheet("color:#d1d5db;font-size:12px;")
        self.skip_blank_check.setChecked(self.skip_blank_default)
        tab_settings_layout.addWidget(self.skip_blank_check)

        tab_settings_layout.addStretch()
        self.tabs.addTab(tab_settings, "⚙️ Settings")

        # --- TAB 3: Export ---
        tab_export = QWidget()
        tab_export_layout = QVBoxLayout(tab_export)
        tab_export_layout.setContentsMargins(0, 4, 0, 4)
        tab_export_layout.setSpacing(8)

        # --- Export options ---
        export_header = QLabel("Export Options")
        export_header.setObjectName("sectionHeader")
        tab_export_layout.addWidget(export_header)

        self.export_curr_btn = QPushButton("Export Current Page")
        self.export_curr_btn.clicked.connect(self.on_export_current)
        self.export_curr_btn.setEnabled(False)
        tab_export_layout.addWidget(self.export_curr_btn)

        self.export_all_btn = QPushButton("Export All Pages")
        self.export_all_btn.setObjectName("primaryBtn")
        self.export_all_btn.clicked.connect(self.on_export_all)
        self.export_all_btn.setEnabled(False)
        tab_export_layout.addWidget(self.export_all_btn)

        self.export_batch_btn = QPushButton("Batch Export Queue")
        self.export_batch_btn.clicked.connect(self.on_export_batch)
        self.export_batch_btn.setEnabled(False)
        tab_export_layout.addWidget(self.export_batch_btn)

        # --- Progress bar ---
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet(
            "QProgressBar{border:1px solid #2d2d34;border-radius:4px;text-align:center;}"
            "QProgressBar::chunk{background-color:#6366f1;}"
        )
        tab_export_layout.addWidget(self.progress_bar)

        # Status label under progress bar
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color:#9ca3af;font-size:11px;")
        self.status_label.setWordWrap(True)
        tab_export_layout.addWidget(self.status_label)

        tab_export_layout.addStretch()
        self.tabs.addTab(tab_export, "📤 Export")

        sidebar_layout.addStretch()
        self.settings_btn = QPushButton("⚙️ Preferences")
        self.settings_btn.clicked.connect(self.on_open_settings)
        sidebar_layout.addWidget(self.settings_btn)

        splitter.addWidget(sidebar)

        # ---- MAIN CONTENT ----
        content_pane = QWidget()
        content_layout = QVBoxLayout(content_pane)
        content_layout.setContentsMargins(20, 20, 20, 20)
        content_layout.setSpacing(10)

        # Canvas header row
        header_row = QHBoxLayout()

        self.canvas_title = QLabel("No Document Loaded")
        self.canvas_title.setStyleSheet("font-size:15px;font-weight:600;color:#ffffff;")

        self.info_btn = QPushButton("ℹ️")
        self.info_btn.setToolTip("Show PDF metadata and resolution info")
        self.info_btn.setFixedWidth(36)
        self.info_btn.clicked.connect(self.on_show_metadata)
        self.info_btn.setEnabled(False)

        self.prev_page_btn = QPushButton("◀ Prev")
        self.prev_page_btn.setFixedWidth(80)
        self.prev_page_btn.clicked.connect(self.on_prev_page)
        self.prev_page_btn.setEnabled(False)

        self.rotate_btn = QPushButton("Rotate 90°")
        self.rotate_btn.setFixedWidth(100)
        self.rotate_btn.clicked.connect(self.on_rotate_page)
        self.rotate_btn.setEnabled(False)

        self.next_page_btn = QPushButton("Next ▶")
        self.next_page_btn.setFixedWidth(80)
        self.next_page_btn.clicked.connect(self.on_next_page)
        self.next_page_btn.setEnabled(False)

        self.split_btn = QPushButton("Preview Split ▶")
        self.split_btn.setFixedWidth(130)
        self.split_btn.setCheckable(True)
        self.split_btn.toggled.connect(self.on_toggle_split)
        self.split_btn.setEnabled(False)

        self.page_indicator = QLabel("")
        self.page_indicator.setObjectName("pageIndicator")
        self.page_indicator.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        header_row.addWidget(self.canvas_title)
        header_row.addWidget(self.info_btn)
        header_row.addStretch()
        header_row.addWidget(self.prev_page_btn)
        header_row.addWidget(self.rotate_btn)
        header_row.addWidget(self.next_page_btn)
        header_row.addWidget(self.split_btn)
        header_row.addWidget(self.page_indicator)
        content_layout.addLayout(header_row)

        # Canvas
        self.canvas = DocumentCanvas()
        self.canvas.corners_changed.connect(self.on_corners_changed)
        self.canvas.corners_drag_finished.connect(self.on_corners_drag_finished)
        self.canvas._editor.setContextMenuPolicy(Qt.CustomContextMenu)
        self.canvas._editor.customContextMenuRequested.connect(self.show_canvas_context_menu)
        content_layout.addWidget(self.canvas, 1)

        # Apply initial split view orientation (Phase 6)
        if self.split_orientation == "vertical":
            self.canvas.set_splitter_orientation(Qt.Vertical)
        else:
            self.canvas.set_splitter_orientation(Qt.Horizontal)

        # Shortcuts
        self.undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.undo_shortcut.activated.connect(self.undo_action)
        self.redo_shortcut = QShortcut(QKeySequence("Ctrl+Y"), self)
        self.redo_shortcut.activated.connect(self.redo_action)

        # Phase 3.1: Keyboard Shortcuts
        self.import_shortcut = QShortcut(QKeySequence("Ctrl+O"), self)
        self.import_shortcut.activated.connect(self.on_import_pdf)
        self.export_curr_shortcut = QShortcut(QKeySequence("Ctrl+E"), self)
        self.export_curr_shortcut.activated.connect(self.on_export_current)
        self.export_all_shortcut = QShortcut(QKeySequence("Ctrl+Shift+E"), self)
        self.export_all_shortcut.activated.connect(self.on_export_all)

        # Footer tip
        footer = QLabel(
            "Tip: Drag the corner handles to fine-tune the crop region. "
            "Use 'Preview Split' to compare original vs processed output."
        )
        footer.setWordWrap(True)
        footer.setStyleSheet("color:#6b7280;font-size:11px;font-style:italic;")
        content_layout.addWidget(footer)

        splitter.addWidget(content_pane)
        splitter.setSizes([290, 910])

    # =========================================================================
    # Import
    # =========================================================================

    def on_import_pdf(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open Scanned PDF File", "", "PDF Files (*.pdf)"
        )
        if file_path:
            self.pdf_paths = [file_path]
            self._update_pdf_list()
            self._load_pdf(file_path)

    def on_import_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder Containing PDFs")
        if not folder:
            return

        pdf_files = sorted([
            os.path.join(folder, f)
            for f in os.listdir(folder)
            if f.lower().endswith(".pdf")
        ])
        if not pdf_files:
            QMessageBox.information(self, "No PDFs Found", "No PDF files were found in the selected folder.")
            return

        self.pdf_paths = pdf_files
        self._update_pdf_list()
        self._load_pdf(pdf_files[0])
        self.statusBar().showMessage(f"Loaded {len(pdf_files)} PDFs from folder. Showing first file.", 5000)

    def _load_pdf(self, file_path: str):
        """Core loader: resets state and populates the page list for a single PDF."""
        self.pdf_path = file_path
        self.current_page_idx = -1
        self.canvas_title.setText(os.path.basename(file_path))

        try:
            if self.pdf_doc:
                try:
                    self.pdf_doc.close()
                except Exception:
                    pass
            import fitz
            self.pdf_doc = fitz.open(file_path)
            self.total_pages = get_page_count(file_path, doc=self.pdf_doc)
            self.page_order = list(range(self.total_pages))

            # Load metadata
            meta = self.pdf_doc.metadata
            self.pdf_metadata[file_path] = {
                "title": meta.get("title") or "",
                "author": meta.get("author") or "",
                "subject": meta.get("subject") or "",
                "creator": meta.get("creator") or ""
            }

            self.page_list.clear()

            # Start background thumbnail generator
            self.start_thumbnail_generation()

            for i in range(self.total_pages):
                item = QListWidgetItem(f"Page {i + 1}")
                item.setData(Qt.UserRole, i)  # Track original index
                self.page_list.addItem(item)
                
                # If confidence is already cached, show badge dot/text
                cache_key = (self.pdf_path, i)
                if cache_key in self.page_confidence:
                    self._update_page_badge(i, self.page_confidence[cache_key])

            self.export_curr_btn.setEnabled(True)
            self.export_all_btn.setEnabled(True)
            if hasattr(self, "export_batch_btn"):
                self.export_batch_btn.setEnabled(len(self.pdf_paths) > 0)
            self.info_btn.setEnabled(True)
            self.autocrop_all_btn.setEnabled(True)
            self.rotate_btn.setEnabled(True)
            self.split_btn.setEnabled(True)

            self.page_list.setCurrentRow(0)

            # Sync selection in PDF Queue list
            if hasattr(self, "pdf_list") and file_path in self.pdf_paths:
                idx = self.pdf_paths.index(file_path)
                self.pdf_list.blockSignals(True)
                self.pdf_list.setCurrentRow(idx)
                self.pdf_list.blockSignals(False)

        except Exception as e:
            QMessageBox.critical(self, "Error Loading PDF", f"Failed to load PDF file:\n{str(e)}")

    # =========================================================================
    # Page Selection
    # =========================================================================

    def on_page_selected(self, visual_idx: int):
        if visual_idx < 0 or visual_idx >= self.total_pages:
            return

        # Map visual index to original index (Phase 4.2)
        real_idx = self.page_order[visual_idx] if self.page_order else visual_idx
        self.current_page_idx = real_idx
        self.page_indicator.setText(f"Page {visual_idx + 1} of {self.total_pages}")

        # Update navigation buttons state
        self.prev_page_btn.setEnabled(visual_idx > 0)
        self.next_page_btn.setEnabled(visual_idx < self.total_pages - 1)

        try:
            img, zoom = self._get_page_image(real_idx)
            cache_key = (self.pdf_path, real_idx)

            if cache_key in self.page_corners_cache:
                corners = self.page_corners_cache[cache_key]
            else:
                corners, conf = detect_document_corners_with_confidence(img)
                self.cache_mutex.lock()
                try:
                    self.page_corners_cache[cache_key] = corners
                finally:
                    self.cache_mutex.unlock()
                self.page_confidence[cache_key] = conf
                self._update_page_badge(visual_idx, conf)

            self.canvas.set_image(img, corners)

        except Exception as e:
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Page Render Error", f"Failed to render PDF page:\n{str(e)}")

    def on_page_reordered(self, parent, start, end, destination, row):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self.sync_page_order_from_list)

    def sync_page_order_from_list(self):
        if not self.pdf_path:
            return
        new_order = []
        for i in range(self.page_list.count()):
            item = self.page_list.item(i)
            orig_idx = item.data(Qt.UserRole)
            new_order.append(orig_idx)
            
            # Update the text label visually to display sequential Page 1, Page 2...
            # but preserve confidence ratings
            conf = self.page_confidence.get((self.pdf_path, orig_idx))
            if conf is not None:
                item.setText(f"Page {i + 1}\n({int(conf * 100)}%)")
            else:
                item.setText(f"Page {i + 1}")
                
        self.page_order = new_order
        
        # Update page indicator in the UI to reflect new visual row
        if self.current_page_idx >= 0:
            try:
                visual_idx = self.page_order.index(self.current_page_idx)
                self.page_indicator.setText(f"Page {visual_idx + 1} of {self.total_pages}")
            except ValueError:
                pass

    def _get_page_image(self, index: int) -> tuple:
        cache_key = (self.pdf_path, index)
        
        self.cache_mutex.lock()
        try:
            cached_val = self.page_image_cache.get(cache_key)
        finally:
            self.cache_mutex.unlock()
            
        if cached_val is not None:
            return cached_val
            
        dpi_val = self.get_current_dpi_value()
        # Expensive render outside the lock, passing cached document handle (Phase 5.2)
        img, zoom = extract_pdf_page_as_image(self.pdf_path, index, dpi=dpi_val, doc=self.pdf_doc)
        
        self.cache_mutex.lock()
        try:
            self.page_image_cache[cache_key] = (img, zoom)
        finally:
            self.cache_mutex.unlock()
            
        return img, zoom

    def _update_page_badge(self, index: int, confidence: float):
        """Updates the page list item text and icon with confidence details."""
        item = self.page_list.item(index)
        if not item:
            return
            
        item.setText(f"Page {index + 1}\n({int(confidence * 100)}%)")
        
        cache_key = (self.pdf_path, index)
        if cache_key in self.page_thumbnail_cache:
            q_img = self.page_thumbnail_cache[cache_key]
            pixmap = QPixmap.fromImage(q_img)
            
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            
            if confidence >= 0.75:
                color = QColor(34, 197, 94) # Green
            elif confidence >= 0.4:
                color = QColor(234, 179, 8) # Yellow
            else:
                color = QColor(239, 68, 68) # Red
                
            painter.setBrush(QBrush(QColor(255, 255, 255)))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(pixmap.width() - 18, 4, 14, 14)
            
            painter.setBrush(QBrush(color))
            painter.drawEllipse(pixmap.width() - 16, 6, 10, 10)
            
            painter.end()
            item.setIcon(QIcon(pixmap))

    def start_thumbnail_generation(self):
        if hasattr(self, "_thumbnail_worker") and self._thumbnail_worker is not None:
            if self._thumbnail_worker.isRunning():
                self._thumbnail_worker.abort()
                self._thumbnail_worker.wait()
                
        self._thumbnail_worker = ThumbnailWorker(self.pdf_path, self.total_pages)
        self._thumbnail_worker.thumbnail_ready.connect(self._on_thumbnail_ready)
        self._thumbnail_worker.start()

    def _on_thumbnail_ready(self, index: int, q_img: QImage):
        cache_key = (self.pdf_path, index)
        self.page_thumbnail_cache[cache_key] = q_img
        
        item = self.page_list.item(index)
        if not item:
            return
            
        conf = self.page_confidence.get(cache_key, None)
        if conf is not None:
            self._update_page_badge(index, conf)
        else:
            pixmap = QPixmap.fromImage(q_img)
            item.setIcon(QIcon(pixmap))
            item.setText(f"Page {index + 1}")

    # =========================================================================
    # Auto-crop (threaded)
    # =========================================================================

    def on_autocrop_all(self):
        if not self.pdf_path:
            return

        self._set_busy(True, self.total_pages)
        self.status_label.setText("Detecting document corners...")

        self._autocrop_worker = AutocropWorker(
            self.pdf_path, self.total_pages,
            self.page_image_cache, self.page_corners_cache,
            dpi_value=self.get_current_dpi_value(),
            cache_mutex=self.cache_mutex
        )
        self._autocrop_worker.progress.connect(self._on_autocrop_progress)
        self._autocrop_worker.page_done.connect(self._on_autocrop_page_done)
        self._autocrop_worker.finished.connect(self._on_autocrop_finished)
        self._autocrop_worker.error.connect(self._on_worker_error)
        self._autocrop_worker.start()

    def _on_autocrop_progress(self, page_idx: int, message: str):
        self.progress_bar.setValue(page_idx)
        self.status_label.setText(message)
        QApplication.processEvents()

    def _on_autocrop_page_done(self, index: int, corners, confidence: float):
        corners_arr = np.array(corners, dtype=np.float32)
        cache_key = (self.pdf_path, index)
        self.page_corners_cache[cache_key] = corners_arr
        self.page_confidence[cache_key] = confidence
        self._update_page_badge(index, confidence)

    def _on_autocrop_finished(self):
        self.progress_bar.setValue(self.total_pages)
        self.status_label.setText("Auto-crop detection complete!")
        self._set_busy(False, self.total_pages)
        if self.current_page_idx >= 0:
            visual_idx = self.page_order.index(self.current_page_idx) if self.page_order else self.current_page_idx
            self.on_page_selected(visual_idx)

    # =========================================================================
    # Export current (single threaded — fast, single page)
    # =========================================================================

    def on_export_current(self):
        if self.current_page_idx < 0 or not self.pdf_path:
            return

        dir_name = os.path.dirname(self.pdf_path)
        base_name = os.path.splitext(os.path.basename(self.pdf_path))[0]
        ext = "pdf"
        save_path = os.path.join(dir_name, f"{base_name}_page_{self.current_page_idx + 1}_cropped.{ext}")

        try:
            print(f"[EXPORT_CURRENT] saving to: {save_path}")
            self.statusBar().showMessage("Processing page...")
            img, zoom = self._get_page_image(self.current_page_idx)
            cache_key = (self.pdf_path, self.current_page_idx)
            corners = self.page_corners_cache[cache_key]
            mode = self.filter_combo.currentData()
            lossless = self.lossless_check.isChecked()

            warped = deskew_page(img, corners)
            enhanced = enhance_image(warped, mode)
            
            # Compile single page with metadata (Phase 4.3)
            compile_images_to_pdf(
                [(enhanced, zoom)], 
                save_path, 
                lossless=lossless, 
                jpeg_quality=self.jpeg_quality,
                metadata=self.pdf_metadata.get(self.pdf_path)
            )

            self.statusBar().showMessage(f"Saved: {os.path.basename(save_path)}", 5000)
            QMessageBox.information(
                self, "Export Complete",
                f"Page saved to:\n{save_path}"
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.statusBar().clearMessage()
            QMessageBox.critical(self, "Export Failed", f"An error occurred:\n{str(e)}")

    # =========================================================================
    # Export all (threaded)
    # =========================================================================

    def on_export_all(self):
        if not self.pdf_path:
            return

        dir_name = os.path.dirname(self.pdf_path)
        base_name = os.path.splitext(os.path.basename(self.pdf_path))[0]
        suffix = self.export_suffix
        save_path = os.path.join(dir_name, f"{base_name}{suffix}.pdf")

        print(f"[EXPORT_ALL] saving to: {save_path}")
        self._set_busy(True, self.total_pages)
        self.status_label.setText("Starting export...")

        self._export_worker = ExportWorker(
            pdf_path=self.pdf_path,
            save_path=save_path,
            total_pages=self.total_pages,
            page_cache=self.page_image_cache,
            corners_cache=self.page_corners_cache,
            enhance_mode=self.filter_combo.currentData(),
            lossless=self.lossless_check.isChecked(),
            dpi_value=self.get_current_dpi_value(),
            skip_blank=self.skip_blank_check.isChecked(),
            std_dev_thresh=self.std_dev_threshold,
            edge_density_thresh=self.edge_density_threshold,
            jpeg_quality=self.jpeg_quality,
            cache_mutex=self.cache_mutex,
            page_order=self.page_order
        )
        self._export_worker.pdf_metadata = self.pdf_metadata
        self._export_worker.progress.connect(self._on_export_progress)
        self._export_worker.finished.connect(self._on_export_finished)
        self._export_worker.error.connect(self._on_worker_error)
        self._export_worker.start()

    def _on_export_progress(self, page_idx: int, message: str):
        self.progress_bar.setValue(page_idx)
        self.status_label.setText(message)
        QApplication.processEvents()

    def _on_export_finished(self, save_path: str):
        self.progress_bar.setValue(self.total_pages)
        self.status_label.setText(f"Saved!")
        self._set_busy(False, self.total_pages)
        self.statusBar().showMessage(f"Saved: {os.path.basename(save_path)}", 5000)
        QMessageBox.information(
            self, "Export Complete",
            f"All {self.total_pages} pages exported to:\n{save_path}"
        )

    def _on_worker_error(self, error_msg: str):
        self._set_busy(False, self.total_pages)
        self.status_label.setText("Error — see details.")
        QMessageBox.critical(self, "Error", f"An error occurred:\n{error_msg}")

    # =========================================================================
    # Rotate
    # =========================================================================

    def on_rotate_page(self):
        if self.current_page_idx < 0:
            return
        try:
            img, zoom = self._get_page_image(self.current_page_idx)
            cache_key = (self.pdf_path, self.current_page_idx)
            corners = self.page_corners_cache[cache_key]

            # Before rotating, push current state onto the undo stack (Phase 4.1)
            if cache_key not in self.page_history:
                self.page_history[cache_key] = {"undo": [], "redo": []}
            self.page_history[cache_key]["undo"].append({
                "type": "rotate",
                "corners": corners.copy(),
                "image": img.copy()
            })
            self.page_history[cache_key]["redo"].clear()

            rotated_img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
            h, w = img.shape[:2]
            rotated_corners = np.column_stack(
                (h - corners[:, 1], corners[:, 0])
            ).astype(np.float32)

            self.cache_mutex.lock()
            try:
                self.page_image_cache[cache_key] = (rotated_img, zoom)
                self.page_corners_cache[cache_key] = rotated_corners
            finally:
                self.cache_mutex.unlock()
                
            self.canvas.set_image(rotated_img, rotated_corners)

        except Exception as e:
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Rotation Error", f"Failed to rotate page:\n{str(e)}")

    def on_prev_page(self):
        row = self.page_list.currentRow()
        if row > 0:
            self.page_list.setCurrentRow(row - 1)

    def on_next_page(self):
        row = self.page_list.currentRow()
        if row < self.page_list.count() - 1:
            self.page_list.setCurrentRow(row + 1)

    # =========================================================================
    # Split-view toggle
    # =========================================================================

    def on_toggle_split(self, checked: bool):
        self.split_btn.setText("Preview Split ◀" if checked else "Preview Split ▶")
        self.canvas.set_enhance_mode(self.filter_combo.currentData())
        self.canvas.toggle_split_view(checked)

    def on_filter_changed(self):
        self.canvas.set_enhance_mode(self.filter_combo.currentData())

    def on_split_orientation_changed(self):
        orientation_str = self.split_orientation_combo.currentData()
        self.split_orientation = orientation_str
        self.settings.setValue("split_orientation", orientation_str)
        if orientation_str == "vertical":
            self.canvas.set_splitter_orientation(Qt.Vertical)
        else:
            self.canvas.set_splitter_orientation(Qt.Horizontal)

    # =========================================================================
    # Corners change callback
    # =========================================================================

    def on_corners_changed(self, corners: np.ndarray):
        if self.current_page_idx >= 0:
            cache_key = (self.pdf_path, self.current_page_idx)
            self.page_corners_cache[cache_key] = corners.copy()

    # =========================================================================
    # Helpers
    # =========================================================================

    def _set_busy(self, busy: bool, max_val: int = 0):
        self.progress_bar.setMaximum(max_val)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(busy)
        self.autocrop_all_btn.setEnabled(not busy)
        self.export_all_btn.setEnabled(not busy)
        self.export_curr_btn.setEnabled(not busy)
        if hasattr(self, "export_batch_btn"):
            self.export_batch_btn.setEnabled(not busy and len(self.pdf_paths) > 0)
        
        if busy:
            self.prev_page_btn.setEnabled(False)
            self.next_page_btn.setEnabled(False)
            self.rotate_btn.setEnabled(False)
        else:
            self.rotate_btn.setEnabled(True)
            row = self.page_list.currentRow()
            self.prev_page_btn.setEnabled(row > 0)
            self.next_page_btn.setEnabled(row >= 0 and row < self.total_pages - 1)

        if not busy:
            self.status_label.setText("")

    # =========================================================================
    # Undo / Redo Corner History
    # =========================================================================

    def on_corners_drag_finished(self, old_corners: np.ndarray):
        idx = self.current_page_idx
        if idx < 0 or not self.pdf_path:
            return
        
        cache_key = (self.pdf_path, idx)
        if cache_key not in self.page_history:
            self.page_history[cache_key] = {"undo": [], "redo": []}
            
        # Push the old corners onto the undo stack (Phase 4.1)
        self.page_history[cache_key]["undo"].append({
            "type": "corners",
            "corners": old_corners.copy()
        })
        # Limit history size to e.g. 50 items
        if len(self.page_history[cache_key]["undo"]) > 50:
            self.page_history[cache_key]["undo"].pop(0)
            
        # Clear the redo stack on new drag action
        self.page_history[cache_key]["redo"].clear()

    def undo_action(self):
        idx = self.current_page_idx
        if idx < 0 or not self.pdf_path:
            return
            
        cache_key = (self.pdf_path, idx)
        if cache_key not in self.page_history:
            return
            
        stack = self.page_history[cache_key]
        if not stack["undo"]:
            self.statusBar().showMessage("Nothing to undo", 2000)
            return
            
        # Pop from undo
        prev_state = stack["undo"].pop()
        
        # Save current corners/image to redo stack before applying undo
        current_corners = self.page_corners_cache.get(cache_key)
        if current_corners is not None:
            if prev_state["type"] == "rotate":
                curr_img, curr_zoom = self._get_page_image(idx)
                stack["redo"].append({
                    "type": "rotate",
                    "corners": current_corners.copy(),
                    "image": curr_img.copy()
                })
            else:
                stack["redo"].append({
                    "type": "corners",
                    "corners": current_corners.copy()
                })
            
        # Update cache and reload on canvas
        try:
            self.cache_mutex.lock()
            try:
                if prev_state["type"] == "rotate":
                    self.page_image_cache[cache_key] = (prev_state["image"], self._get_page_image(idx)[1])
                self.page_corners_cache[cache_key] = prev_state["corners"]
            finally:
                self.cache_mutex.unlock()

            img, zoom = self._get_page_image(idx)
            self.canvas.set_image(img, prev_state["corners"])
            
            if prev_state["type"] == "rotate":
                self.statusBar().showMessage("Undo rotation", 2000)
            else:
                self.statusBar().showMessage("Undo corner adjustment", 2000)
        except Exception as e:
            self.statusBar().showMessage(f"Undo error: {str(e)}", 3000)

    def redo_action(self):
        idx = self.current_page_idx
        if idx < 0 or not self.pdf_path:
            return
            
        cache_key = (self.pdf_path, idx)
        if cache_key not in self.page_history:
            return
            
        stack = self.page_history[cache_key]
        if not stack["redo"]:
            self.statusBar().showMessage("Nothing to redo", 2000)
            return
            
        # Pop from redo
        next_state = stack["redo"].pop()
        
        # Save current state to undo stack before applying redo
        current_corners = self.page_corners_cache.get(cache_key)
        if current_corners is not None:
            if next_state["type"] == "rotate":
                curr_img, curr_zoom = self._get_page_image(idx)
                stack["undo"].append({
                    "type": "rotate",
                    "corners": current_corners.copy(),
                    "image": curr_img.copy()
                })
            else:
                stack["undo"].append({
                    "type": "corners",
                    "corners": current_corners.copy()
                })
            
        # Update cache and reload on canvas
        try:
            self.cache_mutex.lock()
            try:
                if next_state["type"] == "rotate":
                    self.page_image_cache[cache_key] = (next_state["image"], self._get_page_image(idx)[1])
                self.page_corners_cache[cache_key] = next_state["corners"]
            finally:
                self.cache_mutex.unlock()

            img, zoom = self._get_page_image(idx)
            self.canvas.set_image(img, next_state["corners"])
            
            if next_state["type"] == "rotate":
                self.statusBar().showMessage("Redo rotation", 2000)
            else:
                self.statusBar().showMessage("Redo corner adjustment", 2000)
        except Exception as e:
            self.statusBar().showMessage(f"Redo error: {str(e)}", 3000)

    def get_current_dpi_value(self):
        if hasattr(self, "dpi_combo"):
            return self.dpi_combo.currentData()
        return "Auto"

    # =========================================================================
    # Drag and Drop
    # =========================================================================

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            paths = [url.toLocalFile() for url in urls]
            pdf_files = []
            
            for path in paths:
                if os.path.isdir(path):
                    for f in os.listdir(path):
                        if f.lower().endswith(".pdf"):
                            pdf_files.append(os.path.join(path, f))
                elif os.path.isfile(path) and path.lower().endswith(".pdf"):
                    pdf_files.append(path)
            
            if pdf_files:
                pdf_files = sorted(list(set(pdf_files)))
                self.pdf_paths = pdf_files
                self._update_pdf_list()
                self._load_pdf(pdf_files[0])
                self.statusBar().showMessage(f"Imported {len(pdf_files)} PDF(s) via drag-and-drop", 5000)
            else:
                self.statusBar().showMessage("No PDF files found in dropped items.", 3000)

    def _update_pdf_list(self):
        if hasattr(self, "pdf_list"):
            self.pdf_list.blockSignals(True)
            self.pdf_list.clear()
            for path in self.pdf_paths:
                self.pdf_list.addItem(os.path.basename(path))
            if self.pdf_path in self.pdf_paths:
                idx = self.pdf_paths.index(self.pdf_path)
                self.pdf_list.setCurrentRow(idx)
            self.pdf_list.blockSignals(False)

    def on_dpi_changed(self):
        if not self.pdf_path:
            return
            
        # Clear cache for the current PDF (thread-safe, Phase 2.3)
        self.cache_mutex.lock()
        try:
            keys_to_remove = [k for k in self.page_image_cache.keys() if k[0] == self.pdf_path]
            for k in keys_to_remove:
                self.page_image_cache.pop(k, None)
                self.page_corners_cache.pop(k, None)
                self.page_confidence.pop(k, None)
                self.page_history.pop(k, None)
        finally:
            self.cache_mutex.unlock()
            
        # Re-render current page
        if self.current_page_idx >= 0:
            visual_idx = self.page_order.index(self.current_page_idx) if self.page_order else self.current_page_idx
            self.on_page_selected(visual_idx)

    # =========================================================================
    # PDF Queue Selection & Batch Export
    # =========================================================================

    def on_pdf_selected_from_queue(self, index: int):
        if index < 0 or index >= len(self.pdf_paths):
            return
        self._load_pdf(self.pdf_paths[index])

    def on_export_batch(self):
        if not self.pdf_paths:
            return
            
        # Confirmation Dialog (Phase 3.2)
        file_count = len(self.pdf_paths)
        reply = QMessageBox.question(
            self,
            "Confirm Batch Export",
            f"Process {file_count} PDF file(s)? This will overwrite existing {self.export_suffix} files.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.No:
            return
            
        self._set_busy(True, len(self.pdf_paths))
        self.status_label.setText("Starting batch export...")
        
        self._batch_worker = BatchExportWorker(
            pdf_paths=self.pdf_paths,
            page_cache=self.page_image_cache,
            corners_cache=self.page_corners_cache,
            enhance_mode=self.filter_combo.currentData(),
            lossless=self.lossless_check.isChecked(),
            dpi_value=self.get_current_dpi_value(),
            skip_blank=self.skip_blank_check.isChecked(),
            std_dev_thresh=self.std_dev_threshold,
            edge_density_thresh=self.edge_density_threshold,
            jpeg_quality=self.jpeg_quality,
            export_suffix=self.export_suffix,
            cache_mutex=self.cache_mutex
        )
        self._batch_worker.pdf_started.connect(self._on_batch_started)
        self._batch_worker.page_progress.connect(self._on_batch_page_progress)
        self._batch_worker.pdf_finished.connect(self._on_batch_pdf_finished)
        self._batch_worker.finished.connect(self._on_batch_finished)
        self._batch_worker.error.connect(self._on_worker_error)
        self._batch_worker.start()

    def _on_batch_started(self, pdf_idx: int, pdf_path: str, msg: str):
        self.status_label.setText(msg)
        
        self.pdf_list.blockSignals(True)
        self.pdf_list.setCurrentRow(pdf_idx)
        self.pdf_list.blockSignals(False)
        QApplication.processEvents()

    def _on_batch_page_progress(self, cumulative_idx: int, total_pages: int, msg: str):
        self.progress_bar.setMaximum(total_pages)
        self.progress_bar.setValue(cumulative_idx)
        curr_text = self.status_label.text().split("\n")[0]
        self.status_label.setText(f"{curr_text}\n{msg}")
        QApplication.processEvents()

    def _on_batch_pdf_finished(self, pdf_idx: int, output_path: str):
        print(f"Batch exported: {output_path}")
        self.statusBar().showMessage(f"Saved: {os.path.basename(output_path)}", 3000)

    def _on_batch_finished(self, processed_count: int):
        self.progress_bar.setValue(self.progress_bar.maximum())
        self.status_label.setText(f"Batch completed! Processed {processed_count} files.")
        self._set_busy(False, len(self.pdf_paths))
        
        if self.pdf_path:
            self._load_pdf(self.pdf_path)
            
        QMessageBox.information(
            self, "Batch Export Complete",
            f"Successfully processed {processed_count} PDF file(s) in batch."
        )

    # =========================================================================
    # Margin Propagation Context Menu
    # =========================================================================

    def show_page_list_context_menu(self, pos):
        item = self.page_list.itemAt(pos)
        if not item or self.current_page_idx < 0:
            return
            
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QAction
        
        menu = QMenu(self)
        menu.setStyleSheet(DARK_THEME_QSS)
        
        apply_all_act = QAction("Apply current corners to ALL pages", self)
        apply_all_act.triggered.connect(self.apply_corners_to_all)
        menu.addAction(apply_all_act)
        
        apply_sub_act = QAction("Apply current corners to SUBSEQUENT pages", self)
        apply_sub_act.triggered.connect(self.apply_corners_to_subsequent)
        menu.addAction(apply_sub_act)
        
        reset_act = QAction("Reset current corners to auto-detected", self)
        reset_act.triggered.connect(self.reset_current_corners)
        menu.addAction(reset_act)
        
        menu.exec(self.page_list.mapToGlobal(pos))

    def show_canvas_context_menu(self, pos):
        if self.current_page_idx < 0:
            return
            
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QAction
        
        menu = QMenu(self)
        menu.setStyleSheet(DARK_THEME_QSS)
        
        apply_all_act = QAction("Apply current corners to ALL pages", self)
        apply_all_act.triggered.connect(self.apply_corners_to_all)
        menu.addAction(apply_all_act)
        
        apply_sub_act = QAction("Apply current corners to SUBSEQUENT pages", self)
        apply_sub_act.triggered.connect(self.apply_corners_to_subsequent)
        menu.addAction(apply_sub_act)
        
        reset_act = QAction("Reset current corners to auto-detected", self)
        reset_act.triggered.connect(self.reset_current_corners)
        menu.addAction(reset_act)
        
        menu.exec(self.canvas._editor.mapToGlobal(pos))

    def apply_corners_to_all(self):
        idx = self.current_page_idx
        if idx < 0 or not self.pdf_path:
            return
            
        cache_key = (self.pdf_path, idx)
        current_corners = self.page_corners_cache.get(cache_key)
        if current_corners is None:
            return
            
        for i in range(self.total_pages):
            if i != idx:
                target_key = (self.pdf_path, i)
                if target_key not in self.page_history:
                    self.page_history[target_key] = {"undo": [], "redo": []}
                if target_key in self.page_corners_cache:
                    self.page_history[target_key]["undo"].append({
                        "type": "corners",
                        "corners": self.page_corners_cache[target_key].copy()
                    })
                    
                self.cache_mutex.lock()
                try:
                    self.page_corners_cache[target_key] = current_corners.copy()
                finally:
                    self.cache_mutex.unlock()

                self.page_confidence[target_key] = self.page_confidence.get(cache_key, 1.0)
                self._update_page_badge(i, self.page_confidence[target_key])
                
        self.statusBar().showMessage("Applied current corners to all pages", 3000)

    def apply_corners_to_subsequent(self):
        idx = self.current_page_idx
        if idx < 0 or not self.pdf_path:
            return
            
        cache_key = (self.pdf_path, idx)
        current_corners = self.page_corners_cache.get(cache_key)
        if current_corners is None:
            return
            
        for i in range(idx + 1, self.total_pages):
            target_key = (self.pdf_path, i)
            if target_key not in self.page_history:
                self.page_history[target_key] = {"undo": [], "redo": []}
            if target_key in self.page_corners_cache:
                self.page_history[target_key]["undo"].append({
                    "type": "corners",
                    "corners": self.page_corners_cache[target_key].copy()
                })
                
            self.cache_mutex.lock()
            try:
                self.page_corners_cache[target_key] = current_corners.copy()
            finally:
                self.cache_mutex.unlock()

            self.page_confidence[target_key] = self.page_confidence.get(cache_key, 1.0)
            self._update_page_badge(i, self.page_confidence[target_key])
            
        self.statusBar().showMessage(f"Applied current corners to subsequent pages (from Page {idx + 2} onwards)", 3000)

    def reset_current_corners(self):
        idx = self.current_page_idx
        if idx < 0 or not self.pdf_path:
            return
            
        try:
            img, zoom = self._get_page_image(idx)
            corners, conf = detect_document_corners_with_confidence(img)
            
            cache_key = (self.pdf_path, idx)
            if cache_key not in self.page_history:
                self.page_history[cache_key] = {"undo": [], "redo": []}
            if cache_key in self.page_corners_cache:
                self.page_history[cache_key]["undo"].append({
                    "type": "corners",
                    "corners": self.page_corners_cache[cache_key].copy()
                })
                
            self.cache_mutex.lock()
            try:
                self.page_corners_cache[cache_key] = corners
            finally:
                self.cache_mutex.unlock()

            self.page_confidence[cache_key] = conf
            self._update_page_badge(idx, conf)
            self.canvas.set_image(img, corners)
            self.statusBar().showMessage("Reset corners to auto-detected", 2000)
        except Exception as e:
            QMessageBox.critical(self, "Reset Failed", f"Could not reset corners:\n{e}")

    # =========================================================================
    # Preferences & Metadata Popup Slots
    # =========================================================================

    def on_open_settings(self):
        dialog = SettingsDialog(self)
        if dialog.exec() == QDialog.Accepted:
            dialog.save_settings()
            
            # Re-read configurations from QSettings
            self.default_filter = self.settings.value("default_filter", "bw")
            self.default_dpi = self.settings.value("default_dpi", "Auto")
            self.export_suffix = self.settings.value("export_suffix", "_cropped")
            self.jpeg_quality = int(self.settings.value("jpeg_quality", 92))
            self.lossless_default = self.settings.value("lossless", "false") == "true" or self.settings.value("lossless", False) is True
            self.skip_blank_default = self.settings.value("skip_blank", "false") == "true" or self.settings.value("skip_blank", False) is True
            self.std_dev_threshold = float(self.settings.value("std_dev_threshold", 10.0))
            self.edge_density_threshold = float(self.settings.value("edge_density_threshold", 0.0005))
            
            # Re-read and apply theme instantly (Phase 4.4)
            theme = self.settings.value("theme", "dark")
            self.apply_theme(theme)

            # Sync to the sidebar checkboxes/combos
            self.filter_combo.setCurrentIndex(self.filter_combo.findData(self.default_filter))
            
            dpi_val = self.default_dpi
            if dpi_val != "Auto":
                try:
                    dpi_val = float(dpi_val)
                except:
                    pass
            self.dpi_combo.setCurrentIndex(self.dpi_combo.findData(dpi_val))
            self.lossless_check.setChecked(self.lossless_default)
            self.skip_blank_check.setChecked(self.skip_blank_default)
            
            self.statusBar().showMessage("Preferences updated successfully.", 3000)

    def apply_theme(self, theme: str):
        from src.gui.styles import DARK_THEME_QSS, LIGHT_THEME_QSS
        qss = LIGHT_THEME_QSS if theme == "light" else DARK_THEME_QSS
        QApplication.instance().setStyleSheet(qss)

    def closeEvent(self, event):
        if self.pdf_doc:
            try:
                self.pdf_doc.close()
            except Exception:
                pass
            self.pdf_doc = None
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Up:
            curr = self.page_list.currentRow()
            if curr > 0:
                self.page_list.setCurrentRow(curr - 1)
                event.accept()
                return
        elif event.key() == Qt.Key_Down:
            curr = self.page_list.currentRow()
            if 0 <= curr < self.page_list.count() - 1:
                self.page_list.setCurrentRow(curr + 1)
                event.accept()
                return
        elif event.key() == Qt.Key_Space:
            if self.split_btn.isEnabled():
                focus_widget = QApplication.focusWidget()
                from PySide6.QtWidgets import QLineEdit, QComboBox, QPushButton, QCheckBox, QAbstractSpinBox
                if not isinstance(focus_widget, (QLineEdit, QComboBox, QPushButton, QCheckBox, QAbstractSpinBox)):
                    self.split_btn.setChecked(not self.split_btn.isChecked())
                    event.accept()
                    return
        super().keyPressEvent(event)

    def on_show_metadata(self):
        if not self.pdf_path:
            return
            
        try:
            dpi_val = self.get_current_dpi_value()
            html_content = get_pdf_info_html(self.pdf_path, self.current_page_idx, rendering_dpi=dpi_val, doc=self.pdf_doc)
            
            from PySide6.QtWidgets import QTextBrowser, QFormLayout, QLineEdit, QGroupBox
            
            info_dialog = QDialog(self)
            info_dialog.setWindowTitle("PDF Document Specifications & Metadata")
            info_dialog.resize(550, 620)
            info_dialog.setStyleSheet(self.styleSheet())
            
            diag_layout = QVBoxLayout(info_dialog)
            diag_layout.setContentsMargins(16, 16, 16, 16)
            diag_layout.setSpacing(12)
            
            # --- Metadata Form (Phase 4.3) ---
            form_group = QGroupBox("Edit Document Metadata")
            form_group.setStyleSheet("QGroupBox { color: #818cf8; font-weight: bold; border: 1px solid #3f3f46; border-radius: 6px; margin-top: 10px; padding: 10px; } QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 3px; }")
            form_layout = QFormLayout(form_group)
            form_layout.setSpacing(8)
            
            title_input = QLineEdit()
            author_input = QLineEdit()
            subject_input = QLineEdit()
            creator_input = QLineEdit()
            
            input_style = "QLineEdit { background-color: #1a1a1e; border: 1px solid #3f3f46; border-radius: 4px; padding: 4px; color: #f3f4f6; } QLineEdit:focus { border: 1px solid #818cf8; }"
            for inp in (title_input, author_input, subject_input, creator_input):
                inp.setStyleSheet(input_style)
                
            current_meta = self.pdf_metadata.get(self.pdf_path, {})
            title_input.setText(current_meta.get("title", ""))
            author_input.setText(current_meta.get("author", ""))
            subject_input.setText(current_meta.get("subject", ""))
            creator_input.setText(current_meta.get("creator", ""))
            
            form_layout.addRow("Title:", title_input)
            form_layout.addRow("Author:", author_input)
            form_layout.addRow("Subject:", subject_input)
            form_layout.addRow("Creator:", creator_input)
            diag_layout.addWidget(form_group)
            
            # --- Read-Only Specs ---
            text_browser = QTextBrowser()
            text_browser.setHtml(html_content)
            text_browser.setStyleSheet(
                "QTextBrowser { background-color: #1a1a1e; border: 1px solid #2d2d34; border-radius: 6px; padding: 10px; color: #f3f4f6; }"
            )
            diag_layout.addWidget(text_browser)
            
            # --- Dialog Buttons ---
            button_box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel, info_dialog)
            button_box.accepted.connect(info_dialog.accept)
            button_box.rejected.connect(info_dialog.reject)
            
            save_btn = button_box.button(QDialogButtonBox.Save)
            cancel_btn = button_box.button(QDialogButtonBox.Cancel)
            for btn in (save_btn, cancel_btn):
                if btn:
                    btn.setStyleSheet(
                        "QPushButton{background-color:#27272a;color:#f3f4f6;border:1px solid #3f3f46;border-radius:6px;padding:6px 14px;}"
                        "QPushButton:hover{background-color:#3f3f46;}"
                    )
            
            diag_layout.addWidget(button_box)
            
            if info_dialog.exec() == QDialog.Accepted:
                self.pdf_metadata[self.pdf_path] = {
                    "title": title_input.text(),
                    "author": author_input.text(),
                    "subject": subject_input.text(),
                    "creator": creator_input.text()
                }
                self.statusBar().showMessage("Metadata updated locally. Will be applied on export.", 3000)
                
        except Exception as e:
            QMessageBox.critical(self, "Metadata Extraction Failed", f"Could not extract info:\n{e}")


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences & Settings")
        self.resize(450, 380)
        if parent:
            self.setStyleSheet(parent.styleSheet())
        else:
            self.setStyleSheet(DARK_THEME_QSS)
            
        self.setStyleSheet(self.styleSheet() + "\n"
            "QTabWidget::pane { border: 1px solid #2d2d34; background: #1a1a1e; border-radius: 6px; }\n"
            "QTabBar::tab { background: #27272a; padding: 8px 16px; border-top-left-radius: 4px; border-top-right-radius: 4px; margin-right: 2px; color: #9ca3af; }\n"
            "QTabBar::tab:selected { background: #1a1a1e; color: #ffffff; border-bottom: 2px solid #6366f1; font-weight: bold; }\n"
            "QTabBar::tab:hover { background: #3f3f46; color: #ffffff; }\n"
        )
        
        from PySide6.QtCore import QSettings
        self.settings = QSettings("Antigravity", "PDFCropper")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        
        # --- TAB 1: General Settings ---
        general_tab = QWidget()
        general_layout = QFormLayout(general_tab)
        general_layout.setSpacing(12)
        
        self.default_filter = QComboBox()
        self.default_filter.addItem("Clean B&W Scan", "bw")
        self.default_filter.addItem("Enhanced Grayscale", "grayscale")
        self.default_filter.addItem("Color (Deskew Only)", "color")
        curr_filter = self.settings.value("default_filter", "bw")
        self.default_filter.setCurrentIndex(self.default_filter.findData(curr_filter))
        general_layout.addRow("Default Enhancement Mode:", self.default_filter)
        
        self.default_dpi = QComboBox()
        self.default_dpi.addItem("Auto (Original)", "Auto")
        self.default_dpi.addItem("150 DPI (Fast/Web)", 150.0)
        self.default_dpi.addItem("200 DPI (Standard)", 200.0)
        self.default_dpi.addItem("300 DPI (High)", 300.0)
        self.default_dpi.addItem("600 DPI (Archival)", 600.0)
        curr_dpi = self.settings.value("default_dpi", "Auto")
        if curr_dpi != "Auto":
            try:
                curr_dpi = float(curr_dpi)
            except:
                pass
        self.default_dpi.setCurrentIndex(self.default_dpi.findData(curr_dpi))
        general_layout.addRow("Default Rendering DPI:", self.default_dpi)
        
        self.export_suffix = QLineEdit()
        self.export_suffix.setText(self.settings.value("export_suffix", "_cropped"))
        self.export_suffix.setPlaceholderText("e.g. _cropped")
        general_layout.addRow("File Export Suffix:", self.export_suffix)
        
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark Theme", "dark")
        self.theme_combo.addItem("Light Theme", "light")
        curr_theme = self.settings.value("theme", "dark")
        self.theme_combo.setCurrentIndex(self.theme_combo.findData(curr_theme))
        general_layout.addRow("Application Theme:", self.theme_combo)
        
        self.tabs.addTab(general_tab, "General")
        
        # --- TAB 2: Export Quality ---
        quality_tab = QWidget()
        quality_layout = QFormLayout(quality_tab)
        quality_layout.setSpacing(12)
        
        self.lossless_check = QCheckBox("Export using Lossless PNG format")
        lossless_val = self.settings.value("lossless", "false") == "true" or self.settings.value("lossless", False) is True
        self.lossless_check.setChecked(lossless_val)
        quality_layout.addRow("", self.lossless_check)
        
        quality_row = QWidget()
        q_layout = QHBoxLayout(quality_row)
        q_layout.setContentsMargins(0, 0, 0, 0)
        q_layout.setSpacing(10)
        
        self.jpeg_quality_slider = QSlider(Qt.Horizontal)
        self.jpeg_quality_slider.setRange(10, 100)
        curr_quality = int(self.settings.value("jpeg_quality", 92))
        self.jpeg_quality_slider.setValue(curr_quality)
        
        self.jpeg_quality_spin = QSpinBox()
        self.jpeg_quality_spin.setRange(10, 100)
        self.jpeg_quality_spin.setValue(curr_quality)
        
        self.jpeg_quality_slider.valueChanged.connect(self.jpeg_quality_spin.setValue)
        self.jpeg_quality_spin.valueChanged.connect(self.jpeg_quality_slider.setValue)
        
        q_layout.addWidget(self.jpeg_quality_slider)
        q_layout.addWidget(self.jpeg_quality_spin)
        
        quality_layout.addRow("JPEG Quality (10 - 100):", quality_row)
        
        self.skip_blank_check = QCheckBox("Default skip blank pages on export")
        skip_blank_val = self.settings.value("skip_blank", "false") == "true" or self.settings.value("skip_blank", False) is True
        self.skip_blank_check.setChecked(skip_blank_val)
        quality_layout.addRow("", self.skip_blank_check)
        
        self.tabs.addTab(quality_tab, "Quality & Export")
        
        # --- TAB 3: Blank Page Sensitivity ---
        blank_tab = QWidget()
        blank_layout = QFormLayout(blank_tab)
        blank_layout.setSpacing(12)
        
        self.std_dev_box = QDoubleSpinBox()
        self.std_dev_box.setRange(1.0, 100.0)
        self.std_dev_box.setSingleStep(0.5)
        self.std_dev_box.setValue(float(self.settings.value("std_dev_threshold", 10.0)))
        self.std_dev_box.setToolTip("Skip pages with intensity standard deviation less than this value (blank pages have low variance).")
        blank_layout.addRow("Intensity Std-Dev Threshold:", self.std_dev_box)
        
        self.edge_density_box = QDoubleSpinBox()
        self.edge_density_box.setRange(0.0001, 0.05)
        self.edge_density_box.setDecimals(4)
        self.edge_density_box.setSingleStep(0.0001)
        self.edge_density_box.setValue(float(self.settings.value("edge_density_threshold", 0.0005)))
        self.edge_density_box.setToolTip("Skip pages with edge density ratio less than this value (blank pages have few edges).")
        blank_layout.addRow("Canny Edge Density Threshold:", self.edge_density_box)
        
        self.tabs.addTab(blank_tab, "Blank Detection")
        
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        
        save_btn = buttons.button(QDialogButtonBox.Save)
        if save_btn:
            save_btn.setStyleSheet(
                "QPushButton{background-color:#6366f1;color:#ffffff;border:1px solid #4f46e5;border-radius:6px;padding:6px 14px;font-weight:bold;}"
                "QPushButton:hover{background-color:#4f46e5;}"
            )
        cancel_btn = buttons.button(QDialogButtonBox.Cancel)
        if cancel_btn:
            cancel_btn.setStyleSheet(
                "QPushButton{background-color:#27272a;color:#f3f4f6;border:1px solid #3f3f46;border-radius:6px;padding:6px 14px;}"
                "QPushButton:hover{background-color:#3f3f46;}"
            )
            
        layout.addWidget(buttons)
        
    def save_settings(self):
        self.settings.setValue("default_filter", self.default_filter.currentData())
        self.settings.setValue("default_dpi", self.default_dpi.currentData())
        suffix = self.export_suffix.text().strip()
        if not suffix:
            suffix = "_cropped"
        self.settings.setValue("export_suffix", suffix)
        self.settings.setValue("theme", self.theme_combo.currentData())
        self.settings.setValue("lossless", "true" if self.lossless_check.isChecked() else "false")
        self.settings.setValue("jpeg_quality", int(self.jpeg_quality_slider.value()))
        self.settings.setValue("skip_blank", "true" if self.skip_blank_check.isChecked() else "false")
        self.settings.setValue("std_dev_threshold", float(self.std_dev_box.value()))
        self.settings.setValue("edge_density_threshold", float(self.edge_density_box.value()))
