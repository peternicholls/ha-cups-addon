# Native Bookworm packages for the development CUPS image.
# No Debian unstable binaries are installed into the Bookworm runtime.
ARG BUILD_FROM=ghcr.io/hassio-addons/debian-base:7.1.0
FROM ${BUILD_FROM} AS cups-build
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        autoconf automake build-essential ca-certificates curl debhelper \
        debian-keyring dh-apparmor dh-strip-nondeterminism gpgv \
        libavahi-client-dev libavahi-common-dev libdbus-1-dev libgnutls28-dev \
        libkrb5-dev libpam0g-dev libpaper-dev libsystemd-dev libtool \
        libusb-1.0-0-dev patch pkg-config po-debconf po4a python3 zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*
COPY development/cups-2.4.21/bookworm/ /build-tools/
COPY development/cups-2.4.21/testcgi.c /build-tools/testcgi.c
RUN /bin/bash /build-tools/build-packages.sh /build


FROM ${BUILD_FROM} AS runtime-base

LABEL io.hass.type="addon" io.hass.arch="armhf|armv7|aarch64|i386|amd64"

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# Runtime: system
# - sudo: admin user added to sudo group in cups-config.sh for interactive shell access; passwordless sudo configured below
# - locales: suppresses CUPS paper-size locale warnings
# - colord: optional CUPS colour-profile integration
# - samba: Windows/SMB print backend support via CUPS
# - gnupg2, lsb-release: retained for potential future external apt repo additions
# Runtime: print server — cups-filters required for job-conversion (rasterization/PDF); removing breaks most print jobs
# Runtime: AirPrint/mDNS — libnss-mdns is the NSS plugin for .local resolution; silently breaks mDNS if removed
# Runtime: ingress — nginx serves the HA ingress landing page (port 8099)
# Convenience/debug (not required for addon operation): nano, bash-completion, procps
# cups-pdf: virtual PDF printer, intentionally kept as a convenience feature
# printer-driver-brlaser: explicitly included for Brother laser printer support
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    sudo \
    locales \
    cups \
    avahi-daemon \
    libnss-mdns \
    dbus \
    colord \
    printer-driver-all-enforce \
    openprinting-ppds \
    hpijs-ppds \
    hp-ppd \
    hplip \
    printer-driver-brlaser \
    cups-pdf \
    cups-filters \
    cups-browsed \
    nginx \
    gnupg2 \
    lsb-release \
    nano \
    samba \
    bash-completion \
    procps \
    && apt-get clean -y \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /etc/nginx/sites-enabled /etc/nginx/sites-available \
    && rm -f /etc/nginx/conf.d/*.conf

RUN cp -p /etc/cups/cups-files.conf /usr/share/cups-files.conf.default

COPY rootfs /

# Allow sudo group passwordless sudo (admin user is created at runtime by cups-config.sh)
RUN sed -i '/%sudo[[:space:]]/ s/ALL[[:space:]]*$/NOPASSWD:ALL/' /etc/sudoers

# CUPS default port — matches config.yaml ports and cupsd.conf.tempio
EXPOSE 631
RUN find /etc/s6-overlay/s6-rc.d -type f \( -name 'run' -o -name 'up' -o -name 'finish' \) -print0 | xargs -0 -r chmod a+x \
    && chmod a+x /usr/share/cups-config.sh /usr/share/cups-state-backup.sh


FROM runtime-base AS runtime
# Keep the existing Debian filters/drivers; upgrade the matched native CUPS set.
COPY --from=cups-build /out/*.deb /tmp/cups-packages/
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        /tmp/cups-packages/cups_*.deb \
        /tmp/cups-packages/cups-client_*.deb \
        /tmp/cups-packages/cups-common_*.deb \
        /tmp/cups-packages/cups-core-drivers_*.deb \
        /tmp/cups-packages/cups-daemon_*.deb \
        /tmp/cups-packages/cups-ipp-utils_*.deb \
        /tmp/cups-packages/cups-ppdc_*.deb \
        /tmp/cups-packages/cups-server-common_*.deb \
        /tmp/cups-packages/libcups2_*.deb \
        /tmp/cups-packages/libcupsimage2_*.deb \
    && apt-get check \
    && test -z "$(dpkg --audit)" \
    && cp -p /etc/cups/cups-files.conf /usr/share/cups-files.conf.default \
    && rm -rf /tmp/cups-packages /var/lib/apt/lists/*
LABEL org.opencontainers.image.version="1.3.0-dev.1" \
      io.hass.version="1.3.0-dev.1"
