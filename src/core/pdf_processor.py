import fitz  # PyMuPDF
import cv2
import numpy as np
import os
from typing import Tuple, List, Generator

def get_page_count(pdf_path: str, doc=None) -> int:
    """Returns the total number of pages in the PDF file."""
    if doc is not None:
        return len(doc)
    opened_doc = fitz.open(pdf_path)
    count = len(opened_doc)
    opened_doc.close()
    return count

def estimate_page_rotation_needed(gray_img: np.ndarray) -> int:
    """
    Estimates if the page is sideways (rotated by 90 degrees) by analyzing 
    the direction of text lines using morphological filters.
    
    Returns:
        0: No rotation needed (text lines run horizontally).
        90: Needs a 90-degree clockwise rotation (text lines run vertically).
    """
    h, w = gray_img.shape[:2]
    # Resize to speed up and normalize morphological operations
    scale = 500.0 / max(h, w)
    small = cv2.resize(gray_img, (0, 0), fx=scale, fy=scale)
    
    # Threshold (invert so text features are white)
    _, thresh = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    
    # Check horizontal lines
    kernel_h = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 1))
    opened_h = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel_h)
    sum_h = np.sum(opened_h == 255)
    
    # Check vertical lines
    kernel_v = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 25))
    opened_v = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel_v)
    sum_v = np.sum(opened_v == 255)
    
    # If vertical structures are much stronger than horizontal structures, 
    # it means the text is running vertically (sideways scan).
    if sum_v > sum_h * 1.3:
        return 90
    return 0

def extract_pdf_page_as_image(pdf_path: str, page_num: int, dpi=None, doc=None) -> Tuple[np.ndarray, float]:
    """
    Extracts a single page from a PDF and returns it as a BGR numpy image,
    along with the zoom factor used to render it.
    
    Adheres to: "300dpi or original whichever is lower" (if dpi is Auto)
    
    Returns:
        A tuple of (bgr_image, zoom_factor).
    """
    should_close = False
    if doc is None:
        doc = fitz.open(pdf_path)
        should_close = True
        
    page = doc[page_num]
    
    if dpi is None or dpi == "Auto":
        # Standard PDF resolution is 72 points/inch.
        # 300 DPI corresponds to a zoom factor of 300 / 72 = 4.1667
        target_dpi = 300.0
        zoom = target_dpi / 72.0
        
        # Check for embedded images to find original scanned resolution
        images = page.get_images()
        if images:
            max_img_w = 0
            for img in images:
                # img format: (xref, smask, width, height, bpc, colorspace, ...)
                w = img[2]
                if w > max_img_w:
                    max_img_w = w
            
            if max_img_w > 0:
                # Calculate what width the page would have at 300 DPI
                target_300_w = page.rect.width * zoom
                
                # If the original image width is smaller than 300 DPI width,
                # scale zoom down to match the original resolution.
                if max_img_w < target_300_w:
                    zoom = max_img_w / page.rect.width
    else:
        # User specified fixed DPI
        zoom = float(dpi) / 72.0
    
    # Render the page to a pixmap
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat)
    
    # Convert pixmap to numpy array
    # pix.samples contains raw bytes of shape (h, w, n)
    img_data = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
    
    # Convert to standard BGR image
    if pix.n == 4:
        bgr = cv2.cvtColor(img_data, cv2.COLOR_RGBA2BGR)
    elif pix.n == 3:
        bgr = cv2.cvtColor(img_data, cv2.COLOR_RGB2BGR)
    else:
        bgr = cv2.cvtColor(img_data, cv2.COLOR_GRAY2BGR)
        
    if should_close:
        doc.close()
        
    # Auto-detect if page text lines are vertical (scanned sideways) and rotate 90 degrees
    try:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        if estimate_page_rotation_needed(gray) == 90:
            bgr = cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
    except Exception as e:
        print("Auto-rotation check failed:", str(e))
        
    return bgr, zoom

def compile_images_to_pdf(processed_images, output_path: str, lossless: bool = False, jpeg_quality: int = 92, metadata: dict = None):
    """
    Compiles a list of processed BGR images and their zoom levels back into a PDF.
    
    Args:
        processed_images: List of tuples (bgr_image, zoom_factor).
        output_path: Path to save the final PDF file.
        lossless: If True, encodes pages as PNG (lossless). Otherwise uses JPEG at quality 92 (or custom).
        jpeg_quality: Quality level for JPEG encoding (1-100).
        metadata: Optional dict of PDF metadata values to store.
    """
    import fitz
    out_doc = fitz.open()
    
    if metadata:
        # Apply standard document metadata
        clean_meta = {}
        for k, v in metadata.items():
            if v is not None:
                clean_meta[k.lower()] = str(v)
        out_doc.set_metadata(clean_meta)
    
    for img, zoom in processed_images:
        if lossless:
            # PNG is lossless but produces larger files
            success, img_buf = cv2.imencode(".png", img)
        else:
            # JPEG at specified quality
            success, img_buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality])
        
        if not success:
            raise RuntimeError("Failed to encode image for PDF compilation.")
        
        img_bytes = img_buf.tobytes()
        
        h, w = img.shape[:2]
        page_w = w / zoom
        page_h = h / zoom
        
        page = out_doc.new_page(width=page_w, height=page_h)
        page.insert_image(page.rect, stream=img_bytes)
        
    out_doc.save(output_path, garbage=4, deflate=True)
    out_doc.close()

def get_pdf_info_html(pdf_path: str, page_num: int, rendering_dpi="Auto", doc=None) -> str:
    """
    Extracts PDF metadata, file size, and page details as an HTML string
    suitable for displaying in a styled popup.
    """
    import os
    import fitz
    
    should_close = False
    if doc is None:
        if not os.path.exists(pdf_path):
            return "<p>File not found.</p>"
        doc = fitz.open(pdf_path)
        should_close = True
        
    metadata = doc.metadata
    total_pages = len(doc)
    
    file_size_mb = os.path.getsize(pdf_path) / (1024.0 * 1024.0)
    
    html = f"""
    <h3 style="color:#818cf8; margin-top:0;">File & Document Info</h3>
    <table cellpadding="4" style="border-collapse: collapse; width:100%; color:#f3f4f6; font-size:12px;">
        <tr><td style="color:#9ca3af; width:120px;"><b>File Path:</b></td><td>{pdf_path}</td></tr>
        <tr><td style="color:#9ca3af;"><b>File Size:</b></td><td>{file_size_mb:.2f} MB</td></tr>
        <tr><td style="color:#9ca3af;"><b>Total Pages:</b></td><td>{total_pages}</td></tr>
        <tr><td style="color:#9ca3af;"><b>PDF Version:</b></td><td>{metadata.get('format', 'Unknown')}</td></tr>
    </table>
    
    <h3 style="color:#818cf8; margin-top:15px;">Document Metadata</h3>
    <table cellpadding="4" style="border-collapse: collapse; width:100%; color:#f3f4f6; font-size:12px;">
        <tr><td style="color:#9ca3af; width:120px;"><b>Title:</b></td><td>{metadata.get('title') or '<i>None</i>'}</td></tr>
        <tr><td style="color:#9ca3af;"><b>Author:</b></td><td>{metadata.get('author') or '<i>None</i>'}</td></tr>
        <tr><td style="color:#9ca3af;"><b>Subject:</b></td><td>{metadata.get('subject') or '<i>None</i>'}</td></tr>
        <tr><td style="color:#9ca3af;"><b>Creator:</b></td><td>{metadata.get('creator') or '<i>None</i>'}</td></tr>
        <tr><td style="color:#9ca3af;"><b>Producer:</b></td><td>{metadata.get('producer') or '<i>None</i>'}</td></tr>
    </table>
    """
    
    if 0 <= page_num < total_pages:
        page = doc[page_num]
        w_pts = page.rect.width
        h_pts = page.rect.height
        w_in = w_pts / 72.0
        h_in = h_pts / 72.0
        
        # Calculate rendering resolution for the page
        target_dpi = 300.0
        zoom = target_dpi / 72.0
        
        images = page.get_images()
        native_img_info = ""
        max_img_w = 0
        
        if images:
            native_img_info = "<ul>"
            for idx, img in enumerate(images):
                w = img[2]
                h = img[3]
                if w > max_img_w:
                    max_img_w = w
                native_img_info += f"<li>Image {idx+1}: {w} x {h} px</li>"
            native_img_info += "</ul>"
            
            if rendering_dpi == "Auto" and max_img_w > 0:
                target_300_w = w_pts * zoom
                if max_img_w < target_300_w:
                    zoom = max_img_w / w_pts
        else:
            native_img_info = "<i>No embedded scanned images found.</i>"
            
        if rendering_dpi != "Auto":
            zoom = float(rendering_dpi) / 72.0
            
        rendered_w = int(w_pts * zoom)
        rendered_h = int(h_pts * zoom)
        calc_dpi = int(zoom * 72.0)
        
        html += f"""
        <h3 style="color:#818cf8; margin-top:15px;">Page {page_num + 1} Specifications</h3>
        <table cellpadding="4" style="border-collapse: collapse; width:100%; color:#f3f4f6; font-size:12px;">
            <tr><td style="color:#9ca3af; width:120px;"><b>Layout Size:</b></td><td>{w_in:.2f} x {h_in:.2f} inches ({int(w_pts)} x {int(h_pts)} pts)</td></tr>
            <tr><td style="color:#9ca3af;"><b>Target Render:</b></td><td>{rendered_w} x {rendered_h} px (at {calc_dpi} DPI)</td></tr>
            <tr><td style="color:#9ca3af;"><b>Embedded Images:</b></td><td>{len(images)} scan(s)</td></tr>
        </table>
        <div style="margin-left: 10px; color:#d1d5db; font-size:11px; margin-top:5px;">
            {native_img_info}
        </div>
        """
        
    if should_close:
        doc.close()
    return html
