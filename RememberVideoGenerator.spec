# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

block_cipher = None

hiddenimports = collect_submodules("src") + [
    "PIL._tkinter_finder",
    "contextily",
    "xyzservices",
    "rasterio",
    "rasterio.sample",
    "rasterio.control",
    "rasterio._env",
    "rasterio.env",
    "pyproj",
    "pyproj.datadir",
    "imageio",
    "imageio_ffmpeg",
]

datas = (
    copy_metadata("imageio")
    + copy_metadata("imageio_ffmpeg")
    + copy_metadata("tqdm")
)
binaries = []

for package in ("pyproj", "imageio_ffmpeg", "xyzservices", "imageio"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=["."],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["geopandas", "scipy", "IPython", "notebook"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="RememberVideoGenerator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
