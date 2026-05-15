# Ollama Image Generator

A tiny local web app that uses [Ollama](https://ollama.com)'s `x/z-image-turbo`
model to generate images from text prompts. Kid-friendly UI with a gallery of
past creations.

Everything runs on your own machine. Nothing is uploaded.

## Requirements

- **macOS** — Ollama's image generation is currently macOS-only
- **[Ollama](https://ollama.com/download)** 0.24 or later
- **Python 3.9+** — already installed on recent macOS

No Python packages to install: the server uses only the standard library.

The `x/z-image-turbo` model is ~12 GB on disk (FP8) and needs roughly the same
amount of free memory available to run.

## Setup

1. **Install Ollama** from https://ollama.com/download
2. **Pull the image model** (one-time, ~12 GB download):

   ```sh
   ollama pull x/z-image-turbo
   ```

3. **Clone this repo:**

   ```sh
   git clone https://github.com/lamb-russell/ai-image-maker-gallery.git
   cd ollama-image-gen
   ```

## Run

```sh
python3 app.py
```

Open <http://127.0.0.1:8000> in your browser. Press `Ctrl-C` in the terminal to stop.

## How it works

1. Type a description, or tap one of the example chips
2. Click **Make my picture**
3. Wait ~30–60 seconds while the model generates (first run after the model
   unloads is slowest; subsequent runs are faster while it stays warm)
4. New images appear in the gallery; click any image to view it large
5. Press `Esc` (or click outside the image) to close the viewer

Generated PNGs and a small `metadata.json` are stored in `gallery/`. The server
only listens on `127.0.0.1`, so it isn't reachable from other devices on your
network.

## Configuration

Edit the constants near the top of [`app.py`](app.py):

| Constant          | Default            | Purpose                              |
| ----------------- | ------------------ | ------------------------------------ |
| `MODEL`           | `x/z-image-turbo`  | Ollama model tag                     |
| `HOST`            | `127.0.0.1`        | Bind address (keep local-only)       |
| `PORT`            | `8000`             | HTTP port                            |
| `GEN_TIMEOUT_SEC` | `600`              | Hard cap per generation, in seconds  |

To swap in a different image model (when more become available), change `MODEL`
to the appropriate Ollama tag.

## Project layout

```
app.py          Stdlib HTTP server; runs ollama as a subprocess per request
index.html      Single-page UI (HTML + CSS + vanilla JS, no build step)
gallery/        Generated PNGs and metadata.json (created on first run)
```

## Notes

- There is **no content filter** on prompts. The model will draw what it's
  asked. Supervise small children if you're concerned, or add a simple banned-
  word list at the top of `do_POST` in `app.py`.
- The first run after a reboot reloads the model into memory and may take an
  extra ~10–20 seconds.
- Images are auto-named from the prompt by Ollama itself; the app just
  discovers the new PNG that appeared in `gallery/` after each run.

## License

MIT — see [LICENSE](LICENSE).
