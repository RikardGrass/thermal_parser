# Thermal Parser – GUI (Windows)

## Install (once)
Double-click **`install.bat`**. It installs uv, Python 3.12 and all dependencies into this folder (`.tools\`, `.venv\`) and creates a desktop shortcut. No admin rights needed.

## Start
Double-click **`start_gui.bat`** or the desktop shortcut.

## Use
1. Select a file or folder (DJI/FLIR R-JPEG). A preview appears on the right.
2. Optional: output folder, format (TIFF/NPY), data type, workers, EXIF.
3. Click **Start**. Default output: next to the file, or `<folder>_processed`.

Click a file in the list to preview it. Hover over the image to see pixel temperatures.

## Troubleshooting
| Problem | Fix |
|---|---|
| Download fails (proxy) | `set HTTPS_PROXY=http://proxy:port`, then run `install.bat` from that console |
| DLL cannot be loaded | Install [VC++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe) |
| GUI does not open | See `gui\gui_error.log` |
| Clean reinstall | Delete `.venv` and `.tools`, run `install.bat` |

The original code (`thermal_parser/`, `plugins/`) is unchanged.
