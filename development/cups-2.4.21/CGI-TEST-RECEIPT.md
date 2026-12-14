# CUPS 2.4.21 CGI test repair

## Finding

The original `FAIL (init)` is reproducible and is caused by an obsolete test
request. It is not evidence that the paper-size or scheduler paths failed.

In upstream `cgi-bin/testcgi.c`, lines 30–34 open `multipart.dat` and configure a
POST. Neither the test nor its fixture supplies `org.cups.sid`. The production
`cgiInitialize()` in `cgi-bin/var.c`, lines 356–410, creates a cookie if missing,
then rejects a POST unless its form SID matches the cookie. It correctly clears
the uploaded file and form data. The old test prints `FAIL (init)` but returns 0
unconditionally at line 59. `cgi-bin/Makefile`, lines 209–215, executes this test
and therefore reports success despite the text failure.

Sources:

- https://github.com/OpenPrinting/cups/blob/v2.4.21/cgi-bin/testcgi.c
- https://github.com/OpenPrinting/cups/blob/v2.4.21/cgi-bin/var.c
- https://github.com/OpenPrinting/cups/blob/v2.4.21/cgi-bin/multipart.dat
- https://github.com/OpenPrinting/cups/blob/v2.4.21/cgi-bin/Makefile

## Repair scope

Replace **only** `cgi-bin/testcgi.c` during the development package build, after
source extraction and Debian patches but before compilation. Keep the upstream
binary upload fixture unchanged. No production CGI implementation, session
validation, access policy or print code is changed.

The replacement builds temporary multipart requests using the original fixture
and runs each case in a fresh child process:

| Request | Expected result |
| --- | --- |
| Matching cookie and form SID | Accepted; uploaded PDF, MIME type, filename and form value checked |
| Missing form SID | Rejected; parsed file and form data cleared |
| Mismatched form SID | Rejected; parsed file and form data cleared |
| Missing cookie SID | Rejected; parsed file and form data cleared |

Any mismatch or child-process error makes the test return nonzero. This creates
an actual build gate instead of merely printing an error.

SHA256 before replacement:

```
52ec931d31ed5c4f59727ebba2ec386e0a95d54754882361323e122c9e05ac21  cgi-bin/testcgi.c
1579f4cb29a790c739b44c2e1e85131b3e12868adf1b06dde8d832318133d0c0  cgi-bin/multipart.dat
```

Replacement `testcgi.c` SHA256:

```
d1cc13aabe1d92ca16937d94705cb5ee380676ec95f1aacfb1402e6599fa450a
```

## Local execution, 14 December 2026

Source: OpenPrinting/cups tag v2.4.21, commit
`e888cb5424610033d0a5b1f761d35fea82a8ea90`.

Executed in a separate source copy on Debian 13 with OpenSSL 3.5.10 and zlib
1.3.1. These results validate the harness; they do not replace the Bookworm
package/image build or actual HTTP web-administration tests.

```
./configure --with-tls=openssl --disable-shared --disable-dbus --with-dnssd=no
make -C cups -j2 libcups.a
make -C cgi-bin -j2 testcgi
```

Original upstream test was separately rebuilt and reproduced:

```
DEBUG: org.cups.sid cookie not found, initializing!
DEBUG: org.cups.sid form variable is not present.
FAIL (init)
upstream_make_exit=0
```

Replacement test:

```
PASS: CGI matching cookie and form SID
PASS: CGI missing form SID
PASS: CGI mismatched form SID
PASS: CGI missing cookie SID
replacement_make_exit=0
```

`make -C cgi-bin testcgi` automatically runs the program after linking. For an
explicit rerun when make considers the executable current, run it from
`cgi-bin`, where `multipart.dat` lives.

## Native Bookworm confirmation

The four corrected cases also passed in the native Bookworm package builds,
including the final successful CI run 49291789592. The explicit gate rejects both a
nonzero test exit and a printed failed assertion. See the
[combined verification receipt](VERIFICATION.md) for the final candidate run
and its separate installed-image HTTP administration checks.
