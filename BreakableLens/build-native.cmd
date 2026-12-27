@echo off
setlocal
if "%~1"=="" exit /b 1
if not exist "%~1" mkdir "%~1"
pushd "%~1" || exit /b 1
fxc /nologo /O3 /T cs_5_0 /E main /Vn shader /Fh match.h "%~dp0match.hlsl" || exit /b 1
fxc /nologo /O3 /T cs_5_0 /E main /Vn preprocess /Fh preprocess.h "%~dp0preprocess.hlsl" || exit /b 1
cl /nologo /std:c++17 /O2 /EHsc /MT /LD /I. "%~dp0accelerator.cpp" d3d11.lib dxgi.lib /link /OUT:lens_gpu.dll || exit /b 1
popd
