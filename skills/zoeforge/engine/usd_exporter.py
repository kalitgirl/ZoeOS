from pathlib import Path
import subprocess, shutil

def export_usdz(glb_path, usdz_path):
    glb_path,usdz_path=Path(glb_path),Path(usdz_path)
    if not glb_path.exists(): return False,"GLB does not exist."
    exe=shutil.which("usdzconvert")
    if exe:
        p=subprocess.run([exe,str(glb_path),str(usdz_path)],capture_output=True,text=True)
        return (p.returncode==0 and usdz_path.exists(),p.stderr or p.stdout or "usdzconvert finished.")
    return False,("No real GLB→USDZ converter is installed in this runtime. KaliForge3D will not create a renamed/fake USDZ. Install Apple's USD conversion toolchain and retry.")
