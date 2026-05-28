from PySide6.QtCore import QThread, Signal, QMutex
from PySide6.QtGui import QImage
import numpy as np
import traceback

def process_single_page(pdf_path: str, page_idx: int, page_cache: dict, corners_cache: dict,
                        dpi_value, enhance_mode: str, skip_blank: bool,
                        std_dev_thresh: float, edge_density_thresh: float,
                        cache_mutex=None) -> tuple:
    """
    Core page-processing function shared between single-page exports,
    multi-page export workers, and batch folder processing.
    Ensures safe thread locked cache accesses around disk/calculation heavy tasks.
    """
    from src.core.pdf_processor import extract_pdf_page_as_image
    from src.core.detector import detect_document_corners_with_confidence
    from src.core.deskewer import deskew_page, enhance_image, is_page_blank

    cache_key = (pdf_path, page_idx)

    # 1. Fetch image (lock while reading cache)
    if cache_mutex:
        cache_mutex.lock()
    try:
        cached_img_zoom = page_cache.get(cache_key)
    finally:
        if cache_mutex:
            cache_mutex.unlock()

    if cached_img_zoom is not None:
        img, zoom = cached_img_zoom
    else:
        # Perform expensive extraction outside the lock
        img, zoom = extract_pdf_page_as_image(pdf_path, page_idx, dpi=dpi_value)
        if cache_mutex:
            cache_mutex.lock()
        try:
            page_cache[cache_key] = (img, zoom)
        finally:
            if cache_mutex:
                cache_mutex.unlock()

    # 2. Get corners (lock while reading/writing corners cache)
    if cache_mutex:
        cache_mutex.lock()
    try:
        corners = corners_cache.get(cache_key)
    finally:
        if cache_mutex:
            cache_mutex.unlock()

    if corners is None:
        # Perform expensive corner detection outside the lock
        corners, _ = detect_document_corners_with_confidence(img)
        if cache_mutex:
            cache_mutex.lock()
        try:
            corners_cache[cache_key] = corners
        finally:
            if cache_mutex:
                cache_mutex.unlock()

    # 3. Perform cropping/rotation warping
    warped = deskew_page(img, corners)

    # 4. Check if blank and should skip
    if skip_blank and is_page_blank(warped, std_dev_thresh, edge_density_thresh):
        return None

    # 5. Enhance visuals (B&W scan, Grayscale contrast, or Color)
    enhanced = enhance_image(warped, enhance_mode)
    return (enhanced, zoom)


class AutocropWorker(QThread):
    """
    Runs auto-crop detection for all pages in a background thread.
    Emits progress updates and returns results to the UI thread.
    """
    progress = Signal(int, str)       # (page_index, status_message)
    page_done = Signal(int, object, float)   # (page_index, corners_array, confidence)
    finished = Signal()
    error = Signal(str)

    def __init__(self, pdf_path: str, total_pages: int, page_cache: dict,
                 corners_cache: dict, dpi_value="Auto", cache_mutex=None, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.total_pages = total_pages
        self.page_cache = page_cache          # Reference to main window's cache
        self.corners_cache = corners_cache    # Reference to main window's cache
        self.dpi_value = dpi_value
        self.cache_mutex = cache_mutex
        self._abort = False

    def abort(self):
        self._abort = True

    def run(self):
        try:
            from src.core.pdf_processor import extract_pdf_page_as_image
            from src.core.detector import detect_document_corners_with_confidence

            for i in range(self.total_pages):
                if self._abort:
                    break

                self.progress.emit(i, f"Auto-cropping page {i + 1} of {self.total_pages}...")

                cache_key = (self.pdf_path, i)

                # Fetch image
                if self.cache_mutex:
                    self.cache_mutex.lock()
                try:
                    cached_img = self.page_cache.get(cache_key)
                finally:
                    if self.cache_mutex:
                        self.cache_mutex.unlock()

                if cached_img is not None:
                    img, zoom = cached_img
                else:
                    img, zoom = extract_pdf_page_as_image(self.pdf_path, i, dpi=self.dpi_value)
                    if self.cache_mutex:
                        self.cache_mutex.lock()
                    try:
                        self.page_cache[cache_key] = (img, zoom)
                    finally:
                        if self.cache_mutex:
                            self.cache_mutex.unlock()

                # Detect corners
                if self.cache_mutex:
                    self.cache_mutex.lock()
                try:
                    has_corners = cache_key in self.corners_cache
                finally:
                    if self.cache_mutex:
                        self.cache_mutex.unlock()

                if not has_corners:
                    corners, confidence = detect_document_corners_with_confidence(img)
                    if self.cache_mutex:
                        self.cache_mutex.lock()
                    try:
                        self.corners_cache[cache_key] = corners
                    finally:
                        if self.cache_mutex:
                            self.cache_mutex.unlock()
                    self.page_done.emit(i, corners, confidence)

            self.finished.emit()

        except Exception as e:
            self.error.emit(f"{str(e)}\n{traceback.format_exc()}")


class ExportWorker(QThread):
    """
    Processes and exports all pages to a PDF file in a background thread.
    """
    progress = Signal(int, str)       # (page_index, status_message)
    finished = Signal(str)            # output_path on success
    error = Signal(str)

    def __init__(self, pdf_path: str, save_path: str, total_pages: int,
                 page_cache: dict, corners_cache: dict,
                 enhance_mode: str, lossless: bool, dpi_value="Auto", skip_blank: bool = False,
                 std_dev_thresh: float = 10.0, edge_density_thresh: float = 0.0005,
                 jpeg_quality: int = 92, cache_mutex=None, page_order=None, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.save_path = save_path
        self.total_pages = total_pages
        self.page_cache = page_cache
        self.corners_cache = corners_cache
        self.enhance_mode = enhance_mode
        self.lossless = lossless
        self.dpi_value = dpi_value
        self.skip_blank = skip_blank
        self.std_dev_thresh = std_dev_thresh
        self.edge_density_thresh = edge_density_thresh
        self.jpeg_quality = jpeg_quality
        self.cache_mutex = cache_mutex
        self.page_order = page_order if page_order is not None else list(range(total_pages))
        self._abort = False

    def abort(self):
        self._abort = True

    def run(self):
        try:
            from src.core.pdf_processor import compile_images_to_pdf

            processed_pages = []

            for idx, i in enumerate(self.page_order):
                if self._abort:
                    return

                self.progress.emit(idx, f"Processing page {idx + 1} of {len(self.page_order)}...")

                res = process_single_page(
                    pdf_path=self.pdf_path,
                    page_idx=i,
                    page_cache=self.page_cache,
                    corners_cache=self.corners_cache,
                    dpi_value=self.dpi_value,
                    enhance_mode=self.enhance_mode,
                    skip_blank=self.skip_blank,
                    std_dev_thresh=self.std_dev_thresh,
                    edge_density_thresh=self.edge_density_thresh,
                    cache_mutex=self.cache_mutex
                )
                if res is not None:
                    enhanced, zoom = res
                    processed_pages.append((enhanced, zoom))

            self.progress.emit(len(self.page_order), "Compiling PDF...")
            
            # Extract PDF metadata if any
            # (Handled during compiling if metadata dictionary was supplied)
            meta_dict = None
            if hasattr(self, "pdf_metadata") and self.pdf_metadata:
                meta_dict = self.pdf_metadata.get(self.pdf_path)

            compile_images_to_pdf(
                processed_pages, 
                self.save_path, 
                lossless=self.lossless, 
                jpeg_quality=self.jpeg_quality,
                metadata=meta_dict
            )

            self.finished.emit(self.save_path)

        except Exception as e:
            self.error.emit(f"{str(e)}\n{traceback.format_exc()}")


class ThumbnailWorker(QThread):
    """
    Background worker thread to lazily load and render page thumbnails.
    """
    thumbnail_ready = Signal(int, object) # (page_idx, QImage)
    finished = Signal()

    def __init__(self, pdf_path: str, total_pages: int, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.total_pages = total_pages
        self._abort = False

    def abort(self):
        self._abort = True

    def run(self):
        import fitz
        try:
            doc = fitz.open(self.pdf_path)
            for i in range(self.total_pages):
                if self._abort:
                    break

                page = doc[i]
                zoom = 50.0 / 72.0
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat)
                
                h, w, n = pix.h, pix.w, pix.n
                img_data = np.frombuffer(pix.samples, dtype=np.uint8).reshape(h, w, n)
                if n == 4:
                    q_img = QImage(img_data.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
                elif n == 3:
                    q_img = QImage(img_data.data, w, h, w * 3, QImage.Format_RGB888).copy()
                else:
                    q_img = QImage(img_data.data, w, h, w * 1, QImage.Format_Grayscale8).copy()
                
                self.thumbnail_ready.emit(i, q_img)
                
            doc.close()
            self.finished.emit()
        except Exception as e:
            print("ThumbnailWorker failed:", e)


class BatchExportWorker(QThread):
    """
    Background worker thread to batch process multiple PDF files.
    """
    pdf_started = Signal(int, str, str) # (pdf_idx, pdf_path, progress_msg)
    page_progress = Signal(int, int, str) # (page_idx, total_pages, progress_msg)
    pdf_finished = Signal(int, str) # (pdf_idx, output_path)
    finished = Signal(int)
    error = Signal(str)

    def __init__(self, pdf_paths: list, page_cache: dict, corners_cache: dict,
                 enhance_mode: str, lossless: bool, dpi_value, skip_blank: bool,
                 std_dev_thresh: float = 10.0, edge_density_thresh: float = 0.0005,
                 jpeg_quality: int = 92, export_suffix: str = "_cropped", cache_mutex=None, parent=None):
        super().__init__(parent)
        self.pdf_paths = pdf_paths
        self.page_cache = page_cache
        self.corners_cache = corners_cache
        self.enhance_mode = enhance_mode
        self.lossless = lossless
        self.dpi_value = dpi_value
        self.skip_blank = skip_blank
        self.std_dev_thresh = std_dev_thresh
        self.edge_density_thresh = edge_density_thresh
        self.jpeg_quality = jpeg_quality
        self.export_suffix = export_suffix
        self.cache_mutex = cache_mutex
        self._abort = False

    def abort(self):
        self._abort = True

    def run(self):
        try:
            from src.core.pdf_processor import compile_images_to_pdf
            import os
            import fitz

            # Calculate total pages across all PDFs upfront (Phase 5.1)
            total_pages_across_all = 0
            pdf_page_counts = []
            for path in self.pdf_paths:
                try:
                    doc = fitz.open(path)
                    p_count = len(doc)
                    doc.close()
                except Exception:
                    p_count = 0
                pdf_page_counts.append(p_count)
                total_pages_across_all += p_count

            processed_count = 0
            cumulative_page_idx = 0

            for pdf_idx, pdf_path in enumerate(self.pdf_paths):
                if self._abort:
                    break

                base_name = os.path.splitext(os.path.basename(pdf_path))[0]
                dir_name = os.path.dirname(pdf_path)
                save_path = os.path.join(dir_name, f"{base_name}{self.export_suffix}.pdf")

                self.pdf_started.emit(pdf_idx, pdf_path, f"Processing: {os.path.basename(pdf_path)} ({pdf_idx+1}/{len(self.pdf_paths)})")

                total_pages = pdf_page_counts[pdf_idx]
                processed_pages = []

                for i in range(total_pages):
                    if self._abort:
                        return

                    self.page_progress.emit(cumulative_page_idx, total_pages_across_all, f"Page {i + 1} of {total_pages} (Total Page {cumulative_page_idx + 1}/{total_pages_across_all})...")

                    res = process_single_page(
                        pdf_path=pdf_path,
                        page_idx=i,
                        page_cache=self.page_cache,
                        corners_cache=self.corners_cache,
                        dpi_value=self.dpi_value,
                        enhance_mode=self.enhance_mode,
                        skip_blank=self.skip_blank,
                        std_dev_thresh=self.std_dev_thresh,
                        edge_density_thresh=self.edge_density_thresh,
                        cache_mutex=self.cache_mutex
                    )
                    if res is not None:
                        enhanced, zoom = res
                        processed_pages.append((enhanced, zoom))

                    cumulative_page_idx += 1

                if processed_pages:
                    compile_images_to_pdf(processed_pages, save_path, lossless=self.lossless, jpeg_quality=self.jpeg_quality)
                    self.pdf_finished.emit(pdf_idx, save_path)
                    processed_count += 1

            self.finished.emit(processed_count)

        except Exception as e:
            self.error.emit(f"{str(e)}\n{traceback.format_exc()}")
