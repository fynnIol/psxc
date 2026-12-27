# Run PyInstaller from the BreakableLens directory after build-native.cmd.
from pathlib import Path
base = Path(SPECPATH)
a = Analysis(
    [str(base/'lens.py')],
    binaries=[(str(base/'native'/'lens_gpu.dll'),'.')],
    datas=[(str(base/name),'.') for name in ('trainer.py','rtx.py')],
    excludes=['sympy','matplotlib','IPython','torch','scipy','pandas'],
)
# Lens only uses still images. The training process has its own OpenCV package.
a.binaries = [b for b in a.binaries if 'opencv_videoio_ffmpeg' not in b[0].lower()]
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='BreakableLens',
          console=False,upx=False,icon=str(base.parent/'src-tauri/icons/icon.ico'))

