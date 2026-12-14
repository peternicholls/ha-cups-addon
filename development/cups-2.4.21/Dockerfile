# Development-only compiler proof. Not the Home Assistant add-on image.
ARG BUILD_FROM=ghcr.io/hassio-addons/debian-base:7.1.0
FROM ${BUILD_FROM}
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    autoconf build-essential ca-certificates curl pkg-config \
    libavahi-client-dev libgnutls28-dev libkrb5-dev libnss-mdns \
    libpam0g-dev libsystemd-dev libusb-1.0-0-dev zlib1g-dev \
    libdbus-1-dev libpaper-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
# Pin the upstream release and verify the release asset before unpacking.
RUN curl --fail --show-error --silent --location --retry 3 \
    --output cups-source.tar.gz \
    https://github.com/OpenPrinting/cups/releases/download/v2.4.21/cups-2.4.21-source.tar.gz \
    && echo "7ec48cf2a818266a31f8c38cb4c986c689f7776605de83b352a55e7281bea70f  cups-source.tar.gz" | sha256sum -c - \
    && mkdir source \
    && tar -xzf cups-source.tar.gz -C source --strip-components=1
WORKDIR /build/source
COPY development/cups-2.4.21/testcgi.c /tmp/testcgi.c
# Repair the stale upstream test fixture without changing production CGI code.
RUN echo "52ec931d31ed5c4f59727ebba2ec386e0a95d54754882361323e122c9e05ac21  cgi-bin/testcgi.c" | sha256sum -c - \
    && cp /tmp/testcgi.c cgi-bin/testcgi.c
RUN ./configure --enable-unit-tests --enable-gssapi \
    && make -j2
# Explicitly run the relevant upstream PPD/IPP tests as a separate gate.
RUN make -C cups testppd testpwg testipp testoptions \
    && cd cups \
    && ./testppd \
    && ./testpwg test.ppd \
    && ./testipp \
    && ./testoptions \
    && cd ../cgi-bin \
    && ./testcgi
# Deliberately no make install: this stage is not a deployable replacement.
