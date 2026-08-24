"""Construit dist/remysimpson-tv.exe avec PyInstaller."""
import subprocess,sys
if __name__=='__main__':
 subprocess.check_call([sys.executable,'-m','pip','install','--upgrade','pyinstaller'])
 raise SystemExit(subprocess.call([sys.executable,'-m','PyInstaller','--clean','remysimpson_tv.spec']))
