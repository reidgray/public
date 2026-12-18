# GlidePhase | Tail Utility (C)

A standalone command-line utility inspired by the Unix `tail` command. Written by Reid Gray in March 2000, it demonstrates sequential file processing, dynamic memory allocation and a doubly linked FIFO queue to retain and display the final records of a text file.

The original implementation has been preserved and reformatted for readability. This utility is independent of GNU Coreutils and BSD `tail`; it is not a drop-in replacement.

## Source

- [`tail.c`](tail.c) — Complete implementation using the C standard library, with function-level documentation.

## Build

Compile the original C implementation with a compiler supporting legacy C declarations, such as GCC:

```sh
gcc -std=gnu90 -Wall -Wextra tail.c -o tail
```

GCC emits a warning for the historical `void main` declaration. The executable is produced nonetheless. Invoke the local program as `./tail` to distinguish it from the system utility.

## Usage

```text
./tail [input-file] [lines] [output-file] [-r]
```

| Argument | Description | Default |
| --- | --- | --- |
| `input-file` | Local text file to read | `data.txt` |
| `lines` | Positive maximum number of parsed records to retain | `10` |
| `output-file` | Destination file (created or truncated when records exist) | `output.txt` |
| `-r` | Write the retained records from newest to oldest; must occupy the fourth position | Forward order |

Examples:

```sh
./tail
./tail application.log 25 excerpt.txt
./tail application.log 25 reversed.txt -r
```

The output file contains the retained records, each terminated by a newline, followed by the number of records written and a completion message.

> **Note:** Choose an output path different from your input path. An existing destination is overwritten without prompting.

## Comparison with Unix tail

Traditional Unix/POSIX `tail` and its GNU and BSD variants provide similar last-line functionality, but the command-line interface and output contract differ.

| Feature | GlidePhase `tail` | Unix `tail` |
| --- | --- | --- |
| Default record count | 10 | 10 in normal line mode |
| Input | One named file; defaults to `data.txt` | Named file or standard input when no file is supplied |
| Output | A named file (default `output.txt`) with a count and completion footer | Standard output, allowing shell redirection or pipelines; no completion footer |
| Select last N lines | `./tail file.txt 25 out.txt` | `tail -n 25 file.txt > out.txt` |
| Reverse order | Fourth positional argument `-r` reverses the retained records | BSD/macOS supports `-r`; POSIX does not require it, and GNU `tail` uses no reverse flag |
| Zero or invalid count | Nonpositive or nonnumeric counts that convert to zero fall back to 10; numeric prefixes are accepted by `atoi` | `-n 0` selects zero lines; invalid counts are treated as errors |
| Byte selection / starting offset | Not implemented | `-c` for byte selection; signed counts can select a starting position |
| Follow a growing file | Not implemented; exits after reading and writing | `-f` follows appended data |
| Empty input | Prints a diagnostic and exits with status 1 without opening the output | Normally produces empty output and succeeds |
| Text length | Fixed 256-byte buffers; overlong lines may be split and lose a character at each full-buffer boundary | GNU and modern BSD implementations handle long lines without this implementation-specific fixed-record behavior |
| Missing final newline | Adds a newline to the final record | Copies the selected input without adding a newline |
| Multiple files | Not supported | Supported by GNU and BSD variants |

For an approximate reverse-order equivalent on systems with GNU Coreutils:

```sh
tail -n 25 application.log | tac > reversed.txt
```

On BSD/macOS:

```sh
tail -r -n 25 application.log > reversed.txt
```

These equivalents do not add the GlidePhase count and completion footer.

## Implementation

The program scans the file from beginning to end and retains the last N parsed records in a doubly linked queue. Each record is appended at the tail; the oldest record is removed from the head when the retention limit is reached. Forward and reverse output use the corresponding next and previous pointers.

- **Time:** O(B + R), where B is the number of input bytes and R is the number of bytes written.
- **Retained storage:** O(N) fixed-size records, plus one transient node during eviction; the entire file is not stored in memory.
- **Queue operations:** O(1) insertion, eviction and record-count lookup.

Unlike many modern tail implementations, this program always scans the complete input rather than seeking backward from the end of a regular file.

## Implementation notes

This is a historical utility, not a production-hardened replacement for the system command.

- Intended for plain text; embedded null bytes are not preserved by C string operations.
- Records are limited to 255 stored characters. Overlong lines can be split, and a prefetched character can be discarded at each buffer boundary.
- Numeric argument parsing uses `atoi` rather than strict validation.
- The legacy entry point has a nonstandard return type. The initial allocation is not checked, remaining nodes are not explicitly freed before exit, and file read/write failures are not comprehensively checked.
- It does not support streaming from standard input or following file growth.

The reformatted implementation was compiled with GCC 14.2 in GNU90 mode. Smoke tests confirmed default retention, explicit forward and reverse ordering, zero-count fallback, empty input handling, newline insertion for unterminated input, and the overlong-line limitation. The original executable token sequence was preserved.

## References

- [GNU Coreutils: tail](https://www.gnu.org/software/coreutils/manual/html_node/tail-invocation.html)
- [OpenBSD tail(1)](https://man.openbsd.org/tail.1)
- [POSIX tail specification](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/tail.html)

---

**[GlidePhase](https://www.glidephase.com/)** | Engineering utilities and toolchain development
