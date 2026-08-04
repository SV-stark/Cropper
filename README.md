# Antigravity PDF Cropper & Deskewer

An offline, high-performance desktop application built with PySide6, OpenCV, and ONNX Runtime CUDA GPU Acceleration that automates document edge detection, deskews pages, applies visual scan enhancements, and compiles them back into clean, optimized PDF documents.

---

## 🏗️ System Architecture & Processing Pipeline

The following diagram illustrates the offline processing lifecycle of a loaded document:

```mermaid
graph TD
    A[Scanned PDF File] --> B[PyMuPDF Document Loader]
    B --> C[Background Thumbnail Generator]
    B --> D[Active Page Frame Extraction]
    D --> E{AI GPU Detector Available?}
    E -->|Yes: NVIDIA CUDA / TensorRT| F[ONNX Deep Learning Corner Inference]
    E -->|No: CPU Fallback| G[Computer Vision Edge Pipeline: Bilateral & Otsu]
    F --> H[Autocrop Corners & Confidence Estimation]
    G --> H
    H -->|Interactive Canvas| I[Manual Corner Handle Fine-Tuning]
    I --> J[Lossless Perspective Transform & Deskew]
    J -->|Scan Enhancements: B&W, Grayscale, Color| K[Thread-Safe Enhancements Cache]
    K --> L[Background PDF Compiler Worker]
    L --> M[Optimized Production PDF]
```

---

## ✨ Key Capabilities

### ⚡ AI GPU & Computer Vision Corner Detection
*   **NVIDIA CUDA Acceleration**: Offloads deep learning ONNX corner detection directly to NVIDIA GPU CUDA/TensorRT cores via `onnxruntime-gpu` for sub-5ms per-page corner estimation.
*   **Hybrid Fallback Engine**: Seamlessly falls back to adaptive bilateral filtering, Otsu's thresholding, and Canny contour detection if GPU or model file is unavailable.
*   **Confidence Badge Indicators**: Categorizes detection accuracy visually (`🟢 Green >= 75%`, `🟡 Yellow >= 40%`, `🔴 Red < 40%`) inside the thumbnail index.

### 🎛️ Refactored Multi-Tab Sidebar
*   **📂 Pages Tab**: Manages file and folder imports, PDF queues, visual page indexes, and the drag-and-drop page reordering pipeline.
*   **⚙️ Settings Tab**: Customizes enhancement modes, output rendering DPIs, lossless parameters, and split preview orientations.
*   **📤 Export Tab**: Monitors single-page and batch compile progress with real-time feedback.

### 🖥️ High-Fidelity Interactive Canvas
*   **Custom Split Layout**: Toggle between **Side-by-Side (Horizontal)** and **Top-and-Bottom (Vertical)** views to evaluate original vs. processed previews.
*   **Undo/Redo Stack**: Preserves full state histories (corners and rotated image buffers) to allow smooth rollbacks of edits.
*   **Keyboard Navigation**: Built-in hotkeys mapped for fast operations without losing focus on settings.

---

## 🚀 Getting Started

> [!IMPORTANT]
> This application runs completely offline. All image processing, GPU inference, and PDF compilation occur locally on your machine.

### Prerequisites
*   **Windows OS** (optimized for Windows 10/11)
*   **Python 3.10+**
*   *Optional*: **NVIDIA GPU** with CUDA support for hardware-accelerated AI corner detection.

### Local Setup & Execution
1.  Open **PowerShell** or **Command Prompt** in the project root:
    ```powershell
    cd E:\Cropper
    ```
2.  **Activate the virtual environment**:
    *   *In PowerShell*:
        ```powershell
        .\venv\Scripts\Activate.ps1
        ```
    *   *In Command Prompt (cmd)*:
        ```cmd
        .\venv\Scripts\activate.bat
        ```
3.  **Install dependencies**:
    ```powershell
    pip install -r requirements.txt
    ```
4.  **Launch the application**:
    ```powershell
    python src/main.py
    ```

---

## ⌨️ Productivity Keyboard Shortcuts

To accelerate document processing, the following global hotkeys are mapped:

| Shortcut | Description |
| :--- | :--- |
| `Ctrl + O` | Import PDF File |
| `Ctrl + E` | Export Current Page |
| `Ctrl + Shift + E` | Export All Pages |
| `Ctrl + Z` | Undo last corner edit or page rotation |
| `Ctrl + Y` | Redo last reverted action |
| `Spacebar` | Toggle Preview Split mode |
| `Up / Down Arrow` | Navigate between document pages |

---

## 🤖 Continuous Integration & Nightly Builds

The repository integrates a robust CI/CD workflow in `.github/workflows/nightly.yml`:

> [!NOTE]
> Every codebase update on the `main` branch, scheduled daily check, or manual execution triggers a Windows runner to install requirements, compile the standalone executable using PyInstaller, compress the binary with UPX, and publish it under a rolling `nightly` pre-release tag.

