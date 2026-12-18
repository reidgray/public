/*
 * GlidePhase | Source Code
 * https://www.glidephase.com/
 *
 * File:        tail.c
 * Author:      Reid Gray
 * Created:     18 March 2000
 * Description: A file-tail utility implemented in C using a bounded,
 *              doubly linked FIFO queue.
 *
 * Usage: tail [input-file] [lines] [output-file] [-r]
 * Defaults: data.txt, 10 lines, output.txt, forward order.
 *
 * Retains the last N parsed records and writes them in forward or
 * reverse order, followed by a summary. See README.md for differences
 * from the Unix tail command and implementation limitations.
 */

#include <stdio.h>
#include <string.h>
#include <stdlib.h>

/* Default number of records to retain. */
#define DEFAULT_LINESTOSHOW 10

/* Boolean values. */
#define TRUE  1
#define FALSE 0

/* Capacity of each record buffer, including the terminating null byte. */
#define MAXSTRSIZE 256

struct listItem {
    char line[MAXSTRSIZE];
    struct listItem *nextPtr;
    struct listItem *previousPtr;
};

typedef struct listItem LISTITEM;
typedef LISTITEM *LISTITEMPTR;

/*
 * Track the number of queue elements without traversing the list.
 * The original author credited Session's book, "Reusable Data Structures",
 * for the idea of maintaining the count in a static variable.
 */
static int queued_elements = 0;

/* Function declarations. */
char *getFileName(char *, char *);
int getDisplayLimit(char *);
int getReverseLinesValue(char *);
char *readOneLine(FILE *, char *);
struct listItem *createLink(void);
void queueInit(char *, LISTITEMPTR *, LISTITEMPTR *);
void enqueueItem(char *, LISTITEMPTR *, LISTITEMPTR *);
void rmQueueItem(LISTITEMPTR *);
void printListElementsToFile(LISTITEMPTR, LISTITEMPTR, int, char *);

/*
 * Read command-line arguments and scan the input file, retaining only
 * the requested number of records. Write the resulting queue to a file.
 *
 * Arguments: input filename, line count, output filename, reverse flag.
 * The legacy entry-point declaration is retained from the original.
 */
void main(argc, argv)
int argc;
char *argv[];
{
    /* Defaults. */
    char *input_filename = "data.txt";
    char *output_filename = "output.txt";
    int display_limit = DEFAULT_LINESTOSHOW;
    int reverse_lines = FALSE;

    /* Optional positional arguments. */
    char *temp_inputfile = NULL;
    char *temp_display_limit = NULL;
    char *temp_outputfile = NULL;
    char *temp_reverse_lines = NULL;

    FILE *input_fPtr = NULL;
    char *parsed_line = NULL;

    /* Initially empty queue. */
    LISTITEMPTR head_Ptr = NULL;
    LISTITEMPTR tail_Ptr = NULL;

    /* Reusable input record buffer. */
    char array_handle[MAXSTRSIZE] = {0};

    if (argc >= 2)
        temp_inputfile = argv[1];
    if (argc >= 3)
        temp_display_limit = argv[2];
    if (argc >= 4)
        temp_outputfile = argv[3];
    if (argc >= 5)
        temp_reverse_lines = argv[4];

    input_filename = getFileName(temp_inputfile, input_filename);
    display_limit = getDisplayLimit(temp_display_limit);
    output_filename = getFileName(temp_outputfile, output_filename);
    reverse_lines = getReverseLinesValue(temp_reverse_lines);

    if ((input_fPtr = fopen(input_filename, "r")) == NULL) {
        printf("Can't open input file \"%s\".\n", input_filename);
        printf("Exiting program...\n\n");
        exit(-1);
    }

    /* Append each record; discard the oldest when the queue is full. */
    parsed_line = readOneLine(input_fPtr, array_handle);

    while (parsed_line != NULL) {
        if (queued_elements == display_limit) {
            enqueueItem(parsed_line, &head_Ptr, &tail_Ptr);
            rmQueueItem(&head_Ptr);
        } else {
            enqueueItem(parsed_line, &head_Ptr, &tail_Ptr);
        }

        parsed_line = readOneLine(input_fPtr, array_handle);
    }

    fclose(input_fPtr);

    printListElementsToFile(head_Ptr,
                            tail_Ptr,
                            reverse_lines,
                            output_filename);
}

/* Return the supplied filename, or the default if none was supplied. */
char *getFileName(char *filename, char *default_filename)
{
    if (filename != NULL)
        return filename;
    else
        return default_filename;
}

/*
 * Convert the requested record count to an integer.
 * Use the default for a missing argument or a nonpositive result.
 */
int getDisplayLimit(char *display_limit)
{
    int value = 0;

    if (display_limit == NULL)
        return DEFAULT_LINESTOSHOW;

    value = atoi(display_limit);

    if (value <= 0) {
        printf("Null or negative value is not allowed for display limit.\n");
        printf("Switching to default value: %d \n", DEFAULT_LINESTOSHOW);
        return DEFAULT_LINESTOSHOW;
    }

    return value;
}

/* Enable reverse traversal only when the fourth argument is "-r". */
int getReverseLinesValue(char *reverse)
{
    if ((reverse != NULL) && (strcmp(reverse, "-r") == 0))
        return TRUE;
    else
        return FALSE;
}

/*
 * Read a newline-delimited record into the supplied fixed-size buffer.
 * Return NULL when EOF is encountered before reading any characters.
 * Return a partial final record when the file ends without a newline.
 *
 * The original fixed-buffer behavior is retained: long lines may be
 * split into records, with a prefetched character discarded at the limit.
 */
char *readOneLine(FILE *input_fPtr, char text_line[])
{
    int ch_code = 0;
    int i;

    text_line[0] = '\0';
    ch_code = getc(input_fPtr);

    for (i = 0; i < (MAXSTRSIZE - 1); i++) {
        if (ch_code == EOF) {
            if (i == 0) {
                return NULL;
            } else if (i != 0) {
                text_line[i] = '\0';
                return text_line;
            }
        } else if (ch_code == '\n') {
            text_line[i] = '\0';
            return text_line;
        } else
            text_line[i] = (char)ch_code;

        ch_code = getc(input_fPtr);
    }

    return text_line;
}

/* Allocate storage for one queue node. */
struct listItem *createLink(void)
{
    return ((struct listItem *)malloc(sizeof(struct listItem)));
}

/* Initialize both ends of an empty queue with the first record. */
void queueInit(char some_string[],
               LISTITEMPTR *hPtr,
               LISTITEMPTR *tailPtr)
{
    LISTITEMPTR newPtr;
    struct listItem *createLink(void);

    *hPtr = *tailPtr = newPtr = createLink();
    newPtr->previousPtr = newPtr->nextPtr = NULL;
    strcpy(newPtr->line, some_string);
    queued_elements = 1;
}

/* Append a record to the tail, initializing the queue if necessary. */
void enqueueItem(char some_word[], LISTITEMPTR *hPtr, LISTITEMPTR *tailPtr)
{
    LISTITEMPTR newPtr;
    struct listItem *createLink(void);

    if (queued_elements == 0) {
        queueInit(some_word, hPtr, tailPtr);
        return;
    }

    newPtr = createLink();

    if (newPtr != NULL) {
        strcpy(newPtr->line, some_word);
        queued_elements++;

        newPtr->nextPtr = NULL;
        (*tailPtr)->nextPtr = newPtr;
        newPtr->previousPtr = *tailPtr;
        *tailPtr = newPtr;
    } else {
        printf("Unable to allocate memory.  Exiting program.\n");
        exit(-1);
    }
}

/*
 * Remove the oldest queue node, assuming a successor exists.
 * Release its allocation and decrement the retained-record count.
 */
void rmQueueItem(LISTITEMPTR *hPtr)
{
    LISTITEMPTR tempPtr;

    tempPtr = *hPtr;
    *hPtr = (*hPtr)->nextPtr;
    (*hPtr)->previousPtr = NULL;

    free(tempPtr);
    queued_elements--;
}

/*
 * Traverse the queue from either end and write the retained records
 * to the output file, followed by the count and completion message.
 */
void printListElementsToFile(LISTITEMPTR head_Ptr,
                             LISTITEMPTR tail_Ptr,
                             int reverse_lines,
                             char output_filename[])
{
    FILE *output_fPtr;
    int string_count;

    string_count = 0;

    if (head_Ptr == NULL) {
        printf("printListElementsToFile: Nothing to print.\n");
        exit(1);
    }

    if ((output_fPtr = fopen(output_filename, "w")) == NULL) {
        printf("Can't open output file\n");
        exit(1);
    }

    if (!reverse_lines) {
        while (head_Ptr != NULL) {
            fprintf(output_fPtr, "%s\n", head_Ptr->line);
            string_count++;
            head_Ptr = head_Ptr->nextPtr;
        }
    } else {
        while (tail_Ptr != NULL) {
            fprintf(output_fPtr, "%s\n", tail_Ptr->line);
            string_count++;
            tail_Ptr = tail_Ptr->previousPtr;
        }
    }

    fprintf(output_fPtr, "\nTotal lines \t= %10d\n", string_count);
    fprintf(output_fPtr, "\n----------------Program Done--------------\n\n");

    fclose(output_fPtr);
}
