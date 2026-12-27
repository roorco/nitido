# Nitido

[Italiano](README.it.md)

Merges shots focused at different distances into one sharp photo (focus stacking).
*Nitido* is Italian for "sharp".

## Installation

Linux, with Python 3.12 or later and PySide6 (on Arch: `sudo pacman -S pyside6 python-numpy`).
`exiftool` is optional: it copies the camera data into the result.

    git clone https://github.com/roorco/nitido.git && cd nitido && ./installa.sh

Don't move the folder after installing, or run `./installa.sh` again.

## Use

From the applications menu, or `nitido` in a terminal.

1. Drop the shots of one stack, or their folder. If the folder holds several stacks, each in
   its own subfolder, you can open one or process them all in a row.
2. Choose the method and press **Stack**. The photo builds up live. "Focus map" shows one
   colour per shot: hover to read which one. "Selected shot" highlights its areas in focus.
3. If needed, **Retouch**: pick the shot to copy from on the left, and paint.
   Space shows that shot, Ctrl+wheel resizes the brush, Ctrl+Z undoes.
4. **Save**: 16-bit TIFF, JPEG or PNG, with the camera data of the original.

Your originals are never modified. Choose the language at the top right: English or Italian.

## Which method?

| | Pyramid | Depth map |
|---|---|---|
| **How it works** | Splits the photos into layers, from fine detail to large shapes, and takes the most detailed shot for each layer | Finds the shot in focus at every point and copies its pixels |
| **Good for** | Hairs, gills, twigs, overlapping edges | Smooth surfaces, gradients, faithful colours |
| **Limits** | Can increase grain and contrast | Goes wrong more easily where one object covers another; slower |

If in doubt, **Pyramid**.

## From the terminal

    nitido FOLDER -o photo.tif
    nitido 1 2 3 4 --folders Results --format jpg    # one stack per folder
    nitido --language en --help

## Development

- `./installa.sh` rebuilds the environment: needed after a Python version change.
- `.venv/bin/python -m unittest discover prove` runs the tests.
- `nitido/motore.py`: alignment and merging. `finestra.py`, `serie.py`, `tela.py`: interface.
  `immagini.py`: reading and writing. `lingua.py`: translations.

The code and its comments are in Italian.

## License

[GPL-3.0](LICENSE)
