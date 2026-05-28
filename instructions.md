# Setup and Execution Instructions: PDF Auto-Cropper & Deskewer

This offline Windows application automatically detects document edges in scanned PDFs, deskews them, applies visual enhancements, and compiles them back into clean PDFs.

---

## 1. Prerequisites

The application runs entirely offline. A virtual environment has already been created for you with all dependencies installed.

Ensure you have:
*   Windows OS
*   Python 3.10+ installed

---

## 2. Quick Start: How to Run the App

1.  Open **PowerShell** or **Command Prompt** in the project root directory:
    ```powershell
    cd F:\Cropper
    ```

2.  **Activate the virtual environment**:
    *   **In PowerShell**:
        ```powershell
        .\venv\Scripts\Activate.ps1
        ```
    *   **In Command Prompt (cmd)**:
        ```cmd
        .\venv\Scripts\activate.bat
        ```

3.  **Launch the application**:
    ```powershell
    python src/main.py
    ```

---

## 3. How to Use the Application

1.  **Import PDF**: Click **Import PDF File** in the sidebar and select a scanned PDF.
2.  **Navigate & Inspect**: Select pages from the sidebar list. You will see the page rendered in the central canvas with an interactive indigo boundary.
3.  **Manual Adjustment (Optional)**: If the auto-detection is slightly off, grab any of the four circular corner handles on the canvas and drag them to fit the document corners perfectly.
4.  **Select Enhancement Filter**:
    *   **Clean B&W Scan**: Binarizes the page to output crisp black text on a flat white background (removes page shadows and folds).
    *   **Enhanced Grayscale**: Enhances text contrast and gradients.
    *   **Color (Deskew Only)**: Rotates and crops the document, preserving original color channels.
5.  **Export**:
    *   Click **Export Current Page** to save only the active page.
    *   Click **Export All Pages** to process and merge all pages into a single output PDF.
