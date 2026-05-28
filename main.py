import sys
import os
import traceback
import io

# Calculate root directory robustly (supports PyInstaller frozen executable)
if getattr(sys, 'frozen', False):
    project_root = os.path.dirname(sys.executable)
else:
    project_root = os.path.dirname(os.path.abspath(__file__))

log_path = os.path.join(project_root, "app.log")

import atexit

class LoggerRedirect(io.TextIOBase):
    def __init__(self, filename):
        super().__init__()
        self.terminal = sys.stdout
        self.log = open(filename, "w", encoding="utf-8")
        atexit.register(self.close)

    def close(self):
        try:
            if hasattr(self, "log") and self.log and not self.log.closed:
                self.log.close()
        except Exception:
            pass
        super().close()

    def write(self, message):
        if self.terminal and hasattr(self.terminal, "write"):
            try:
                self.terminal.write(message)
            except Exception:
                pass
        self.log.write(message)
        self.log.flush()
        return len(message)

    def flush(self):
        if self.terminal and hasattr(self.terminal, "flush"):
            try:
                self.terminal.flush()
            except Exception:
                pass
        self.log.flush()

    def fileno(self):
        if self.terminal and hasattr(self.terminal, "fileno"):
            try:
                return self.terminal.fileno()
            except Exception:
                pass
        try:
            return self.log.fileno()
        except Exception:
            return 1

    def isatty(self):
        if self.terminal and hasattr(self.terminal, "isatty"):
            try:
                return self.terminal.isatty()
            except Exception:
                pass
        return False

# Redirect stdout and stderr
sys.stdout = LoggerRedirect(log_path)
sys.stderr = LoggerRedirect(log_path)

def log_uncaught_exception(exctype, value, tb):
    error_msg = "".join(traceback.format_exception(exctype, value, tb))
    print("UNCAUGHT EXCEPTION IN QT EVENT LOOP:")
    print(error_msg)
    sys.__excepthook__(exctype, value, tb)

sys.excepthook = log_uncaught_exception

# Add project root to sys.path to make sure 'src' package imports work cleanly
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from PySide6.QtWidgets import QApplication
from src.gui.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Antigravity PDF Cropper")
    app.setApplicationVersion("1.0.0")
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
