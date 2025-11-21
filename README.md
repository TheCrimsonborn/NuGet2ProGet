# NuGet2ProGet

Automation script to download NuGet packages (single, latest stable, or all stable versions) and push them to a ProGet feed using `nuget.exe`.

## Requirements
- Python 3.10+ (tested with 3.13)
- `nuget.exe` in the repo root (ignored by git; download locally)
- `nuget.config` pointing at your feeds; the ProGet source key must match `TARGET_SOURCE_NAME` in `app.py` (default: `MyProGet`). The source may be HTTP; the script sets `allowInsecureConnections=true` in the config before running.

## Setup
1) Create a `.env` file next to `app.py`:
   ```
   API_KEY=your_proget_api_key_here
   ```
   (The key is read from `.env` or the `API_KEY` environment variable.)

2) Download `nuget.exe` to the repo root. You can:
   - Let the script auto-download it when missing, or
   - Manually download the latest recommended CLI from https://dist.nuget.org/win-x86-commandline/latest/nuget.exe
   - To update an existing CLI: `nuget.exe update -self`
   (Older/deprecated links: `https://nuget.org/nuget.exe` provides 2.8.6; NuGet 3.3+ is recommended. 5.0+ requires .NET Framework 4.7.2+, and 4.1.0+ is required to publish to nuget.org.)

3) Verify `nuget.config` has your sources, e.g.:
   ```xml
   <packageSources>
     <add key="nuget.org" value="https://api.nuget.org/v3/index.json" />
     <add key="MyProGet" value="http://your-proget-server/nuget/public-nuget/" />
   </packageSources>
   ```

## Usage
In the repo root:
```
python app.py
```
The script will prompt:
- Package name (default: `System.Text.Json`)
- Download all versions? (Y/N)
  - Y: downloads and pushes all stable versions
  - N: optional specific version; if left empty, downloads latest stable
  - To push a prerelease, enter the exact version string (e.g., `10.0.0-rc.2.25502.107`)

## What it does
1) Reads API key from `.env` / environment.
2) Ensures `nuget.exe` exists (auto-download prompt) and self-updates (`nuget.exe update -self`).
3) Ensures `allowInsecureConnections=true` for the configured source.
4) Downloads requested package(s) into `temp_packages/`.
5) Pushes `.nupkg` files to the configured ProGet source with `-SkipDuplicate`.
6) Cleans up `temp_packages/`.

## Notes
- `.env` is ignored by `.gitignore` so keys are not committed.
- HTTP feeds are supported via `allowInsecureConnections`; prefer HTTPS in production.
- Pre-release packages are never auto-fetched; they are only pushed when you specify an exact prerelease version.
