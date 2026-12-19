# GlidePhase | Keyword Hash Index

**A C demonstration of chained hash-table collision resolution**

This utility, written by Reid Gray, indexes keywords from a text file in a fixed-size hash table. It combines a lightweight string hash, iterative quadratic rehashing and singly linked chains to demonstrate how collisions can be handled when multiple keys map to the same bucket.

## Files

| File | Description |
| --- | --- |
| [`keyword_hash.c`](keyword_hash.c) | Complete C implementation |
| [`keywords.txt`](keywords.txt) | Illustrative input with intentionally colliding keywords |

## Build and run

Compile with GCC:

```sh
gcc -std=gnu90 -Wall -Wextra keyword_hash.c -o keyword_hash
./keyword_hash
```

When prompted for the input filename, enter `keywords.txt`. Then enter a keyword to search for, such as `cat`.

Alternatively, feed both responses through standard input:

```sh
printf 'keywords.txt\ncat\n' | ./keyword_hash
```

The program writes its bucket report to **`output.txt`** in the working directory, overwriting an existing file of that name. It then prints the lookup result to the console.

Input must be plain ASCII text with one nonempty keyword per line, including a final newline. Use keywords of at most 78 characters, whitespace-free filenames and short one-word queries.

## Algorithm

### Primary hash

The table has 67 buckets. For a nonempty ASCII keyword of length L, the initial bucket is:

```text
h = (last_byte + first_byte * (L + 8)) mod 67
```

The function uses the first and last character values and the string length. Similar words with identical first and last characters and lengths may therefore collide.

### Hybrid collision resolution

1. Hash the keyword and insert it directly if the home bucket is empty.
2. If occupied, apply the quadratic recurrence to the **previous bucket index**:

   ```text
   next = (current + current²) mod 67
   ```

3. Insert into the first empty bucket found within 34 rehash steps.
4. If the probe budget is exhausted, prepend the new node to the singly linked chain at the original home bucket.

This is an iterative quadratic rehash, not the conventional quadratic-probing sequence `(h + j²) mod M`, where the starting index remains fixed and the probe counter increases. The recurrence can revisit indices before all buckets have been visited. The bounded search and chaining fallback permit insertion even when a cycle prevents finding an available bucket.

### Example: three colliding keywords

The sample contains three words that all hash to bucket 66:

| Keyword | Home bucket | Final placement |
| --- | ---: | --- |
| `cat` | 66 | 66, original node |
| `cot` | 66 | 0, after quadratic rehashing |
| `cut` | 66 | 66, prepended to the chain after the probe budget is exhausted |

```text
67-bucket table (selected buckets)

[ 0] ──> cot ──> NULL
  ...
[66] ──> cut ──> cat ──> NULL

Probe path: 66 → 0 → 0 → ...
```

The output report includes these two occupied buckets:

```text
At address [0]: cot
At address [66]: cut cat
```

It lists every stored node, grouped by bucket, and reports the total number of stored words and the table size.

### Lookup and duplicate detection

The intended lookup strategy is a home-bucket comparison, sequential chain search and alternate-bucket search. The original implementation correctly searches home chains but does not reliably find rehashed entries: it only attempts the alternate search when the home bucket is empty, and that routine compares string addresses instead of string contents.

For the supplied example, `cat` and `cut` report a match, whereas `cot` reports no match despite appearing in bucket 0. Duplicate detection uses this same lookup, so displaced keywords can be inserted more than once. The reported match indicator is Boolean, not a true occurrence count.

## Data structures and complexity

- Hash array of 67 pointers to singly linked nodes.
- Dynamically allocated keyword strings and nodes.
- A bounded quadratic rehash search followed by constant-time chain insertion.
- Case-sensitive string comparisons using `strcmp`.

For a keyword of length L, primary hashing takes O(L) time because it measures the string length. Insertion after hashing and duplicate checking uses at most 34 probe steps and O(1) pointer operations. A chain lookup of K entries may take O(K × L) time for comparable-length keys. Reporting all stored nodes takes O(M + N + S), including M buckets, N nodes and S bytes of keyword content. Storage is O(M + N + S).

## Implementation notes

The implementation is preserved as a data-structure demonstration rather than a production-ready keyword index. In addition to the lookup limitations above:

- The table does not resize, and the simple hash and recurrence do not guarantee uniform distribution or full-table coverage.
- Input parsing unconditionally removes the last character of each record; missing newlines, blank lines and oversized records are not handled safely.
- Interactive input uses unbounded `scanf` conversions; use only controlled inputs.
- Allocated nodes and strings are not explicitly released, and the input file is not explicitly closed.
- GCC emits warnings for the nonstandard `void main` declaration and unused variables. Successful executions may return an indeterminate process exit status.

**Verification:** Compiled with GCC in GNU90 mode. Smoke tests confirmed direct insertion, rehash placement, chaining fallback, reporting, successful home-chain lookups, the displaced-key lookup limitation and incomplete duplicate detection. The reformatted source preserves the original executable token sequence.

---

**[GlidePhase](https://www.glidephase.com/)** | Engineering utilities and data structures
