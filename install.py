#!/usr/bin/python3
"""Install or migrate Orbit for the current user, preserving local history."""
from pathlib import Path
import json,os,shutil,subprocess,tempfile,time

APP_ID='local.orbit.Storage'
ICON_FILES=tuple('orbita-'+str(size)+'.png' for size in (16,32,64,128,256,512,1024))+('orbita.svg',)

def desktop_string(value):
    value=str(value)
    if any(c in value for c in ('\0','\n','\r')):
        raise ValueError('Desktop entry paths must not contain control characters.')
    return value.replace('\\','\\\\')

def quote_exec_arg(value):
    value=str(value)
    if any(c in value for c in ('=', '%')):
        raise ValueError('The desktop executable path must not contain an equals sign or percent sign.')
    # Quote the Exec argument first, then encode the Desktop Entry string.
    value=value.replace('\\','\\\\').replace('"','\\"').replace('`','\\`').replace('$','\\$').replace('%','%%')
    return desktop_string('"'+value+'"')

LEGACY_ID='local.orbita.Storage'

def owned_install(path,ids):
    try:
        marker=path/'INSTALLATION.json'
        return path.is_dir() and not path.is_symlink() and marker.is_file() and not marker.is_symlink() and json.loads(marker.read_text()).get('app_id') in ids
    except (OSError,ValueError):return False

def main():
    source=Path(__file__).resolve().parent;home=Path.home()
    if os.geteuid()==0:raise SystemExit('Run this installer as your regular user, without sudo.')
    subprocess.run(['/usr/bin/python3','-c','from PyQt5 import QtCore,QtGui,QtWidgets,QtNetwork'],check=True)
    applications=home/'Applications';applications.mkdir(parents=True,exist_ok=True)
    target=applications/'Orbit';legacy=applications/'Orbita'
    quote_exec_arg(target/'Orbit')  # Validate the launcher path before replacing a bundle.
    if target.exists() and not owned_install(target,{APP_ID}):raise SystemExit('Applications/Orbit exists and is not this app; it was not replaced.')
    stage=Path(tempfile.mkdtemp(prefix='.orbit-install-',dir=applications))
    try:
        shutil.copy2(source/'launch.py',stage/'launch.py')
        shutil.copytree(source/'orbita',stage/'orbita',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        (stage/'assets').mkdir()
        for name in ICON_FILES:
            icon=source/'assets'/name
            if icon.is_symlink() or not icon.is_file():raise ValueError('Missing or unsafe icon asset: '+name)
            shutil.copy2(icon,stage/'assets'/name)
        shutil.copy2(source/'orbita-launcher',stage/'Orbit');(stage/'Orbit').chmod(0o755)
        (stage/'INSTALLATION.json').write_text(json.dumps({'app_id':APP_ID,'version':'1.2.1','installed_at':time.time(),'legacy_state_directory':'.local/state/orbita'},indent=2))
        for name in ['README.md']:
            if (source/name).exists():shutil.copy2(source/name,stage/name)
        if target.exists():target.rename(applications/('.Orbit-previous-'+time.strftime('%Y%m%d-%H%M%S')))
        stage.rename(target)
    finally:
        if stage.exists():shutil.rmtree(stage)
    # Migrate only this app's old bundle; never touch another application.
    if legacy.exists() and owned_install(legacy,{LEGACY_ID}):
        legacy.rename(applications/('.Orbit-legacy-'+time.strftime('%Y%m%d-%H%M%S')))
    icons=home/'.local/share/icons/hicolor'
    for size in (16,32,64,128,256,512):
        folder=icons/f'{size}x{size}'/'apps';folder.mkdir(parents=True,exist_ok=True)
        shutil.copy2(target/'assets'/f'orbita-{size}.png',folder/(APP_ID+'.png'))
    folder=icons/'scalable/apps';folder.mkdir(parents=True,exist_ok=True)
    shutil.copy2(target/'assets/orbita.svg',folder/(APP_ID+'.svg'))
    desktop=home/'.local/share/applications'/f'{APP_ID}.desktop';desktop.parent.mkdir(parents=True,exist_ok=True)
    executable=quote_exec_arg(target/'Orbit')
    try_executable=desktop_string(target/'Orbit')
    icon_path=desktop_string(target/'assets/orbita-256.png')
    desktop.write_text('[Desktop Entry]\nVersion=1.0\nType=Application\nName=Orbit\n'
        'GenericName=Storage Manager\nGenericName[es]=Administrador de almacenamiento\n'
        'Comment=Review and reclaim storage on / and your home folder\nComment[es]=Revisa y recupera espacio en / y tu carpeta personal\n'
        f'Exec={executable}\nTryExec={try_executable}\nIcon={icon_path}\n'
        'Terminal=false\nCategories=System;Filesystem;\nStartupNotify=true\nStartupWMClass=orbit\n'
        'Keywords=storage;disk;space;cleanup;cache;\nKeywords[es]=disco;espacio;almacenamiento;limpieza;cache;\n'
        'Actions=System;Home;\n\n[Desktop Action System]\nName=Review system /\nName[es]=Revisar Sistema /\n'
        f'Exec={executable} --page system\n\n[Desktop Action Home]\nName=Review home folder\nName[es]=Revisar carpeta personal\nExec={executable} --page home\n',encoding='utf-8')
    desktop.chmod(0o644)
    old_desktop=desktop.with_name(LEGACY_ID+'.desktop')
    if old_desktop.exists() and f'TryExec={legacy}/Orbita' in old_desktop.read_text():old_desktop.unlink()
    for cmd in [['/usr/bin/desktop-file-validate',str(desktop)],['/usr/bin/update-desktop-database',str(desktop.parent)]]:
        if Path(cmd[0]).exists():subprocess.run(cmd,check=True)
    state=home/'.local/state/orbita';state.mkdir(parents=True,exist_ok=True,mode=0o700)
    print('Installed:',target);print('Launcher:',desktop);print('Executable:',target/'Orbit')
    return 0
if __name__=='__main__':raise SystemExit(main())
