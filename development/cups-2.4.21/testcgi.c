/*
 * CGI multipart/session regression test for the ha-cups development build.
 *
 * Based on the upstream testcgi.c multipart-upload test.
 * Copyright © 2020-2024 by OpenPrinting.
 * Copyright © 2007-2014 by Apple Inc.
 * Copyright © 1997-2005 by Easy Software Products.
 *
 * Licensed under Apache License v2.0. See the file "LICENSE" for more
 * information.
 *
 * This replaces a test program only. Production CGI/session code is unchanged.
 * Each case runs in a separate process so CGI's static cookie/form state cannot
 * make a rejected request appear to pass.
 */

#include "cgi.h"
#include <errno.h>
#include <string.h>
#include <sys/wait.h>

#define TEST_BOUNDARY "---------------------------1977426492562745908748943111"
#define TEST_SID "0123456789abcdef0123456789abcdef"
#define WRONG_SID "fedcba9876543210fedcba9876543210"

typedef struct
{
  const char *name;
  const char *form_sid;
  const char *cookie_sid;
  int accepted;
} test_case_t;

static int
run_case(const test_case_t *test)
{
  FILE *source = fopen("multipart.dat", "rb");
  FILE *body = tmpfile();
  char buffer[8192], length[32], cookie[96], magic[5];
  size_t count;
  long body_size;
  int accepted;
  const cgi_file_t *file;
  char *max_file_size;

  if (!source || !body)
  {
    perror("CGI test input");
    return (1);
  }

  /* Keep the upstream binary PDF-upload fixture, adding only the SID field. */
  if (test->form_sid)
    fprintf(body, "--" TEST_BOUNDARY "\r\n"
                  "Content-Disposition: form-data; name=\"org.cups.sid\"\r\n"
                  "\r\n%s\r\n", test->form_sid);

  while ((count = fread(buffer, 1, sizeof(buffer), source)) > 0)
    if (fwrite(buffer, 1, count, body) != count)
    {
      perror("CGI test input write");
      return (1);
    }

  if (ferror(source) || fflush(body) || (body_size = ftell(body)) < 0)
  {
    perror("CGI test input copy");
    return (1);
  }
  fclose(source);
  rewind(body);
  if (dup2(fileno(body), STDIN_FILENO) < 0)
  {
    perror("CGI test stdin");
    return (1);
  }
  fclose(body);
  clearerr(stdin);

  snprintf(length, sizeof(length), "%ld", body_size);
  if (setenv("CONTENT_TYPE", "multipart/form-data; boundary=" TEST_BOUNDARY, 1)
      || setenv("CONTENT_LENGTH", length, 1)
      || setenv("REQUEST_METHOD", "POST", 1))
    return (1);

  if (test->cookie_sid)
  {
    snprintf(cookie, sizeof(cookie), "org.cups.sid=%s", test->cookie_sid);
    if (setenv("HTTP_COOKIE", cookie, 1))
      return (1);
  }
  else if (unsetenv("HTTP_COOKIE"))
    return (1);

  accepted = cgiInitialize();
  file = cgiGetFile();
  max_file_size = cgiGetVariable("MAX_FILE_SIZE");

  if (!!accepted != test->accepted)
  {
    fprintf(stderr, "%s: expected acceptance=%d, got %d\n",
            test->name, test->accepted, accepted);
    free(max_file_size);
    return (1);
  }

  if (!test->accepted)
  {
    /* Rejected requests must clear both uploaded files and parsed form data. */
    if (file || max_file_size)
    {
      fprintf(stderr, "%s: rejected request retained form/file data\n", test->name);
      free(max_file_size);
      return (1);
    }
    return (0);
  }

  if (!file || strcmp(file->name, "filenamefield")
      || strcmp(file->filename, "overview.pdf")
      || strcmp(file->mimetype, "application/pdf")
      || !max_file_size || strcmp(max_file_size, "10485760"))
  {
    fprintf(stderr, "%s: upload metadata or form value differs\n", test->name);
    free(max_file_size);
    return (1);
  }
  free(max_file_size);

  if ((source = fopen(file->tempfile, "rb")) == NULL)
    return (1);
  count = fread(magic, 1, sizeof(magic), source);
  fclose(source);
  if (count != sizeof(magic) || memcmp(magic, "%PDF-", sizeof(magic)))
  {
    fprintf(stderr, "%s: uploaded PDF content missing\n", test->name);
    return (1);
  }

  cgiClearVariables();
  return (0);
}

int
main(void)
{
  const test_case_t cases[] =
  {
    { "matching cookie and form SID", TEST_SID, TEST_SID, 1 },
    { "missing form SID", NULL, TEST_SID, 0 },
    { "mismatched form SID", WRONG_SID, TEST_SID, 0 },
    { "missing cookie SID", TEST_SID, NULL, 0 }
  };
  size_t i;
  int failures = 0;

  for (i = 0; i < sizeof(cases) / sizeof(cases[0]); i ++)
  {
    int status;
    pid_t child, waited;

    fflush(NULL);
    if ((child = fork()) < 0)
    {
      perror("CGI test fork");
      return (1);
    }
    if (!child)
      exit(run_case(cases + i));

    do
      waited = waitpid(child, &status, 0);
    while (waited < 0 && errno == EINTR);

    if (waited != child || !WIFEXITED(status) || WEXITSTATUS(status))
    {
      printf("FAIL: CGI %s\n", cases[i].name);
      failures ++;
    }
    else
      printf("PASS: CGI %s\n", cases[i].name);
  }

  return (failures ? 1 : 0);
}
