# MatterWeave desktop tools

This package provides the local simulation session controller used by the
desktop workspace. It validates run-file settings, starts the engine in a
separate process, streams bounded measurement samples, and keeps complete
CSV logs. NumPy sessions also save checkpoints and support cooperative stops
and protocol restarts.

Use Python 3.10 or newer and MatterWeave 0.2.0 or newer. With the engine and
GUI repositories checked out beside each other, install the local sources:

```sh
python -m pip install ../matterweave .
python -m unittest discover -s tests -v
```

The session controller and reference simulations do not require NumPy or Tk.
For array simulations, checkpoints, NVT/NPT and staged protocols, explicitly
install `../matterweave[arrays]`. MPI and LAMMPS are not required. No package
is downloaded or installed automatically at runtime.
