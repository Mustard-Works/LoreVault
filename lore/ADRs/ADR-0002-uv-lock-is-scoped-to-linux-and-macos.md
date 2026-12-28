uv.lock resolves for Linux and macOS only ([tool.uv] environments).

Why: a universal lock lists Windows-only packages (colorama via pytest) that a Linux .venv never installs, so hyper_scans.py licences reports them "not installed here" and exits 3. The project supports Linux and macOS only, so the lock matches the platform rule and the licence scan can exit 0.
