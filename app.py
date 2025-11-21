import glob
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET

# --- SETTINGS ---
# Default package if left empty at prompt
DEFAULT_PACKAGE_NAME = "System.Text.Json"
# Must match the <add key="..."> name in nuget.config
TARGET_SOURCE_NAME = "MyProGet"
# API key now read from .env file close to this script (API_KEY=...)
API_KEY = None
NUGET_DOWNLOAD_URL = "https://dist.nuget.org/win-x86-commandline/latest/nuget.exe"

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
NUGET_EXE_PATH = os.path.join(SCRIPT_DIR, "nuget.exe")
CONFIG_FILE_PATH = os.path.join(SCRIPT_DIR, "nuget.config")
TEMP_DIR = os.path.join(SCRIPT_DIR, "temp_packages")
ENV_FILE_PATH = os.path.join(SCRIPT_DIR, ".env")


def check_prerequisites():
    if not os.path.exists(CONFIG_FILE_PATH):
        print(f"!! ERROR: {CONFIG_FILE_PATH} not found. Please create it.")
        sys.exit(1)
    if API_KEY is None:
        print("!! ERROR: API_KEY is missing. Set it in .env as API_KEY=...")
        sys.exit(1)


def get_source_url():
    try:
        tree = ET.parse(CONFIG_FILE_PATH)
        root = tree.getroot()
        sources = root.find("packageSources")
    except ET.ParseError as exc:
        print(f"!! ERROR: nuget.config could not be read: {exc}")
        sys.exit(1)

    if sources is None:
        print("!! ERROR: <packageSources> not found in nuget.config.")
        sys.exit(1)

    for add in sources.findall("add"):
        if add.attrib.get("key") == TARGET_SOURCE_NAME:
            return add.attrib.get("value")

    print(f"!! ERROR: Source {TARGET_SOURCE_NAME} not found in nuget.config.")
    sys.exit(1)


def ensure_allow_insecure(source_url):
    """Ensure allowInsecureConnections is set for the HTTP feed."""
    try:
        subprocess.run(
            [
                NUGET_EXE_PATH,
                "config",
                "-Set",
                "allowInsecureConnections=true",
                "-ConfigFile",
                CONFIG_FILE_PATH,
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        subprocess.run(
            [
                NUGET_EXE_PATH,
                "sources",
                "Update",
                "-Name",
                TARGET_SOURCE_NAME,
                "-Source",
                source_url,
                "-ConfigFile",
                CONFIG_FILE_PATH,
                "-AllowInsecureConnections",
                "-NonInteractive",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        print(
            "!! ERROR: allowInsecureConnections could not be set:"
            f"\n{(exc.stdout or '').strip()}\n{(exc.stderr or '').strip()}"
        )
        sys.exit(1)


def ensure_nuget_cli():
    """Ensure nuget.exe exists; if missing, offer to download the latest CLI."""
    if os.path.exists(NUGET_EXE_PATH):
        return

    print(f"!! nuget.exe not found at: {NUGET_EXE_PATH}")
    choice = input("Download nuget.exe automatically? (Y/N) [Y]: ").strip().lower()
    if choice not in ("", "y", "yes"):
        print("Please download nuget.exe manually from:")
        print("  https://dist.nuget.org/win-x86-commandline/latest/nuget.exe")
        print(f"Place it at: {NUGET_EXE_PATH}")
        sys.exit(1)

    print("--> Downloading nuget.exe ...")
    try:
        with urllib.request.urlopen(NUGET_DOWNLOAD_URL, timeout=60) as resp:
            content = resp.read()
        with open(NUGET_EXE_PATH, "wb") as f:
            f.write(content)
        print("--> nuget.exe downloaded.")
    except Exception as exc:
        print(f"!! ERROR: nuget.exe could not be downloaded: {exc}")
        sys.exit(1)


def update_nuget_self():
    """Update nuget.exe itself; warn but continue on failure."""
    print("--> Checking for nuget.exe update...")
    try:
        result = subprocess.run(
            [
                NUGET_EXE_PATH,
                "update",
                "-self",
                "-NonInteractive",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.stdout.strip():
            print(result.stdout.strip())
    except subprocess.CalledProcessError as exc:
        print(
            "!! WARN: nuget.exe self-update failed; continuing."
            f"\n{(exc.stdout or '').strip()}\n{(exc.stderr or '').strip()}"
        )


def ask_package_and_version():
    pkg = input(f"Package name [default: {DEFAULT_PACKAGE_NAME}]: ").strip() or DEFAULT_PACKAGE_NAME
    all_versions_answer = input("Download all versions? (Y/N) [N]: ").strip().lower()
    all_versions = all_versions_answer == "y"

    version = None
    if not all_versions:
        version = input("Specific version (leave empty to use latest stable): ").strip()
        if not version:
            version = None

    return pkg, all_versions, version


def fetch_versions_from_nuget(package_name, include_prerelease=False):
    """Fetch version list directly from the NuGet flat container."""
    url = f"https://api.nuget.org/v3-flatcontainer/{package_name.lower()}/index.json"
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"!! ERROR: Versions could not be fetched: {exc}")
        sys.exit(1)

    versions = data.get("versions", [])
    if not versions:
        print("!! ERROR: No versions found.")
        sys.exit(1)

    if not include_prerelease:
        versions = [v for v in versions if "-" not in v]

    if not versions:
        print("!! ERROR: No stable versions found.")
        sys.exit(1)

    return versions


def download_single(package_name, version):
    label = version or "latest stable"
    print(f"--> Downloading [{package_name} {label}] ...")

    cmd = [
        NUGET_EXE_PATH,
        "install",
        package_name,
        "-OutputDirectory",
        TEMP_DIR,
        "-NonInteractive",
        "-ConfigFile",
        CONFIG_FILE_PATH,
    ]

    if version:
        cmd.extend(["-Version", version])
        if "-" in version:  # allow prerelease/rc explicitly
            cmd.append("-Prerelease")

    try:
        subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        print(
            "!! ERROR: Package could not be downloaded."
            f"\n{(exc.stdout or '').strip()}\n{(exc.stderr or '').strip()}"
        )
        sys.exit(1)


def download_packages_recursive(package_name, all_versions, version):
    print(f"--> Starting download for [{package_name}] ...")

    if os.path.exists(TEMP_DIR):
        shutil.rmtree(TEMP_DIR)
    os.makedirs(TEMP_DIR, exist_ok=True)

    if all_versions:
        versions = fetch_versions_from_nuget(package_name, include_prerelease=False)
        for ver in versions:
            download_single(package_name, ver)
        print(f"--> All stable versions downloaded. (Count: {len(versions)})")
    else:
        if version is None:
            stable_versions = fetch_versions_from_nuget(package_name, include_prerelease=False)
            version_to_get = stable_versions[-1]
        else:
            version_to_get = version

        download_single(package_name, version_to_get)
        print("--> Download completed.")


def upload_to_proget():
    nupkg_files = glob.glob(f"{TEMP_DIR}/**/*.nupkg", recursive=True)
    print(f"--> Found {len(nupkg_files)} package(s). Uploading to ProGet...")

    if not nupkg_files:
        print("   -> No package found, skipping upload.")
        return

    for file_path in nupkg_files:
        file_name = os.path.basename(file_path)

        if file_name.endswith(".snupkg"):
            continue

        print(f"   -> Uploading: {file_name}")

        cmd = [
            NUGET_EXE_PATH,
            "push",
            file_path,
            API_KEY,
            "-Source",
            TARGET_SOURCE_NAME,
            "-ConfigFile",
            CONFIG_FILE_PATH,
            "-NonInteractive",
            "-SkipDuplicate",
        ]

        try:
            result = subprocess.run(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            )

            if result.returncode == 0:
                print("      [SUCCESS]")
            elif "409" in result.stdout or "already exists" in result.stdout:
                print("      [SKIPPED] Package already exists.")
            else:
                print(f"      [ERROR] Exit Code: {result.returncode}")
                print(f"      Detail: {result.stdout.strip()} {result.stderr.strip()}")
        except Exception as ex:
            print(f"      [EXCEPTION] {ex}")


def cleanup():
    if os.path.exists(TEMP_DIR):
        try:
            shutil.rmtree(TEMP_DIR)
            print("--> Temp folder cleaned.")
        except Exception:
            pass


if __name__ == "__main__":
    # Load API key from .env (simple parser: KEY=VALUE)
    if os.path.exists(ENV_FILE_PATH):
        with open(ENV_FILE_PATH, "r", encoding="utf-8") as envf:
            for line in envf:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key == "API_KEY":
                    API_KEY = val
    else:
        # Also allow environment variable as fallback
        api_env = os.environ.get("API_KEY")
        if api_env:
            API_KEY = api_env.strip()

    ensure_nuget_cli()
    check_prerequisites()
    update_nuget_self()
    source_url = get_source_url()
    ensure_allow_insecure(source_url)
    package_name, all_versions, version = ask_package_and_version()
    try:
        download_packages_recursive(package_name, all_versions, version)
        upload_to_proget()
    finally:
        cleanup()

