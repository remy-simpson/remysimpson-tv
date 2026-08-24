from pathlib import Path
root=Path(SPECPATH)
a=Analysis([str(root/'remysimpson_tv.py')],pathex=[str(root)],binaries=[],datas=[(str(root/'app'/'ui'),'app/ui')],hiddenimports=[],hookspath=[],hooksconfig={},runtime_hooks=[],excludes=['PySide6'],noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,a.binaries,a.datas,[],name='remysimpson-tv',debug=False,bootloader_ignore_signals=False,strip=False,upx=True,console=False)
