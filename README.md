# Setup and Execution Instructions: PDF Auto-Cropper & Deskewer

This offline Windows application automatically detects document edges in scanned PDFs, deskews them, applies visual scan enhancements, and compiles them back into clean, searchable PDFs.

---

## 🚀 Key Features

*   **Offline Document Edge Detection**: Automatically identifies paper boundaries in scanned PDFs.
*   **Draggable Corner Handles**: Drag the four interactive corner handles to manually adjust the cropping boundary with ease.
*   **Scan Enhancement Filters**:
    *   *Clean B&W Scan*: Converts pages to crisp black text on a pure white background (removes page folds and shadows).
    *   *Enhanced Grayscale*: Boosts document text contrast while keeping smooth gradients.
    *   *Color (Deskew Only)*: Crops and aligns the document while retaining original color layers.
*   **Dynamic Split Preview**: View "Before" and "After" side-by-side or stacked vertically.
*   **Reorganize Pages**: Reorder pages via smooth drag-and-drop right within the sidebar.
*   **Metadata Editor**: Edit PDF attributes (Title, Author, Subject, Creator) dynamically before exporting.
*   **Persistent Themes**: Native Dark and Light stylesheets that synchronize instantly across dialogs.
*   **Lossless & High-Granularity Export**: Supports high-DPI rendering, lossless PNG compilation, and blank-page omission.

---

## 📦 Prerequisites

The application runs entirely offline.
Ensure you have:
*   **Windows OS**
*   **Python 3.10+** installed

---

## 🛠️ Quick Start: How to Run the App

1.  Open **PowerShell** or **Command Prompt** in the project root directory:
    ```powershell
    cd D:\Cropper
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

## 📖 How to Use the Application

1.  **Import PDF**: Open the **Pages** tab in the sidebar and click **File** (to load a single PDF) or **Folder** (to batch load a queue of PDFs).
2.  **Navigate & Inspect**: Select pages from the sidebar list. The page renders in the central canvas with an interactive indigo boundary.
3.  **Manual Adjustment (Optional)**: If the auto-detection is slightly off, grab any of the four circular corner handles on the canvas and drag them to fit the document corners.
4.  **Configure Layout**: Open the **Settings** tab to choose your scan enhancement mode, DPI value, lossless settings, and your preferred **Split View Layout** (Side-by-Side or Top-and-Bottom).
5.  **Export**: Open the **Export** tab to save your aligned, enhanced pages individually or as a compiled PDF.
6.  **Hotkeys**:
    *   `Ctrl+O`: Import PDF
    *   `Ctrl+E`: Export Current Page
    *   `Ctrl+Shift+E`: Export All Pages
    *   `Ctrl+Z` / `Ctrl+Y`: Undo / Redo history
    *   `Spacebar`: Toggle preview split mode
    *   `Up` / `Down` arrows: Navigate document pages

---

## 🤖 GitHub Actions Nightly Builds

The repository is equipped with a GitHub Actions workflow located in `.github/workflows/nightly.yml`. It automatically compiles the application into a single standalone portable `.exe` compressed with UPX and publishes it to a rolling `nightly` pre-release tag upon code push or scheduled interval.
