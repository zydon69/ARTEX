import os
import sys
import subprocess
import shutil
import time
import webbrowser
import platform
from pathlib import Path

def log(msg):
    print(f"[*] {msg}")

def die(msg):
    print(f"[x] {msg}")
    sys.exit(1)

def check_dependencies():
    common_paths = [
        "/opt/homebrew/bin",
        "/opt/homebrew/opt/postgresql@16/bin",
        "/usr/local/bin",
        "/usr/bin",
        "/bin"
    ]
    os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep.join(common_paths)
    
    deps = {
        "go": "Go 1.26+",
        "npm": "Node.js/npm",
        "psql": "PostgreSQL 16"
    }
    missing = []
    for dep, name in deps.items():
        if shutil.which(dep) is None:
            missing.append(name)
    return missing

def build_binary():
    if platform.system() == "Windows":
        build_cmd = ["build.bat"] if os.path.exists("build.bat") else ["bash", "build.sh"]
    else:
        build_cmd = ["./build.sh"]
    
    try:
        subprocess.run(build_cmd, check=True)
        return True
    except Exception:
        return False

def get_binary_path():
    root_binary = Path("artex.exe" if platform.system() == "Windows" else "artex")
    if root_binary.exists():
        return root_binary
    
    dist_dir = Path("dist")
    if dist_dir.exists():
        goos = "windows" if platform.system() == "Windows" else "darwin" if platform.system() == "Darwin" else "linux"
        goarch = "amd64" if platform.machine() == "x86_64" else "arm64" if "arm" in platform.machine() else "amd64"
        binary_name = "artex.exe" if goos == "windows" else "artex"
        found_binary = dist_dir / f"artex-{goos}-{goarch}" / binary_name
        if found_binary.exists():
            return found_binary
            
    return root_binary

def load_env(filepath):
    env = {}
    if Path(filepath).exists():
        with open(filepath) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    key, _, val = line.partition("=")
                    env[key] = val
    return env

def check_db_status():
    try:
        subprocess.run(["psql", "-U", "postgres", "-c", "SELECT 1;"], check=True, capture_output=True)
        return True
    except Exception:
        return False

def create_default_env():
    if not Path(".env").exists():
        log("Creating default .env file...")
        content = "ARTEX_PG_DSN=postgres://postgres@localhost:5432/artex\nARTEX_SECRET_KEY=change-me-to-something-long\n"
        with open(".env", "w") as f:
            f.write(content)
        log("Created .env. Please update it with your database credentials if necessary.")

def main():
    create_default_env()
    binary = get_binary_path()
    
    if not binary.exists():
        log("Binary not found. Attempting to build...")
        missing = check_dependencies()
        if missing:
            die(f"Missing build dependencies: {', '.join(missing)}. Please install them first.")
        if not build_binary():
            die("Build failed. Please check the logs above.")

    log("Installing Python dependencies...")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "requests"], check=True, capture_output=True)
    except Exception:
        pass

    import requests

    if not Path(".env").exists() and not Path("config.json").exists():
        log("Warning: No .env or config.json found. Server may fail to start without database config.")
    
    if not check_db_status():
        log("Warning: PostgreSQL server does not seem to be reachable. Please ensure it is running.")

    log("Starting ARTEX server...")
    env = os.environ.copy()
    env.update(load_env(".env"))
    env["ARTEX_BIND_ADDR"] = "127.0.0.1"
    
    try:
        process = subprocess.Popen(
            [str(binary)], 
            env=env, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.STDOUT, 
            text=True
        )
        log("Waiting for server to be ready...")
        
        ready = False
        for _ in range(30):
            try:
                r = requests.get("http://127.0.0.1:8787/api/health", timeout=2)
                if r.status_code == 200:
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(1)
        
        if not ready:
            logs = process.stdout.read()
            if "no database config found" in logs:
                die("Server failed to start: Database configuration missing. Please create a .env file with your PostgreSQL credentials.")
            die(f"Server failed to start within 30 seconds.\nLast logs:\n{logs[-500:]}")
            
        log("Server is ready! Opening browser...")
        webbrowser.open("http://127.0.0.1:8787")
        
        log("Press Ctrl+C to stop the server. Streaming logs below:")
        try:
            for line in process.stdout:
                print(line.strip())
        except KeyboardInterrupt:
            pass
            
    except KeyboardInterrupt:
        log("Stopping server...")
    finally:
        if 'process' in locals():
            process.terminate()
            log("Server stopped.")

if __name__ == "__main__":
    main()
