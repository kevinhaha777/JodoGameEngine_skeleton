# Repo Layout Convention

A shared, cross-repo convention for where things live. Copy this file into any
repo you want to follow the same layout.

## Layout

```
repo/
├── code/          # all source code lives here
├── doc/           # all .md docs live here (except the two below)
├── build.sh       # Linux build entry point
├── build.bat      # Windows build entry point
├── run.sh         # Linux  run entry point (build if needed, then launch)
├── run.bat        # Windows run entry point (build if needed, then launch)
├── build_linux/   # Linux build output   — generated, git-ignored
├── build_win/     # Windows build output — generated, git-ignored
├── tmp/           # scratch / test data  — contents always git-ignored
├── .gitignore
├── README.md      # repo-root exception: stays at root
└── CLAUDE.md      # repo-root exception: stays at root
```

## Rules

1. **Source → `code/`.** All source (and its subfolders) goes under `code/`.
   Nothing else at the repo root is source.

2. **All docs → `doc/`.** Every `.md` file lives in `doc/`. The *only*
   exceptions are the repo-root `README.md` and `CLAUDE.md`, which stay at the
   root. (This `REPO_LAYOUT.md` belongs in `doc/` too once adopted.)

3. **Build scripts at the root.** `build.sh` (Linux) and `build.bat` (Windows)
   are the *only* way to build. They must be runnable from anywhere:
   `./build.sh` and `build.bat` with no prior setup.

4. **Run scripts at the root.** `run.sh` (Linux) and `run.bat` (Windows) build
   if needed, then launch the app. Running is one command: `./run.sh` /
   `run.bat`. They delegate to the build script rather than duplicating build
   logic.

5. **Each build script targets its own platform dir — not the default `build/`.**
   Point the generator explicitly at the right folder so nothing lands in a
   generic `build/`:
   - `build.sh`  → `build_linux/`  (e.g. `cmake -B build_linux …`)
   - `build.bat` → `build_win/`    (e.g. `cmake -B build_win …`)

   Keep platforms in separate dirs so a Linux and a Windows build never clobber
   each other. Both are throwaway: deleting them and re-running the build script
   must fully reproduce the output. (Extra variants extend the family, e.g. a
   Qt5 Windows build → `build_win_qt5/`.)

6. **`tmp/` is scratch.** Temp files, local test data, anything disposable.
   Its *contents* are always ignored; the folder itself is kept via
   `tmp/.gitkeep` so the path always exists after a fresh clone.

7. **Build scripts create their own output dir.** A build script must `mkdir`
   its output dir if missing — never assume it exists.

## .gitignore

```gitignore
# Build output
/build_linux/
/build_win/
build*/
*.o
*.obj

# Local scratch / test data (keep the folder, ignore its contents)
/tmp/*
!/tmp/.gitkeep

# IDE / editor
.vs/
.vscode/
.idea/
*.user

# OS junk
.DS_Store
Thumbs.db
```

## Why

- **Predictable.** Any repo following this looks the same: source in `code/`,
  docs in `doc/`, build with `build.sh` / `build.bat`, run with `run.sh` /
  `run.bat`, ignore `build_*` and `tmp`.
- **Tidy root.** The root holds only the entry-point scripts and the two docs a
  newcomer reads first (`README.md`, `CLAUDE.md`); everything else is filed away.
- **Clean clone.** A fresh clone has no build artifacts and no stale scratch —
  only `code/`, the two build scripts, and an empty `tmp/`.
- **No cross-contamination.** Separate `build_linux/` and `build_win/` mean you
  can build both platforms from one working tree without conflicts.
