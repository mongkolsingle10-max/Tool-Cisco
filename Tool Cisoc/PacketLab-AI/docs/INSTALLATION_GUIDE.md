# PacketLab AI — Installation Guide

## System Requirements
- **Operating System**: Windows 10 or Windows 11 (64-bit)
- **RAM**: 4 GB minimum (8 GB recommended)
- **Disk Space**: ~500 MB for Portable/Installed build (includes PySide6 Qt runtime and offline `.pkt` codec templates)
- **Cisco Packet Tracer** *(Optional for offline generation; recommended for opening/simulating)*: Cisco Packet Tracer 8.2.x or **9.0.x** (auto-detected by PacketLab AI)
- **Python** *(Source installation only)*: Python 3.10–3.14 (64-bit)

---

## Method 1: Windows Installer (`PacketLab-AI-Setup.exe`)
1. Download or locate `dist\PacketLab-AI-Setup.exe`.
2. Double-click `PacketLab-AI-Setup.exe`.
3. Select the installation folder (default: `%LOCALAPPDATA%\Programs\PacketLab AI`).
4. Choose whether to create Desktop and Start Menu shortcuts and click **Install**.
5. Launch **PacketLab AI** from the Start Menu or Desktop shortcut.
6. To uninstall later, open Windows **Settings → Apps → Installed Apps → PacketLab AI → Uninstall**, or run `uninstall.bat` inside the install folder.

## Method 2: Portable Windows Application (`PacketLab-AI-Portable`)
1. Copy `dist\PacketLab-AI-Portable\` (or extract `dist\PacketLab-AI-Portable.zip`) to any folder or USB drive.
2. Run `PacketLab-AI.exe`.
3. No administrator privileges or registry modifications are required.

## Method 3: Developer / Source Setup
1. Ensure Python 3.10+ is installed.
2. Double-click `setup.bat` (creates `.venv` and installs `requirements.txt`).
3. Double-click `run.bat` to start PacketLab AI.

---

## Optional Integrations

### Cisco Packet Tracer Auto-Detection
PacketLab AI automatically scans the Windows Registry and `C:\Program Files\Cisco Packet Tracer*`. If you installed Packet Tracer to a custom path, open **Settings → Cisco Packet Tracer Installation**, browse to the folder, and click **Auto-Detect**.

### Cloud AI Providers (OpenAI, Anthropic Claude, Google Gemini)
1. Open **Settings → AI Providers & Secure Windows Credential Manager**.
2. Paste your API key into the corresponding password field and click **Save Settings & Credentials**.
   - Keys are saved exclusively inside the **Windows Credential Manager** via `keyring`, never in plaintext files.
3. Click **Test Selected AI Provider** to verify connectivity.
4. When analyzing an exercise with a cloud provider selected, PacketLab AI will always prompt for **explicit consent** before sending uploaded documents or images.

### Local Private AI via Ollama
1. Install [Ollama for Windows](https://ollama.com) and pull a model (e.g., `ollama pull llama3.1` or `ollama pull qwen2.5vl` for vision).
2. In **Settings**, set **Default AI Provider** to **Local Ollama (Private)** and verify the URL (`http://127.0.0.1:11434`).
3. No API key or cloud upload consent is required because inference runs 100% locally.

### Optional Tesseract OCR (for Scanned Khmer PDFs/Images)
Windows 10/11 built-in WinRT OCR works automatically out of the box for English images/scans. For offline Khmer-script OCR, install [Tesseract OCR for Windows](https://github.com/UB-Mannheim/tesseract/wiki) with the `khm` language pack; PacketLab AI detects `tesseract.exe` automatically.
