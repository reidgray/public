# GlidePhase | MATLAB Toolchain Utilities

**File-system and project-discovery utilities for MATLAB-based workflows**

Developed in support of a toolchain that used MATLAB®, this collection contains utility functions for copying files and directories and identifying MATLAB-related project files. The implementations share the names and general purpose of their MathWorks counterparts, but their interfaces and behavior reflect the requirements of the original toolchain, including Star-P-specific file discovery.

## Utilities

| Source | Purpose |
| --- | --- |
| [`copyfile.m`](copyfile.m) | Copy files and directory trees using explicit file I/O and recursive directory traversal. |
| [`what.m`](what.m) | Inspect a directory for recognized MATLAB-related file types; display the results or return a structure for programmatic use. |

Each source file includes usage information and implementation comments.

## Differences from MATLAB

### `copyfile`

```matlab
copyfile(source, destination)
[status, std_out_msg, std_out_id] = copyfile(source, destination, 'f')
```

| Behavior | GlidePhase utility | MATLAB `copyfile` |
| --- | --- | --- |
| Arguments | Requires a source and destination; accepts an optional third argument, `'f'`. | Also supports a source-only call, using the current folder as the destination. |
| Directory copies | Intended to nest the source directory under an existing destination directory; if the destination does not exist, creates it and copies the source contents into it. | Copies the source directory's contents into the destination directory. |
| Force option | Attempts to enable user write permission on an existing destination file. Permissions are not restored, and forcing a copy to a new file can raise an error. An existing file cannot be replaced with a directory by the current implementation. | Can copy to a non-writable destination without changing its read/write attribute. |
| Return values and diagnostics | Sets status to `1` on normal completion; raises errors directly. The message is initialized to an empty character vector and the identifier to `'not used'`. | Provides a success/failure status and, optionally, diagnostic text and an identifier. |
| File handling | Uses `fopen`, `fread` and `fwrite` to copy file contents in memory. Does not explicitly preserve source timestamps or expose wildcard, remote-copy or symbolic-link options. | Supports wildcard sources, documented remote locations, timestamp preservation and configurable symbolic-link handling in recent releases. |

### `what`

```matlab
what
what('project')
info = what('project');
```

| Behavior | GlidePhase utility | MATLAB `what` |
| --- | --- | --- |
| File discovery | Uses `dir` and `exist` to classify files, populating the `m`, `mex` and `mdl` fields according to the runtime's file-type detection. | Recognizes a broader range of MATLAB and Simulink® file types and class and namespace folders. |
| Result structure | Returns a single structure containing `path`, `m`, `mat`, `mex`, `mdl`, `p`, `classes` and `packages`. The `mat`, `p`, `classes` and `packages` fields are initialized but not populated by the current implementation. | Returns a structure array that can represent multiple matching folders, with additional fields for formats such as `.mlx`, `.mlapp`, `.slx` and `.sfx`. |
| Folder resolution | Defaults to the working directory and resolves an explicitly supplied location using file attributes where needed. Does not explicitly enumerate multiple matching folders or implement class/namespace shorthand. | Can resolve named folders, including class and namespace folders specified without their `@` or `+` prefixes. |
| Output | Prints nonempty file categories when called without an output argument; otherwise returns the structure. | Displays file and folder information or returns it as a structure array. |

## Compatibility and integration

These utilities are toolchain-specific implementations, not drop-in replacements for the corresponding MATLAB functions. Because their names overlap with MATLAB standard functions, check function resolution before adding the directory to a MATLAB search path:

```matlab
which copyfile -all
which what -all
```

Review and test the utilities in the intended runtime before integrating them. In particular, validate directory-copy behavior for existing destinations, nested paths, empty folders and file/directory name collisions, and exercise permission and error handling on disposable files.

## References

- MathWorks: [`copyfile` function reference](https://www.mathworks.com/help/matlab/ref/copyfile.html)
- MathWorks: [`what` function reference](https://www.mathworks.com/help/matlab/ref/what.html)

---

**[GlidePhase](https://www.glidephase.com/)** | Engineering utilities and toolchain development

MATLAB and Simulink are registered trademarks of The MathWorks, Inc.
