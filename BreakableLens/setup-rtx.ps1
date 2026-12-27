$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:LOCALAPPDATA 'BreakableLens\Trainer-RTX'
$python = Join-Path $folder 'Scripts\python.exe'
if (!(Test-Path $python)) {
    py -3.12 -m venv $folder
    if ($LASTEXITCODE) { throw 'Install Python 3.12 x64 with the Python launcher.' }
}
& $python -m pip install --only-binary=:all: torch==2.8.0+cu128 torchvision==0.23.0+cu128 --extra-index-url https://download.pytorch.org/whl/cu128
if ($LASTEXITCODE) { throw 'CUDA PyTorch installation failed.' }
& $python -m pip install --only-binary=:all: --extra-index-url https://pypi.nvidia.com tensorrt-cu12-libs==10.13.3.9 tensorrt-cu12-bindings==10.13.3.9
if ($LASTEXITCODE) { throw 'TensorRT installation failed.' }
