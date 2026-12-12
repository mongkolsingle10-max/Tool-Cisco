"""OCR engine supporting Tesseract OCR and Windows built-in WinRT OCR fallback."""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class OCRResult:
    text: str
    engine: str
    warnings: list[str]


class OCREngine:
    """Runs offline OCR on screenshots and scanned PDF pages without failing if Tesseract is absent."""

    def __init__(self, preferred_lang: str = "eng") -> None:
        self.preferred_lang = preferred_lang

    @staticmethod
    def find_tesseract() -> str | None:
        found = shutil.which("tesseract")
        if found:
            return found
        candidates = [
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        ]
        for cand in candidates:
            if cand.exists():
                return str(cand)
        return None

    def extract_text(self, image_path: str | Path) -> OCRResult:
        path = Path(image_path).resolve()
        warnings: list[str] = []
        if not path.exists():
            return OCRResult(text="", engine="none", warnings=[f"Image not found: {path}"])

        # 1. Try Tesseract if installed
        tess_cmd = self.find_tesseract()
        if tess_cmd:
            try:
                import pytesseract
                from PIL import Image

                pytesseract.pytesseract.tesseract_cmd = tess_cmd
                with Image.open(path) as img:
                    text = pytesseract.image_to_string(img, lang=self.preferred_lang)
                return OCRResult(text=text.strip(), engine="tesseract", warnings=warnings)
            except Exception as exc:
                warnings.append(f"Tesseract OCR failed ({exc}); trying Windows WinRT OCR.")

        # 2. Try Windows built-in WinRT OCR (Windows 10/11 native, zero external binaries)
        if sys.platform == "win32":
            text, err = self._winrt_ocr(path)
            if err is None:
                return OCRResult(text=text.strip(), engine="windows_winrt_ocr", warnings=warnings)
            warnings.append(f"Windows WinRT OCR unavailable: {err}")

        return OCRResult(
            text="",
            engine="none",
            warnings=warnings
            + [
                "No offline OCR engine produced text. Image is preserved for multimodal AI vision analysis."
            ],
        )

    @staticmethod
    def _winrt_ocr(image_path: Path) -> tuple[str, str | None]:
        """Invoke Windows.Media.Ocr.OcrEngine via Windows PowerShell WinRT projection."""
        escaped = str(image_path).replace("'", "''")
        ps_script = (
            "$ErrorActionPreference = 'Stop'; "
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
            "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | "
            "Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
            "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
            "function Await($op, $type) { "
            "  $m = $asTaskGeneric.MakeGenericMethod($type); "
            "  $t = $m.Invoke($null, @($op)); return $t.GetAwaiter().GetResult() "
            "}; "
            "$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]; "
            "$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]; "
            "$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]; "
            f"$fs = [System.IO.File]::OpenRead('{escaped}'); "
            "try { "
            "  $ras = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($fs); "
            "  $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ras)) ([Windows.Graphics.Imaging.BitmapDecoder]); "
            "  $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]); "
            "  $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
            "  if ($null -eq $engine) { "
            "    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('en-US')) "
            "  }; "
            "  $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]); "
            "  $lines = @($result.Lines | ForEach-Object { $_.Text }); "
            "  Write-Output ($lines -join [Environment]::NewLine) "
            "} finally { $fs.Dispose() }"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=30,
                encoding="utf-8",
                errors="replace",
            )
            if proc.returncode != 0:
                return "", (proc.stderr or proc.stdout).strip()[:300]
            return proc.stdout.strip(), None
        except Exception as exc:
            return "", str(exc)
