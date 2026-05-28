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
    Core edge detection implementation that returns both corners and confidence.
    """
    height, width = image.shape[:2]
    img_area = width * height
    
    default_corners = np.array([
        [int(width * 0.05), int(height * 0.05)],    # Top-Left
        [int(width * 0.95), int(height * 0.05)],    # Top-Right
        [int(width * 0.95), int(height * 0.95)],    # Bottom-Right
        [int(width * 0.05), int(height * 0.95)]     # Bottom-Left
    ], dtype=np.float32)

    # Preprocessing: Grayscale and Bilateral Filter (reduces noise, keeps edges sharp)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.bilateralFilter(gray, 9, 75, 75)
    
    # We will try multiple edge/threshold maps to find a clear document outline
    edge_maps = []
    
    # Method 1: Sensitive Canny Edge Detection with Dilation
    edges_canny = cv2.Canny(blurred, 30, 100)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    dilated_canny = cv2.dilate(edges_canny, kernel, iterations=2)
    edge_maps.append(dilated_canny)
    
    # Method 2: Otsu's Global Thresholding (inverted for white-paper on dark background)
    _, thresh_otsu = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if np.sum(thresh_otsu == 255) > img_area * 0.5:
        thresh_otsu = cv2.bitwise_not(thresh_otsu)
    edge_maps.append(thresh_otsu)
    
    # Method 3: Adaptive Gaussian Thresholding (inverted)
    thresh_adapt = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 21, 10
    )
    edge_maps.append(thresh_adapt)
    
    for emap in edge_maps:
        # Find contours
        contours, _ = cv2.findContours(emap, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]
        
        for contour in contours:
            area = cv2.contourArea(contour)
            if area > min_area_ratio * img_area:
                # Attempt A: Douglas-Peucker polygon approximation (strictly 4 points)
                peri = cv2.arcLength(contour, True)
                approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
                
                if len(approx) == 4 and cv2.isContourConvex(approx):
                    pts = approx.reshape(4, 2).astype(np.float32)
                    confidence = min(1.0, area / (img_area * 0.9))
                    return sort_corners(pts), round(confidence, 2)
                
                # Attempt B: Extreme points of the largest contour region.
                # This works for rounded corners or noisy edges where approxPolyDP has != 4 points.
                pts = contour.reshape(-1, 2)
                
                tl = pts[np.argmin(pts[:, 0] + pts[:, 1])].astype(np.float32)
                br = pts[np.argmax(pts[:, 0] + pts[:, 1])].astype(np.float32)
                
                # Top-Right: y - x is minimum
                tr = pts[np.argmin(pts[:, 1] - pts[:, 0])].astype(np.float32)
                # Bottom-Left: y - x is maximum
                bl = pts[np.argmax(pts[:, 1] - pts[:, 0])].astype(np.float32)
                
                confidence = min(0.5, area / (img_area * 0.9))
                return np.array([tl, tr, br, bl], dtype=np.float32), round(confidence, 2)
                
    # Fallback to default margin corners if detection failed
    return default_corners, 0.0

def detect_document_corners_with_confidence(image: np.ndarray) -> tuple:
    """
    Runs edge detection and returns both the sorted corners and a confidence score.
    
    Returns:
        (corners: np.ndarray of shape (4, 2), confidence: float 0.0 - 1.0)
    """
    return _detect_impl(image, min_area_ratio=0.1)

def detect_document_corners(image: np.ndarray, min_area_ratio: float = 0.1) -> np.ndarray:
    """Convenience wrapper that returns only corners (drops confidence)."""
    corners, _ = _detect_impl(image, min_area_ratio)
    return corners
