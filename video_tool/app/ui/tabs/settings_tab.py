from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QWidget,
)


class SettingsTab(QWidget):
    def __init__(
        self,
        default_download_dir: str,
        default_output_dir: str,
        default_workers: int,
        default_resolution: int,
        default_cookies_file: str,
        on_save: Callable[[str, str, int, int, str], None],
    ) -> None:
        super().__init__()
        self.on_save = on_save

        self.download_dir_input = QLineEdit(default_download_dir)
        self.output_dir_input = QLineEdit(default_output_dir)

        browse_download_btn = QPushButton("Browse")
        browse_download_btn.clicked.connect(self._browse_download_dir)
        download_row = QHBoxLayout()
        download_row.addWidget(self.download_dir_input)
        download_row.addWidget(browse_download_btn)

        browse_output_btn = QPushButton("Browse")
        browse_output_btn.clicked.connect(self._browse_output_dir)
        output_row = QHBoxLayout()
        output_row.addWidget(self.output_dir_input)
        output_row.addWidget(browse_output_btn)

        self.workers_input = QSpinBox()
        self.workers_input.setRange(1, 16)
        self.workers_input.setValue(default_workers)

        self.resolution_input = QComboBox()
        self.resolution_input.addItems(["2160", "1440", "1080", "720", "480", "360"])
        index = self.resolution_input.findText(str(default_resolution))
        self.resolution_input.setCurrentIndex(index if index >= 0 else 2)

        self.cookies_file_input = QLineEdit(default_cookies_file)
        browse_cookies_btn = QPushButton("Browse")
        browse_cookies_btn.clicked.connect(self._browse_cookies_file)
        cookies_row = QHBoxLayout()
        cookies_row.addWidget(self.cookies_file_input)
        cookies_row.addWidget(browse_cookies_btn)

        save_btn = QPushButton("Save Settings")
        save_btn.clicked.connect(self._save)

        form = QFormLayout(self)
        form.addRow("Download directory", download_row)
        form.addRow("Output directory", output_row)
        form.addRow("Max workers", self.workers_input)
        form.addRow("Max video resolution", self.resolution_input)
        form.addRow("YouTube cookies file (Netscape format)", cookies_row)
        form.addRow(save_btn)

    def _browse_download_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Select download folder")
        if selected:
            self.download_dir_input.setText(selected)

    def _browse_output_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Select output folder")
        if selected:
            self.output_dir_input.setText(selected)

    def _browse_cookies_file(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "Select cookies file (Netscape format)", "", "Text files (*.txt);;All files (*)"
        )
        if selected:
            self.cookies_file_input.setText(selected)

    def _save(self) -> None:
        self.on_save(
            self.download_dir_input.text().strip(),
            self.output_dir_input.text().strip(),
            self.workers_input.value(),
            int(self.resolution_input.currentText()),
            self.cookies_file_input.text().strip(),
        )
