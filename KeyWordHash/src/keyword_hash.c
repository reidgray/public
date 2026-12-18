/*
 * GlidePhase | Source Code
 * https://www.glidephase.com/
 *
 * File:        keyword_hash.c
 * Author:      Reid Gray
 * Description: Keyword indexing using a hash table with quadratic
 *              rehashing and singly linked collision chains.
 *
 * Reads one keyword per line, writes a bucket report to output.txt,
 * and accepts an interactive keyword lookup.
 * See README.md for build instructions and implementation limits.
 */

/* Fixed number of hash buckets. */
#define HASHSIZE 67

typedef struct node {
    char *line_text;
    struct node *next_ptr;
} NODE_ENTRY;

typedef NODE_ENTRY *NODE_PTR;
typedef NODE_PTR HASH_TAB[HASHSIZE];

/* Fixed-size input and query buffers. */
#define MAXARRAY 80

/* Function declarations. */
int hashKey(char *);
int hashKeyQuad(int);
int rehashKey(int, HASH_TAB);
int findRehashKey(int, HASH_TAB, char *);
void initHashTable(HASH_TAB);
void addHashEntry(HASH_TAB, NODE_PTR);
void printHashEntries(HASH_TAB);
int findHashEntry(HASH_TAB, char *);
int sequentialSearch(NODE_PTR, char *);
NODE_PTR node_alloc(void);
NODE_PTR makenode(char *);
void processInputFile(char *, HASH_TAB);
char *stringDup(char *);
void printNodeEntry(NODE_PTR);
void queryHashTable(HASH_TAB);
void getInputFile(char *);

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

/* Run the interactive file-indexing and keyword-query demonstration. */
void main(void)
{
    HASH_TAB hash_tab;
    char input_filename[MAXARRAY];

    getInputFile(input_filename);
    initHashTable(hash_tab);
    processInputFile(input_filename, hash_tab);

    printf("\n\n");

    printHashEntries(hash_tab);
    queryHashTable(hash_tab);
}

/*
 * Search the home bucket and its chain. The current implementation
 * only invokes rehash search when the home bucket is empty.
 */
int findHashEntry(HASH_TAB hash_tab, char *key)
{
    int i = 0;
    NODE_PTR target_node_ptr;

    i = hashKey(key);
    target_node_ptr = hash_tab[i];

    if (target_node_ptr != NULL) {
        if (strcmp(target_node_ptr->line_text, key) == 0)
            return 1;

        if (sequentialSearch(target_node_ptr, key) == 1)
            return 1;
        else
            return 0;
    }

    if (target_node_ptr == NULL) {
        if (findRehashKey(i, hash_tab, key) == 1)
            return 1;
        else
            return 0;
    } else
        return 0;
}

/* Walk a bucket chain, comparing strings until a match or the end. */
int sequentialSearch(NODE_PTR current_ptr, char *search_item)
{
    while (current_ptr != NULL) {
        if (strcmp(current_ptr->line_text, search_item) == 0)
            return 1;

        current_ptr = current_ptr->next_ptr;
    }

    return 0;
}

/* Compute the home bucket from the first and last bytes and keyword length. */
int hashKey(char *key)
{
    int i;
    int value = 0;
    char *hold_key = key;

    i = strlen(key);

    if (key != NULL) {
        value = (key[i - 1]) + key[0] * (i + 8);
    }

    return abs(value % HASHSIZE);
}

/* Compute the next index by applying i + i^2 modulo HASHSIZE. */
int hashKeyQuad(int i)
{
    i = (i + (i * i)) % HASHSIZE;

    return i;
}

/* Initialize each bucket to NULL. */
void initHashTable(HASH_TAB hash_tab)
{
    int i;

    for (i = 0; i <= HASHSIZE - 1; i++)
        hash_tab[i] = NULL;
}

/*
 * Read one keyword per line, allocate a node, and insert if lookup
 * reports no match. The original reader assumes a terminating newline.
 */
void processInputFile(char *input_filename, HASH_TAB hash_tab)
{
    char file_buffer[MAXARRAY];
    FILE *fptr;
    NODE_PTR node_ptr;

    if ((fptr = fopen(input_filename, "r")) == NULL) {
        printf("Can't find input file: %s\n", input_filename);
        exit(-1);
    }

    while (fgets(file_buffer, MAXARRAY, fptr) != NULL) {
        file_buffer[strlen(file_buffer) - 1] = '\0';
        node_ptr = makenode(file_buffer);

        if (!findHashEntry(hash_tab, node_ptr->line_text)) {
            addHashEntry(hash_tab, node_ptr);
        } else
            printf("\"%s\" has already been entered into the hash table\n",
                   node_ptr->line_text);
    }
}

/* Insert at the home bucket, try quadratic rehashing, or prepend to its chain. */
void addHashEntry(HASH_TAB hash_tab, NODE_PTR new_node_ptr)
{
    int h = 0;
    int r;
    char *key;
    NODE_PTR target_node_ptr;

    key = new_node_ptr->line_text;
    h = hashKey(key);
    target_node_ptr = hash_tab[h];

    if (target_node_ptr == NULL)
        hash_tab[h] = new_node_ptr;

    if (target_node_ptr != NULL) {
        r = rehashKey(h, hash_tab);

        if (r == -1) {
            target_node_ptr = hash_tab[h];
            new_node_ptr->next_ptr = target_node_ptr;
            hash_tab[h] = new_node_ptr;
        } else
            hash_tab[r] = new_node_ptr;
    }
}

/*
 * Seek an empty bucket with at most (HASHSIZE + 1) / 2 rehash steps.
 * Return -1 if the probe budget is exhausted.
 */
int rehashKey(int h, HASH_TAB hash_tab)
{
    NODE_PTR target_node_ptr;
    int assume_over_flow = 0;

    target_node_ptr = hash_tab[h];

    while (target_node_ptr != NULL) {
        if (assume_over_flow == (HASHSIZE + 1) / 2) {
            return -1;
        }

        h = hashKeyQuad(h);
        assume_over_flow++;
        target_node_ptr = hash_tab[h];
    }

    return h;
}

/*
 * Follow the quadratic recurrence in search of an alternate bucket.
 * The original routine compares pointers rather than string contents.
 */
int findRehashKey(int h, HASH_TAB hash_tab, char *search_item)
{
    NODE_PTR target_node_ptr;
    int assume_all_buckets_searched = 0;
    int match = 0;

    target_node_ptr = hash_tab[h];

    while (assume_all_buckets_searched != (HASHSIZE + 1) / 2) {
        while (target_node_ptr == NULL) {
            h = hashKeyQuad(h);
            assume_all_buckets_searched++;
            target_node_ptr = hash_tab[h];

            if (assume_all_buckets_searched == (HASHSIZE + 1) / 2) {
                return 0;
            }
        }

        if (target_node_ptr->line_text == search_item) {
            return 1;
        }

        h = hashKeyQuad(h);
        assume_all_buckets_searched++;
        target_node_ptr = hash_tab[h];
    }

    return 0;
}

/* Allocate a node and a separately allocated copy of its keyword. */
NODE_PTR makenode(char *w)
{
    NODE_PTR ptr = NULL;

    if ((ptr = node_alloc()) != NULL) {
        ptr->next_ptr = NULL;

        if ((ptr->line_text = stringDup(w)) == NULL) {
            printf("Error: Unable to allocate line text storage\n");
            exit(-1);
        }
    } else {
        printf("Error: Unable to allocate linked node storage\n");
        exit(-1);
    }

    return ptr;
}

/* Allocate a linked-list node. */
NODE_PTR node_alloc(void)
{
    return (NODE_PTR) malloc(sizeof(NODE_ENTRY));
}

/* Allocate and copy a null-terminated string. */
char *stringDup(char *w)
{
    char *p;

    p = (char *)malloc(strlen(w) + 1);

    if (p != NULL)
        strcpy(p, w);

    return p;
}

/* Prompt for the path of the input file. */
void getInputFile(char *input_filename)
{
    printf("Please type the name of the file you want hashed!\n");
    scanf("%s", input_filename);
}

/* Write nonempty buckets and their chains to output.txt, followed by a count. */
void printHashEntries(HASH_TAB hash_tab)
{
    FILE *output_fptr;
    int i = 0;
    int first_while_string_count = 0;
    NODE_PTR head_ptr;

    if ((output_fptr = fopen("output.txt", "w")) == NULL) {
        printf("Can't open output file\n");
        exit(1);
    }

    fprintf(output_fptr, "Table Index\tStored word(s)\n");
    fprintf(output_fptr, "===========\t==============\n");

    for (i = 0; i <= (HASHSIZE - 1); i++) {
        head_ptr = hash_tab[i];

        if (head_ptr != NULL)
            fprintf(output_fptr, "\nAt address [%d]: ", i);

        while (head_ptr != NULL) {
            fprintf(output_fptr, "%s ", head_ptr->line_text);
            first_while_string_count++;
            head_ptr = head_ptr->next_ptr;
        }
    }

    fprintf(output_fptr, "\n<p>Total words \t= %10d\nHASHSIZE\t= %10d",
            first_while_string_count, HASHSIZE);
    fprintf(output_fptr, "\n<p>----------------Program Done--------------\n\n");

    fclose(output_fptr);
}

/* Prompt for one search keyword and print the reported match indicator. */
void queryHashTable(HASH_TAB hash_tab)
{
    char search_item[MAXARRAY];
    int i = 0;

    printf("Enter a search item:\n");
    scanf("%s", search_item);
    printf("\n");

    i = findHashEntry(hash_tab, search_item);

    printf("Found %d occurance(s) of %s.\n\n", i, search_item);
}
