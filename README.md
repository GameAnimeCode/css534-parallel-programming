# CSS 534: Parallel Programming in Grid and Cloud

Assignments and projects for CSS 534 Parallel Programming in Grid and Cloud at the University of Washington Bothell (UWB).

Each assignment is a folder with C++ or Java code and a writeup. Writeups are Markdown (Quarto) files that build to PDF. The first-page block, running header, and footer follow the course formatting, and the build script fills in personal details so they stay out of the repository.

## Assignments

<!-- assignments:start -->
- [a1-tsp-openmp](assignments/a1-tsp-openmp)
- [a2-wave2d-mpi](assignments/a2-wave2d-mpi)
- [a3-invertedindex-hadoop-mpi](assignments/a3-invertedindex-hadoop-mpi)
- [a4-shortestpath-spark-pregel](assignments/a4-shortestpath-spark-pregel)
<!-- assignments:end -->

## Layout

```
.
├── assignments/          # one folder per assignment (created by script)
│   └── a1-example/
│       ├── src/          # code (main.cpp and Makefile, or Main.java)
│       ├── writeup.qmd   # report source
│       └── preamble.tex  # page layout (copied from the template)
├── templates/
│   ├── code/
│   │   ├── cpp/          # main.cpp and Makefile
│   │   └── java/         # Main.java
│   └── writeup/          # writeup.qmd and preamble.tex
├── scripts/
│   ├── new-assignment.sh     # create an assignment from the templates
│   └── build-writeup.sh      # render writeups to PDF
└── .devcontainer/        # development container
```

## Setup

### 1. Open the dev container

Open the repository in VS Code and choose **Reopen in Container**. The image includes g++, make, gdb, MPICH2 1.2.1p1, Python 3 (for tooling), a JDK (Java 25, the current LTS), Quarto, and TinyTeX (the LaTeX engine Quarto uses for PDF output).

MPICH2 1.2.1p1 is the MPI the course's cssmpi machines compile and run with, installed at the same prefix, `/usr/apps/mpich121-x86_64`, by `.devcontainer/install-mpich121.sh`. The one difference is the launcher: cssmpi starts an mpd ring with `CSSmpdboot`, which needs Python 2, while this image uses MPICH's hydra. `mpic++`, `mpirun -np N`, and the headers and libraries are the same, so code that builds and runs here builds and runs there.

The container requests an NVIDIA GPU (`--device nvidia.com/gpu=all` in `.devcontainer/devcontainer.json`). If your machine has no GPU configured for containers, remove that line.

To work outside the container, install the toolchains above and [Quarto](https://quarto.org), then run `quarto install tinytex`.

### 2. Add your personal details

Create `.local/student.env` (the `.local/` folder is gitignored, so this file is never committed):

```bash
STUDENT_NAME="First Last"
STUDENT_LAST="Last"
STUDENT_ID="000000000"
STUDENT_EMAIL="netid@uw.edu"
```

The build script reads this file and injects the values into the PDF header. If the file is missing, the build still works and uses placeholder values.

## Working on an assignment

### Create it

```bash
scripts/new-assignment.sh a1-multithreading        # C++ (default)
scripts/new-assignment.sh a1-multithreading java   # Java
```

This creates `assignments/a1-multithreading/` with `writeup.qmd`, `preamble.tex`, and starter code in `src/`, and refreshes the [Assignments](#assignments) list above from the folders in `assignments/`. The script refuses to overwrite an existing folder.

### Write the code

For C++, build and run from the `src/` folder:

```bash
make
../out/main
mpirun -np 4 ../out/main   # MPI programs; build with CXX=mpicxx make
```

`make` writes the binary to `out/` in the assignment folder, next to `src/`. That folder is gitignored, and `make clean` removes it.

For Java:

```bash
javac -d out src/Main.java
java -cp out Main
```

### Write the report

Open `writeup.qmd` and fill in the macros in the block at the top:

| Macro | Meaning |
|---|---|
| `\courseName` | Course line, top right of page 1 (prefilled) |
| `\dueDate` | Date, second line on the right of page 1 |
| `\asgTitle` | Running header from page 2 onward, for example `Assignment 1: Multithreading` |
| `\codeRepo` | Link shown in the footer on every page (prefilled) |

`\courseName` and `\codeRepo` come prefilled, so usually only `\dueDate` and `\asgTitle` need editing. Name, last name, ID, and email are not in this file. They come from `.local/student.env` at build time.

Write the report below the title block in regular Markdown. `preamble.tex` controls the page layout and rarely needs changes.

### Build the PDF

```bash
scripts/build-writeup.sh a1-multithreading   # one assignment
scripts/build-writeup.sh                     # every assignment
```

The PDF is written next to the source as `assignments/<name>/writeup.pdf`.

Built files (`*.pdf`, `writeup.tex`, `*_files/`, `.quarto/`) are gitignored, so the repository holds sources only. The page layout is:

- **Page 1:** name and course on the first line, ID, email, and date on the second. No running header.
- **Page 2 onward:** last name on the left and the assignment title on the right.
- **Every page:** code repository link on the left and "Page X of Y" on the right.
