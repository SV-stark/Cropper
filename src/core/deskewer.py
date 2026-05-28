import cv2
import numpy as np

def deskew_page(image: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """
    Applies a perspective transform to warp the document region inside 'corners'
    into an upright, rectangular sheet.
    
    Args:
        image: Original BGR image.
        corners: Sorted 4 corners of shape (4, 2) in order [TL, TR, BR, BL].
        
    Returns:
        Warped/Deskewed BGR image.
    """
    tl, tr, br, bl = corners
    
    # Calculate width of new image
    width_a = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
    width_b = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
    max_width = max(int(width_a), int(width_b))
    
    # Calculate height of new image
    height_a = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
    height_b = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
    max_height = max(int(height_a), int(height_b))
    
    # Target coordinates mapping to flat document layout
    dst = np.array([
        [0, 0],
        [max_width - 1, 0],
        [max_width - 1, max_height - 1],
        [0, max_height - 1]
    ], dtype=np.float32)
    
    # Calculate transformation matrix and warp
    M = cv2.getPerspectiveTransform(corners.astype(np.float32), dst)
    warped = cv2.warpPerspective(image, M, (max_width, max_height))
    
    return warped

def enhance_image(image: np.ndarray, mode: str) -> np.ndarray:
    """
    Applies scan enhancement filters.
    
    Args:
        image: Warped/Deskewed BGR image.
        mode: 'color' (deskew only), 'grayscale' (contrast-enhanced gray), 'bw' (clean photocopy scan).
        
    Returns:
        Enhanced image (BGR or Grayscale/Binary).
    """
    if mode == 'color':
        return image
        
    elif mode == 'grayscale':
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        # Apply CLAHE (Contrast Limited Adaptive Histogram Equalization)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced_gray = clahe.apply(gray)
        return cv2.cvtColor(enhanced_gray, cv2.COLOR_GRAY2BGR)
        
    elif mode == 'bw':
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        # Apply bilateral filtering to reduce noise while maintaining edge sharp text
        filtered = cv2.bilateralFilter(gray, 9, 75, 75)
        
        # Adaptive thresholding to convert to binary and flatten shadows/folds
        # Block size 21 (odd), constant C of 10 usually yields clean scans.
        thresh = cv2.adaptiveThreshold(
            filtered, 
            255, 
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
            cv2.THRESH_BINARY, 
            21, 
            10
        )
        return cv2.cvtColor(thresh, cv2.COLOR_GRAY2BGR)
        
    return image

def is_page_blank(image: np.ndarray, std_dev_thresh: float = 10.0, edge_density_thresh: float = 0.0005) -> bool:
    """
    Detects if a deskewed/warped BGR image is blank (contains no content).
    Uses pixel standard deviation and Canny edge density to identify
    flat empty pages (e.g. back pages of scanned sheets).
    """
    if image is None or image.size == 0:
        return True
    
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    
    # 1. Check standard deviation of gray values.
    std_dev = np.std(gray)
    if std_dev < std_dev_thresh:
        return True
        
    # 2. Check edge density using Canny.
    edges = cv2.Canny(gray, 50, 150)
    edge_density = np.sum(edges > 0) / edges.size
    if edge_density < edge_density_thresh:
        return True
        
    return False
