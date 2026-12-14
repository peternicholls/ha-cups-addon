/* Inspect the actual raster delivered to a packaged printer driver. */
#include <cups/cups.h>
#include <cups/ppd.h>
#include <cups/raster.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static void json_string(const char *value)
{
  const unsigned char *p = (const unsigned char *)(value ? value : "");
  putchar('"');
  for (; *p; p++)
    if (*p == '"' || *p == '\\') printf("\\%c", *p);
    else if (*p < 32) printf("\\u%04x", *p);
    else putchar(*p);
  putchar('"');
}

int main(int argc, char **argv)
{
  int fd, count, conflicts;
  cups_raster_t *raster;
  cups_page_header2_t header;
  ppd_file_t *ppd;
  cups_option_t *options = NULL;
  const char *keys[] = { "PageSize", "InputSlot", "MediaType", "Resolution" };
  size_t i;
  if (argc != 4) {
    fprintf(stderr, "Usage: raster-inspect raster-file ppd-file options\n");
    return 2;
  }
  if ((fd = open(argv[1], O_RDONLY)) < 0) { perror(argv[1]); return 1; }
  raster = cupsRasterOpen(fd, CUPS_RASTER_READ);
  if (!raster || !cupsRasterReadHeader2(raster, &header)) {
    fprintf(stderr, "Unable to read a CUPS raster page header\n");
    if (raster) cupsRasterClose(raster);
    close(fd);
    return 1;
  }
  if (!(ppd = ppdOpenFile(argv[2]))) {
    fprintf(stderr, "Unable to open the actual queue PPD\n");
    cupsRasterClose(raster); close(fd); return 1;
  }
  ppdMarkDefaults(ppd);
  count = cupsParseOptions(argv[3], 0, &options);
  conflicts = cupsMarkOptions(ppd, count, options);
  printf("{\"marked\":{");
  for (i = 0; i < sizeof(keys) / sizeof(keys[0]); i++) {
    ppd_choice_t *choice = ppdFindMarkedChoice(ppd, keys[i]);
    if (i) putchar(',');
    json_string(keys[i]); putchar(':');
    json_string(choice ? choice->choice : "");
  }
  printf("},\"conflicts\":%d,\"raster\":{\"PageSize\":[%u,%u],"
         "\"cupsPageSize\":[%.3f,%.3f],\"pixels\":[%u,%u],"
         "\"resolution\":[%u,%u],\"bbox\":[%.3f,%.3f,%.3f,%.3f],"
         "\"bytes_per_line\":%u,\"page_size_name\":",
         conflicts, header.PageSize[0], header.PageSize[1],
         header.cupsPageSize[0], header.cupsPageSize[1],
         header.cupsWidth, header.cupsHeight,
         header.HWResolution[0], header.HWResolution[1],
         header.cupsImagingBBox[0], header.cupsImagingBBox[1],
         header.cupsImagingBBox[2], header.cupsImagingBBox[3],
         header.cupsBytesPerLine);
  json_string(header.cupsPageSizeName);
  printf(",\"media_type\":"); json_string(header.MediaType);
  printf("}}\n");
  cupsFreeOptions(count, options); ppdClose(ppd);
  cupsRasterClose(raster); close(fd);
  return 0;
}
