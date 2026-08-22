import os
import sys
import shutil
import time
import subprocess

def force_remove_dir(dir_path):
    if not os.path.exists(dir_path):
        return
    for attempt in range(5):
        try:
            # Try renaming first to release lock
            temp_path = f"{dir_path}_trash_{int(time.time())}_{attempt}"
            os.rename(dir_path, temp_path)
            shutil.rmtree(temp_path, ignore_errors=True)
            return
        except Exception:
            try:
                shutil.rmtree(dir_path, ignore_errors=True)
                if not os.path.exists(dir_path):
                    return
            except Exception:
                pass
        time.sleep(1)

def main():
    print("=== STARTING COMPLETE BUILD PIPELINE ===")

    # 1. Clean dist and build safely
    for folder in ['build', 'dist']:
        force_remove_dir(folder)

    # 2. Run PyInstaller
    cmd_pyi = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--onedir", "--windowed",
        "--icon=app_icon.ico", "--name=PDFCardTool",
        "--exclude-module", "torch",
        "--exclude-module", "scipy",
        "--exclude-module", "pandas",
        "--exclude-module", "numpy",
        "--exclude-module", "matplotlib",
        "--exclude-module", "cv2",
        "--exclude-module", "sklearn",
        "--exclude-module", "pythonnet",
        "--exclude-module", "clr",
        "--exclude-module", "clr_loader",
        "--exclude-module", "Cython",
        "--exclude-module", "cython",
        "--exclude-module", "pygments",
        "gui_app.py"
    ]
    print("Executing PyInstaller...")
    res_pyi = subprocess.run(cmd_pyi, capture_output=True, text=True)
    if res_pyi.returncode != 0:
        print("PyInstaller failed:\n", res_pyi.stderr)
        sys.exit(1)
    print("PyInstaller build finished.")

    # 3. Ensure PDFCardTool.exe is inside dist\PDFCardTool\
    src_exe = os.path.join("build", "PDFCardTool", "PDFCardTool.exe")
    dst_dir = os.path.join("dist", "PDFCardTool")
    dst_exe = os.path.join(dst_dir, "PDFCardTool.exe")

    os.makedirs(dst_dir, exist_ok=True)
    if os.path.exists(src_exe):
        shutil.copy(src_exe, dst_exe)
        print(f"Copied {src_exe} -> {dst_exe}")

    if not os.path.exists(dst_exe):
        print("ERROR: PDFCardTool.exe is missing from dist!")
        sys.exit(1)
    print(f"Verified {dst_exe} size: {os.path.getsize(dst_exe)} bytes.")

    # 4. Run Inno Setup Compiler
    iscc_path = r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    if not os.path.exists(iscc_path):
        print(f"ERROR: Inno Setup compiler not found at {iscc_path}")
        sys.exit(1)

    print("Compiling Inno Setup Installer...")
    res_iscc = subprocess.run([iscc_path, "setup_script.iss"], capture_output=True, text=True)
    if res_iscc.returncode != 0:
        print("ISCC failed:\n", res_iscc.stderr)
        sys.exit(1)

    print("Installer compiled successfully.")

    # 5. Copy PDFCardTool_Setup.exe to parent folder
    setup_src = "PDFCardTool_Setup.exe"
    setup_parent = r"C:\Users\Namisme\Downloads\New folder (284)\PDFCardTool_Setup.exe"
    if os.path.exists(setup_src):
        shutil.copy(setup_src, setup_parent)
        print(f"Copied installer to parent directory: {setup_parent}")

    print("=== BUILD PIPELINE COMPLETED SUCCESSFULLY ===")

if __name__ == "__main__":
    main()
