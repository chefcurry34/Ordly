"""Application entry point."""

import sys


def main() -> int:
    """Launch the desktop application."""
    try:
        from PySide6.QtWidgets import QApplication

        from .platforms.user_paths import user_paths
    except ModuleNotFoundError as error:
        if error.name not in {"PySide6", "platformdirs"}:
            raise
        print(f"Ordly needs {error.name} to open its desktop window.", file=sys.stderr)
        return 1

    from .ui.window import PreviewWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Ordly")
    window = PreviewWindow(user_paths())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
