# MatterWeave desktop workspace

Open a JSON run file, inspect its stages, run it locally, and watch temperature,
pressure, total energy and potential energy. Each run gets a new directory with
CSV measurements and a diagnostic log. NumPy runs also save periodic and final
checkpoints. Open a checkpoint to continue it. Stopping waits for a completed
step and saves the final NumPy checkpoint.

The GUI uses Python's Tk interface and canvas plots. It does not require a web
server, an account, a plotting library, MPI, LAMMPS or a GPU. Simulations run in a
separate process to keep the window responsive. The plot stores only the most
recent 1,200 measurements; `energies.csv` retains every reported row.

## Install from the two source checkouts

Use Python 3.10 or newer and MatterWeave 0.2.0 or newer in a virtual environment. With `matterweave` and
`matterweave-gui` checked out beside each other:

```sh
python -m pip install ../matterweave .
matterweave-gui
```

The core/reference engine works without NumPy. For checkpoints, NVT/NPT,
protocols and the faster array backend, opt in:

```sh
python -m pip install '../matterweave[arrays]' .
```

Tk is included in many Python distributions. On Debian/Ubuntu, install
`python3-tk` for your Python version through the system package manager. On
other systems, use a Python distribution that includes Tk. The GUI explains
how to proceed if Tk is missing. Users of the engine CLI do not need Tk.

No package is installed or downloaded automatically at runtime. The GUI and
its requirements are separate from the engine package. See the engine's
`docs/installation.md` for optional features and offline wheel preparation.

## Use

1. Open a JSON file, such as the engine's `examples/liquid-protocol.json`.
2. Validate the input. Leave steps blank to complete the configured run, or
   enter a smaller number to stop partway through a protocol.
3. Choose an output parent folder and run. A timestamped subdirectory keeps
   previous results intact.
4. Use **Stop after current step** to stop cooperatively. With NumPy, open the
   resulting `checkpoint.npz` in Checkpoint mode to continue. Protocol restarts
   default to their remaining number of steps; ordinary restarts default to 100.

Open boundaries use the reference backend. Pressure needs a periodic box.
The source file defines all interactions and numerical parameters; the GUI
uses the engine's existing validation and does not evaluate arbitrary code.

## Development checks

```sh
python -m unittest discover -s tests -v
```

The session tests require only the core engine. Array tests require the arrays
extra. A display smoke test uses Tk and a desktop display; on headless Linux, run it
with `xvfb-run -a python -m unittest discover -s tests -p test_desktop.py -v`.
Xvfb is a testing tool and is not a user dependency.
