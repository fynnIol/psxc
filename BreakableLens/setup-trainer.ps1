$ErrorActionPreference = "Stop"
$folder = Join-Path $env:LOCALAPPDATA "BreakableLens\Trainer-v1"
$python = Join-Path $folder "Scripts\python.exe"
if (!(Test-Path $python)) {
    py -3.12 -m venv $folder
    if ($LASTEXITCODE) {throw "Python 3.12 x64 with the py launcher is required."}
}
& $python -m pip install --only-binary=:all: torch==2.8.0+cpu torchvision==0.23.0+cpu --extra-index-url https://download.pytorch.org/whl/cpu
if ($LASTEXITCODE) {throw "PyTorch installation failed."}
& $python -m pip install --only-binary=:all: ultralytics==8.3.228 onnx==1.19.1 numpy==2.2.6 opencv-python==4.12.0.88
if ($LASTEXITCODE) {throw "Trainer installation failed."}
