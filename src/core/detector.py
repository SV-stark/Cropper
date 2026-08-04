import cv2
import numpy as np

def sort_corners(pts: np.ndarray) -> np.ndarray:
    """
    Sorts 4 corners in order: [Top-Left, Top-Right, Bottom-Right, Bottom-Left].
    
    Points are ordered consistently:
    1. Sum of (x + y): Top-left will have the smallest sum, Bottom-right the largest sum.
    2. Difference of (y - x): Top-right has the smallest difference, Bottom-left the largest.
    """
    rect = np.zeros((4, 2), dtype=np.float32)
    
    # x + y sum
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]   # Top-Left
    rect[2] = pts[np.argmax(s)]   # Bottom-Right
    
    # y - x difference
    diff = np.diff(pts, axis=1).flatten()
    rect[1] = pts[np.argmin(diff)]  # Top-Right
    rect[3] = pts[np.argmax(diff)]  # Bottom-Left
    
    return rect

def _detect_impl(image: np.ndarray, min_area_ratio: float = 0.1) -> tuple:
    """
    Professional document edge detection algorithm.
    Includes downscaling for noise reduction/performance, morphological closing,
    dynamic epsilon Douglas-Peucker sweeps, and robust minAreaRect/convex-hull fallbacks.
    """
    orig_h, orig_w = image.shape[:2]
    
    default_corners = np.array([
        [int(orig_w * 0.05), int(orig_h * 0.05)],    # Top-Left
        [int(orig_w * 0.95), int(orig_h * 0.05)],    # Top-Right
        [int(orig_w * 0.95), int(orig_h * 0.95)],    # Bottom-Right
        [int(orig_w * 0.05), int(orig_h * 0.95)]     # Bottom-Left
    ], dtype=np.float32)

    # 1. Downscale image for noise filtering & speed boost
    max_dim = 800.0
    scale = 1.0
    if max(orig_h, orig_w) > max_dim:
        scale = max_dim / max(orig_h, orig_w)
        w_scaled = int(orig_w * scale)
        h_scaled = int(orig_h * scale)
        proc_img = cv2.resize(image, (w_scaled, h_scaled), interpolation=cv2.INTER_AREA)
    else:
        proc_img = image.copy()
        
    h, w = proc_img.shape[:2]
    img_area = w * h

    # Preprocessing: Grayscale and Bilateral Filter (noise reduction with edge preservation)
    gray = cv2.cvtColor(proc_img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.bilateralFilter(gray, 9, 75, 75)
    
    # 2. Build multi-method edge maps with Morphological Closing
    edge_maps = []
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    
    # Method 1: Sensitive Canny Edge Detection with Dilation & Closing
    edges_canny = cv2.Canny(blurred, 30, 120)
    dilated_canny = cv2.dilate(edges_canny, kernel, iterations=1)
    closed_canny = cv2.morphologyEx(dilated_canny, cv2.MORPH_CLOSE, kernel, iterations=1)
    edge_maps.append(closed_canny)
    
    # Method 2: Otsu's Thresholding with Closing
    _, thresh_otsu = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if np.sum(thresh_otsu == 255) > img_area * 0.5:
        thresh_otsu = cv2.bitwise_not(thresh_otsu)
    closed_otsu = cv2.morphologyEx(thresh_otsu, cv2.MORPH_CLOSE, kernel, iterations=1)
    edge_maps.append(closed_otsu)
    
    # Method 3: Adaptive Gaussian Thresholding (inverted) with Closing
    thresh_adapt = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 21, 10
    )
    closed_adapt = cv2.morphologyEx(thresh_adapt, cv2.MORPH_CLOSE, kernel, iterations=1)
    edge_maps.append(closed_adapt)
    
    # 3. Process Edge Maps
    for emap in edge_maps:
        contours, _ = cv2.findContours(emap, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]
        
        for contour in contours:
            area = cv2.contourArea(contour)
            if area > min_area_ratio * img_area:
                # Find convex hull to smooth small boundary irregularities
                hull = cv2.convexHull(contour)
                peri = cv2.arcLength(hull, True)
                
                # Attempt A: Dynamic Douglas-Peucker Epsilon Sweep (Standard is 0.02 * peri)
                # We sweep epsilon from 0.01 to 0.15 of perimeter to find a clean 4-corner quad
                for eps_factor in np.arange(0.01, 0.16, 0.005):
                    approx = cv2.approxPolyDP(hull, eps_factor * peri, True)
                    if len(approx) == 4 and cv2.isContourConvex(approx):
                        pts = approx.reshape(4, 2).astype(np.float32)
                        # Upscale back to original dimensions
                        pts_upscaled = pts / scale
                        confidence = min(1.0, area / (img_area * 0.9))
                        return sort_corners(pts_upscaled), round(confidence, 2)

                # Attempt B: Minimum Area Bounding Box (Highly robust fallback for clean quads)
                rect = cv2.minAreaRect(hull)
                box = cv2.boxPoints(rect)
                box_area = rect[1][0] * rect[1][1]
                
                # Check if the bounding box is a valid representation of the page
                if box_area > min_area_ratio * img_area:
                    pts = box.astype(np.float32)
                    pts_upscaled = pts / scale
                    # Bounding boxes are guaranteed convex, return them with moderate confidence
                    confidence = min(0.7, area / (img_area * 0.9))
                    return sort_corners(pts_upscaled), round(confidence, 2)
                
                # Attempt C: Diagonal Projection extreme points fallback
                pts = hull.reshape(-1, 2)
                tl = pts[np.argmin(pts[:, 0] + pts[:, 1])].astype(np.float32)
                br = pts[np.argmax(pts[:, 0] + pts[:, 1])].astype(np.float32)
                tr = pts[np.argmin(pts[:, 1] - pts[:, 0])].astype(np.float32)
                bl = pts[np.argmax(pts[:, 1] - pts[:, 0])].astype(np.float32)
                
                quad = np.array([tl, tr, br, bl], dtype=np.float32)
                quad_upscaled = quad / scale
                confidence = min(0.5, area / (img_area * 0.9))
                return sort_corners(quad_upscaled), round(confidence, 2)
                
    # Fallback to default margin corners if detection failed
    return default_corners, 0.0

# Initialize lazy AI GPU detector instance
_ai_detector = None

def get_ai_detector():
    global _ai_detector
    if _ai_detector is None:
        try:
            from src.core.ai_detector import AIDocumentDetector
            _ai_detector = AIDocumentDetector()
        except Exception:
            _ai_detector = False
    return _ai_detector if _ai_detector else None

def detect_document_corners_with_confidence(image: np.ndarray) -> tuple:
    """
    Runs document corner detection. 
    First attempts NVIDIA GPU AI-accelerated ONNX detection.
    Falls back seamlessly to classical OpenCV edge pipeline if model/GPU is unavailable.
    
    Returns:
        (corners: np.ndarray of shape (4, 2), confidence: float 0.0 - 1.0)
    """
    # 1. Try AI GPU Detector first (Route 1)
    ai_det = get_ai_detector()
    if ai_det and ai_det.is_available():
        ai_corners, ai_conf = ai_det.detect(image)
        if ai_corners is not None and ai_conf >= 0.4:
            return ai_corners, ai_conf

    # 2. Classical OpenCV fallback
    return _detect_impl(image, min_area_ratio=0.1)

def detect_document_corners(image: np.ndarray, min_area_ratio: float = 0.1) -> np.ndarray:
    """Convenience wrapper that returns only corners (drops confidence)."""
    corners, _ = detect_document_corners_with_confidence(image)
    return corners

