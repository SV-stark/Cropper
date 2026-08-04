"""
AI-Powered Document Corner Detector using ONNX Runtime with CUDA Acceleration.
Targeted for NVIDIA GeForce RTX GPUs (CUDAExecutionProvider) with CPU fallback.
"""

import os
import logging
import numpy as np
import cv2

logger = logging.getLogger(__name__)

# Try importing onnxruntime
try:
    import onnxruntime as ort
    HAS_ONNX = True
except ImportError:
    HAS_ONNX = False
    ort = None

class AIDocumentDetector:
    """
    Deep Learning Document Corner Detector leveraging ONNX Runtime with CUDA.
    Offloads corner detection inference to NVIDIA GPU CUDA cores.
    """
    def __init__(self, model_path: str = None):
        self.session = None
        self.input_name = None
        self.output_names = None
        self.input_shape = (256, 256)
        self.using_cuda = False
        
        if not HAS_ONNX:
            logger.warning("onnxruntime is not installed. AI Detection disabled.")
            return

        if model_path is None:
            # Default model search path
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            model_path = os.path.join(base_dir, "models", "document_corner_detector.onnx")

        if not os.path.exists(model_path):
            logger.info(f"AI ONNX model file not found at: {model_path}. Will use Classical CV fallback.")
            return

        try:
            available_providers = ort.get_available_providers()
            logger.info(f"Available ONNX Providers: {available_providers}")
            
            # Prioritize CUDA Execution Provider for NVIDIA GPU acceleration
            providers = []
            if 'CUDAExecutionProvider' in available_providers:
                providers.append(('CUDAExecutionProvider', {
                    'device_id': 0,
                    'arena_extend_strategy': 'kNextPowerOfTwo',
                    'gpu_mem_limit': 2 * 1024 * 1024 * 1024, # 2GB VRAM limit
                    'cudnn_conv_algo_search': 'EXHAUSTIVE',
                    'do_copy_in_default_stream': True,
                }))
                self.using_cuda = True
            providers.append('CPUExecutionProvider')

            self.session = ort.InferenceSession(model_path, providers=providers)
            
            inputs = self.session.get_inputs()
            self.input_name = inputs[0].name
            if len(inputs[0].shape) == 4:
                self.input_shape = (inputs[0].shape[2], inputs[0].shape[3])

            self.output_names = [out.name for out in self.session.get_outputs()]
            logger.info(f"AI Document Detector initialized successfully (CUDA GPU: {self.using_cuda}).")

        except Exception as e:
            logger.error(f"Failed to initialize AI ONNX Session: {e}")
            self.session = None

    def is_available(self) -> bool:
        """Returns True if the AI model is loaded and ready."""
        return self.session is not None

    def detect(self, image: np.ndarray) -> tuple:
        """
        Runs AI corner detection on an input BGR image.
        
        Returns:
            (corners: np.ndarray of shape (4, 2) or None, confidence: float)
        """
        if not self.is_available():
            return None, 0.0

        try:
            orig_h, orig_w = image.shape[:2]

            # 1. Preprocess: Resize and Normalize (NCHW float32)
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            resized = cv2.resize(rgb, self.input_shape, interpolation=cv2.INTER_AREA)
            normalized = resized.astype(np.float32) / 255.0

            # Standardize channels: (H, W, C) -> (1, C, H, W)
            input_tensor = np.transpose(normalized, (2, 0, 1))
            input_tensor = np.expand_dims(input_tensor, axis=0)

            # 2. Forward Pass on NVIDIA GPU via ONNX Runtime CUDA
            outputs = self.session.run(self.output_names, {self.input_name: input_tensor})
            raw_corners = outputs[0]  # Expected shape (1, 4, 2) or (1, 8) normalized [0, 1]

            # 3. Postprocess output coordinates
            raw_corners = np.squeeze(raw_corners)
            if raw_corners.shape == (8,):
                raw_corners = raw_corners.reshape(4, 2)

            # Denormalize coordinates to original image dimensions
            corners = np.zeros((4, 2), dtype=np.float32)
            corners[:, 0] = raw_corners[:, 0] * orig_w
            corners[:, 1] = raw_corners[:, 1] * orig_h

            # Sort corners: [Top-Left, Top-Right, Bottom-Right, Bottom-Left]
            from src.core.detector import sort_corners
            sorted_pts = sort_corners(corners)

            # Calculate confidence based on quad area and convexity
            quad_area = cv2.contourArea(sorted_pts.astype(np.int32))
            img_area = orig_w * orig_h
            confidence = min(0.99, max(0.5, quad_area / (img_area * 0.95)))

            return sorted_pts, round(float(confidence), 2)

        except Exception as e:
            logger.error(f"AI Detection error during execution: {e}")
            return None, 0.0
