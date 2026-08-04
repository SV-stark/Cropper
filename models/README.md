# AI Document Corner Detection ONNX Models

This directory stores ONNX models for GPU-accelerated document corner detection targeting NVIDIA CUDA.

## Model Requirements
- **Filename**: `document_corner_detector.onnx`
- **Execution Provider**: `CUDAExecutionProvider` (NVIDIA GeForce RTX 3050+)
- **Input Tensor**: `[1, 3, 256, 256]` (RGB image normalized to [0, 1])
- **Output Tensor**: `[1, 4, 2]` or `[1, 8]` (Normalized corner coordinates: `[[tl_x, tl_y], [tr_x, tr_y], [br_x, br_y], [bl_x, bl_y]]`)

If `document_corner_detector.onnx` is not present, the application automatically falls back to the classical multi-threshold OpenCV edge detection engine without breaking app execution.
